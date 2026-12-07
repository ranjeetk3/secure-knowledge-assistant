"""LangGraph agent.

    START -> route --search--> retrieve -> grade --relevant--> answer -> END
               |                  ^          |
               |                  |          +--not relevant, no rewrite yet--> rewrite
               |                  +----------------------------------------------+
               |                             +--not relevant, already rewrote--> refuse -> END
               +--sources--> sources -> END
               +--reject---> refuse  -> END

The caller's identity (`Principal`) is passed in the run config, not in the graph state or the
question, so nothing the user types can change which documents are searched.
"""
from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import answering
from .auth import Principal
from .config import NOT_FOUND_MESSAGE
from .llm import make_llm
from .retrieval import Hit
from .service import KnowledgeService
from .text import tokens

SOURCES_Q = re.compile(r"\b(what|which)\b.*\b(documents?|sources?|policies|topics)\b.*\b(have|available|cover|access|search)|"
                       r"\blist (the )?(documents|sources|policies)\b", re.I)
SPLIT = re.compile(r",?\s+and\s+(?=(?:how|what|when|where|who|which|until)\b)|;\s*", re.I)
SYNONYMS = {"fly": "air travel flight", "flight": "air travel", "wfh": "remote working home", "pay": "salary",
            "holiday": "holiday leave", "vacation": "annual leave", "laptop": "laptop device", "fired": "termination",
            "sick": "sick leave", "boss": "manager", "wage": "salary", "reimburse": "expense claim"}
MAX_QUESTION_CHARS = 1000


class State(TypedDict, total=False):
    question: str
    query: str
    route: str
    hits: list
    rewrites: int
    relevant: bool
    answer: str
    citations: list
    found: bool
    trace: list


def split_question(q: str) -> list[str]:
    parts = [p.strip(" ?.") for p in SPLIT.split(q) if p and p.strip(" ?.")]
    return parts if len(parts) > 1 else [q]


class Agent:
    def __init__(self, service: KnowledgeService):
        self.svc = service
        self.llm = make_llm(service.settings)
        self.graph = self._build()

    # -- public ---------------------------------------------------------------------
    def ask(self, principal: Principal, question: str) -> dict:
        out = self.graph.invoke({"question": question[:MAX_QUESTION_CHARS], "rewrites": 0, "trace": []},
                                config={"configurable": {"principal": principal}})
        return {"answer": out["answer"], "citations": out["citations"], "found": out["found"],
                "trace": out["trace"]}

    # -- nodes ----------------------------------------------------------------------
    def route(self, s: State) -> State:
        q = s["question"].strip()
        r = None
        if not tokens(q):
            r = "reject"
        elif SOURCES_Q.search(q):
            r = "sources"
        elif self.llm:
            r = self.llm.route(q)
        return {"route": r or "search", "query": q, "trace": s["trace"] + [f"route:{r or 'search'}"]}

    def retrieve(self, s: State, config) -> State:
        p: Principal = config["configurable"]["principal"]
        merged: dict[str, Hit] = {}
        parts = split_question(s["query"])
        subs = [s["query"]] + ([parts[0]] + [x if len(tokens(x)) >= 2 else f"{x} {parts[0]}" for x in parts[1:]] + [x for x in parts[1:] if len(tokens(x)) < 2] if len(parts) > 1 else [])
        for part in subs:
            for h in self.svc.search_hits(p, part, 8):
                cur = merged.get(h.chunk.chunk_id)
                if cur is None or h.score > cur.score:
                    merged[h.chunk.chunk_id] = h
        hits = sorted(merged.values(), key=lambda h: -h.score)[:8]
        return {"hits": hits, "trace": s["trace"] + [f"retrieve:{len(hits)}"]}

    def grade(self, s: State) -> State:
        ok = bool(s["hits"])
        if ok and self.llm:
            v = self.llm.grade(s["question"], s["hits"][:5])
            ok = ok if v is None else v
        return {"relevant": ok, "trace": s["trace"] + [f"grade:{'relevant' if ok else 'irrelevant'}"]}

    def rewrite(self, s: State) -> State:
        q = (self.llm.rewrite(s["question"]) if self.llm else None) or self._heuristic_rewrite(s["question"])
        return {"query": q, "rewrites": s["rewrites"] + 1, "trace": s["trace"] + ["rewrite"]}

    @staticmethod
    def _heuristic_rewrite(question: str) -> str:
        extra = [SYNONYMS[t] for t in re.findall(r"[a-z]+", question.lower()) if t in SYNONYMS]
        return " ".join([question.rstrip("?. ")] + extra)

    def answer(self, s: State, config) -> State:
        p: Principal = config["configurable"]["principal"]
        idx = self.svc.retriever.index_for(p.team)
        hits: list[Hit] = s["hits"]
        text, cited = None, []
        question = s["query"] if s["rewrites"] else s["question"]
        if self.llm:
            r = self.llm.answer(question, hits[:5])
            if r:
                text, cited = r[0], [hits[i - 1] for i in r[1]]
        if text is None:
            text, cited = self._extractive(idx, question, hits)
        if not text:
            return self.refuse(s)
        cites = []
        for h in cited:
            c = h.chunk.citation()
            if c not in cites:
                cites.append(c)
        return {"answer": text, "citations": cites, "found": True, "trace": s["trace"] + ["answer"]}

    @staticmethod
    def _extractive(idx, question: str, hits: list[Hit]) -> tuple[str | None, list[Hit]]:
        def pick(q: str) -> list:
            qt = tokens(q)
            return answering.select([u for h in hits for u in answering.answerable_units(idx, q, qt, h)], idx)

        parts = split_question(question)
        chosen: list = []

        def add(units):
            for u in units:
                if not any(u.text == c.text or answering._near_dup(u.text, c.text) for c in chosen):
                    chosen.append(u)

        if len(parts) > 1:   # multi-part question: answer each part separately
            missing = False
            for i, part in enumerate(parts):
                got = pick(part)[:3]
                missing |= not got
                add(got)
            if missing:      # a part that cannot stand alone ("when must it be repaid"): use the whole question too
                add(pick(question))
        else:
            add(pick(question))
        if not chosen:
            return None, []
        text = "\n".join(re.sub(r"\*\*(.+?)\*\*", r"\1", u.text) for u in chosen)
        cited: list[Hit] = []
        for u in chosen:
            if u.hit not in cited:
                cited.append(u.hit)
        return text, cited

    def sources(self, s: State, config) -> State:
        p: Principal = config["configurable"]["principal"]
        docs = self.svc.list_sources(p)["sources"]
        text = "You can search these documents:\n" + "\n".join(f"- {d['title']} (v{d['version']})" for d in docs)
        cites = [{"doc_id": d["doc_id"], "title": d["title"], "section": "", "version": d["version"]} for d in docs]
        return {"answer": text, "citations": cites, "found": True, "trace": s["trace"] + ["sources"]}

    def refuse(self, s: State) -> State:
        # Identical for "missing", "restricted" and "irrelevant": no hints, no citations.
        return {"answer": NOT_FOUND_MESSAGE, "citations": [], "found": False, "trace": s["trace"] + ["refuse"]}

    # -- wiring ---------------------------------------------------------------------
    def _build(self):
        g = StateGraph(State)
        for name in ("route", "retrieve", "grade", "rewrite", "answer", "sources", "refuse"):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "route")
        g.add_conditional_edges("route", lambda s: s["route"],
                                {"search": "retrieve", "sources": "sources", "reject": "refuse"})
        g.add_edge("retrieve", "grade")
        g.add_conditional_edges(
            "grade",
            lambda s: "answer" if s["relevant"] else ("rewrite" if s["rewrites"] < 1 else "refuse"),
            {"answer": "answer", "rewrite": "rewrite", "refuse": "refuse"})
        g.add_edge("rewrite", "retrieve")
        for end in ("answer", "sources", "refuse"):
            g.add_edge(end, END)
        return g.compile()

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()
