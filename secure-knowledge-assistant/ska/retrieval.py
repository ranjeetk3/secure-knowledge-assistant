"""Hybrid retrieval (BM25 + embeddings) with reranking.

Access control lives here: one index is built per visibility scope (e.g. hr = hr + all docs).
A search can only touch the index of the caller's scope, so restricted text is never scored,
ranked or returned, and corpus statistics (IDF) never include documents the caller cannot see.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from . import ingest
from .config import Settings
from .embeddings import STEmbedder, make_embedder
from .ingest import Chunk
from .text import ALTERNATIVES, tokens

MIN_COVERAGE = 0.5          # share of (idf-weighted) query terms a chunk must contain
SECONDARY_CHAPTERS = ("glossary", "frequently asked", "appendi")  # duplicates of primary sections


@dataclass
class Hit:
    chunk: Chunk
    score: float
    coverage: float


def scope_for(team: str) -> tuple[str, ...]:
    """Teams a caller may read. Unknown teams get the company-wide documents only."""
    return ("all",) if team in ("general", "all") else tuple(sorted({"all", team})) if team in ("hr", "finance") else ("all",)


class ScopedIndex:
    def __init__(self, chunks: list[Chunk], embedder_kind: str, reranker: str):
        self.chunks = chunks
        self.toks = [tokens(c.heading + " " + c.heading + " " + c.text) for c in chunks]
        n = len(chunks)
        df: Counter = Counter()
        for t in self.toks:
            df.update(set(t))
        self.df = df
        self.n = n
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.max_idf = math.log(1 + n)
        self.avgdl = sum(len(t) for t in self.toks) / max(n, 1)
        self.tf = [Counter(t) for t in self.toks]
        # words that occur only in sections saying "this document does not set out the details of X"
        from .answering_rules import DISCLAIMER
        in_disc: Counter = Counter()
        elsewhere: Counter = Counter()
        for c, t in zip(chunks, self.toks):
            (in_disc if DISCLAIMER.search(c.text) else elsewhere).update(set(t))
        self.deferred_terms = {t for t in in_disc if t not in elsewhere}
        self.bigram_df: Counter = Counter(b for t in self.toks for b in set(zip(t, t[1:])))
        self.embedder = make_embedder(embedder_kind)
        if isinstance(self.embedder, STEmbedder):
            self.vecs = self.embedder.encode_raw([c.heading + ". " + c.text for c in chunks])
        else:
            self.embedder.fit(self.toks)
            self.vecs = self.embedder.encode(self.toks)
        self.cross = None
        if reranker == "cross-encoder":
            from sentence_transformers import CrossEncoder  # optional dependency
            self.cross = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

    # -- scoring ------------------------------------------------------------------------
    def _bm25(self, q: list[str]) -> np.ndarray:
        s = np.zeros(self.n)
        for i, (tf, toks) in enumerate(zip(self.tf, self.toks)):
            for t in set(q):
                if t in tf:
                    f = tf[t]
                    s[i] += self.idf[t] * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * len(toks) / self.avgdl))
        return s

    def phrases(self, q: list[str]) -> list[tuple[str, str]]:
        """Adjacent query word pairs that recur as a phrase in the visible documents ("annual leave")."""
        words = [t for t in q if not t.isdigit()]
        return [b for b in zip(words, words[1:]) if self.bigram_df.get(b, 0) >= 3]

    def term_weight(self, t: str) -> float:
        return self.idf.get(t, self.max_idf)

    def coverage(self, q: list[str], terms: set[str]) -> float:
        qs = {t for t in q if not t.isdigit()} or set(q)   # numbers in a question (7,500) rarely appear verbatim
        tot = sum(self.term_weight(t) for t in qs)
        present = lambda t: t in terms or any(a in terms for a in ALTERNATIVES.get(t, ()))  # noqa: E731
        return sum(self.term_weight(t) for t in qs if present(t)) / tot if tot else 0.0

    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        return x / x.max() if x.size and x.max() > 0 else x

    def search(self, query: str, query_terms: list[str], k: int, pool: int = 15) -> list[Hit]:
        if not self.n or not query_terms:
            return []
        bm = self._norm(self._bm25(query_terms))
        if isinstance(self.embedder, STEmbedder):
            qv = self.embedder.encode_raw([query])[0]
        else:
            qv = self.embedder.encode([query_terms])[0]
        dense = self._norm(np.clip(self.vecs @ qv, 0, None))
        fused = 0.5 * bm + 0.5 * dense
        top = np.argsort(-fused)[:pool]
        qbi = set(zip(query_terms, query_terms[1:]))
        hits = []
        for i in top:
            c, terms = self.chunks[i], set(self.toks[i])
            cov = self.coverage(query_terms, terms)
            head = set(tokens(c.heading))
            head_cov = len(head & set(query_terms)) / max(len(head), 1)
            bi = len(qbi & set(zip(self.toks[i], self.toks[i][1:]))) / max(len(qbi), 1)
            score = 0.45 * fused[i] + 0.3 * cov + 0.1 * head_cov + 0.15 * bi
            if any(m in c.chapter.lower() for m in SECONDARY_CHAPTERS):
                score *= 0.9
            hits.append(Hit(c, float(score), cov))
        if self.cross is not None and hits:
            ce = self.cross.predict([(query, h.chunk.heading + ". " + h.chunk.text) for h in hits])
            for h, s in zip(hits, ce):
                h.score = 0.5 * h.score + 0.5 * float(1 / (1 + math.exp(-s)))
        hits.sort(key=lambda h: -h.score)
        return hits[:k]


class Retriever:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.sections, self.chunks = ingest.build(settings.docs_dir, settings.chunk_mode)
        self.scopes: dict[tuple[str, ...], ScopedIndex] = {}
        self._sec: dict[tuple[tuple[str, ...], str, str], Chunk] = {}
        for scope in (("all",), ("all", "finance"), ("all", "hr")):
            vis = [c for c in self.chunks if c.team in scope]
            self.scopes[scope] = ScopedIndex(vis, settings.embedder, settings.reranker)

    def visible_sections(self, team: str) -> list[Chunk]:
        scope = scope_for(team)
        return [s for s in self.sections if s.team in scope]

    def search(self, team: str, query: str, k: int | None = None, relevant_only: bool = True) -> list[Hit]:
        idx = self.scopes[scope_for(team)]
        q = tokens(query)
        hits = idx.search(query, q, k or self.settings.top_k)
        return [h for h in hits if h.coverage >= MIN_COVERAGE] if relevant_only else hits

    def index_for(self, team: str) -> ScopedIndex:
        return self.scopes[scope_for(team)]
