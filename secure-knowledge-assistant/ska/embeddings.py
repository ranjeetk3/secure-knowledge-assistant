"""Embedding back-ends.

* HashEmbedder: offline TF-IDF vectors (unigrams + bigrams) hashed into a fixed-size space.
  It needs no model download, so `docker compose up` works without network access.
* STEmbedder: dense neural embeddings through sentence-transformers (optional dependency,
  enable with SKA_EMBEDDER=st).
"""
from __future__ import annotations

import hashlib
import math
from collections import Counter

import numpy as np


def _h(s: str, dim: int) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=4).digest(), "little") % dim


class HashEmbedder:
    def __init__(self, dim: int = 4096):
        self.dim = dim
        self.idf: dict[str, float] = {}

    @staticmethod
    def _feats(toks: list[str]) -> list[str]:
        return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]

    def fit(self, token_lists: list[list[str]]) -> None:
        df: Counter = Counter()
        for toks in token_lists:
            df.update(set(self._feats(toks)))
        n = len(token_lists)
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        self._default = math.log(1 + n)

    def encode(self, token_lists: list[list[str]]) -> np.ndarray:
        out = np.zeros((len(token_lists), self.dim), dtype=np.float32)
        for i, toks in enumerate(token_lists):
            for f, c in Counter(self._feats(toks)).items():
                out[i, _h(f, self.dim)] += (1 + math.log(c)) * self.idf.get(f, self._default)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.maximum(norms, 1e-9)


class STEmbedder:
    def __init__(self, model: str = "BAAI/bge-small-en-v1.5"):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.model = SentenceTransformer(model)

    def fit(self, token_lists):  # nothing to learn
        pass

    def encode_raw(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True), dtype=np.float32)


def make_embedder(kind: str):
    return STEmbedder() if kind == "st" else HashEmbedder()
