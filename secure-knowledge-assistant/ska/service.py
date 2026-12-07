"""The three knowledge tools. Both the MCP server and the LangGraph agent call these.

Every method takes a `Principal` that came from an authenticated API key. The team is never read
from the question, and every lookup is made inside the caller's visibility scope, so a restricted
document is indistinguishable from a missing one.
"""
from __future__ import annotations

import re

from .answering import answerable_units, select
from .audit import AuditLog
from .auth import KeyStore, Principal
from .config import NOT_FOUND_MESSAGE, Settings
from .retrieval import Retriever
from .text import slugify, tokens


def not_found() -> dict:
    return {"found": False, "message": NOT_FOUND_MESSAGE}


class KnowledgeService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.load()
        self.retriever = Retriever(self.settings)
        self.keys = KeyStore(self.settings.keys_file)
        self.audit = AuditLog(self.settings.audit_log)

    # -- authentication helpers ----------------------------------------------------
    def authenticate(self, raw_key: str | None) -> Principal | None:
        return self.keys.authenticate(raw_key)

    def log_unauthorized(self, tool: str, query: str = "") -> None:
        self.audit.record(tool=tool, query=query, outcome="unauthorized")

    # -- tools ---------------------------------------------------------------------
    def search_hits(self, p: Principal, query: str, k: int | None = None) -> list:
        """Ranked hits that hold at least one usable fact, searched inside the caller's scope only.
        Sections that only point elsewhere ("see the Leave Policy") do not count as results."""
        qterms = tokens(query)
        idx = self.retriever.index_for(p.team)
        ranked = self.retriever.search(p.team, query, k or self.settings.top_k)
        units = [u for h in ranked for u in answerable_units(idx, query, qterms, h)]
        picked = select(units, idx)
        if not picked:
            return []
        useful = {id(u.hit) for u in units if u.anchor}
        return [h for h in ranked if id(h) in useful]

    def search_knowledge(self, p: Principal, query: str, top_k: int | None = None) -> dict:
        k = max(1, min(int(top_k or self.settings.top_k), 10))
        hits = self.search_hits(p, query, k)
        results = []
        for h in hits:
            d = h.chunk.citation()
            d.update(score=round(h.score, 3), text=h.chunk.text)
            results.append(d)
        flags = ["injection_stripped"] if any(h.chunk.flagged for h in hits) else []
        self.audit.record(tool="search_knowledge", query=query, principal=p, results=len(results),
                          outcome="ok" if results else "not_found", flags=flags)
        return {"found": True, "results": results} if results else not_found()

    def get_document_section(self, p: Principal, doc_id: str, section: str) -> dict:
        sec = self._find_section(p, doc_id, section)
        self.audit.record(tool="get_document_section", query=f"{doc_id} / {section}", principal=p,
                          results=1 if sec else 0, outcome="ok" if sec else "not_found",
                          flags=["injection_stripped"] if sec and sec.flagged else [])
        if not sec:
            return not_found()
        d = sec.citation()
        d.update(found=True, text=sec.text)
        return d

    def list_sources(self, p: Principal) -> dict:
        docs: dict[str, dict] = {}
        for s in self.retriever.visible_sections(p.team):
            d = docs.setdefault(s.doc_id, {"doc_id": s.doc_id, "title": s.title, "team": s.team,
                                           "version": s.version, "date": s.date, "sections": []})
            d["sections"].append({"section": s.heading, "section_id": s.section_id})
        self.audit.record(tool="list_sources", query="", principal=p, results=len(docs), outcome="ok")
        return {"found": True, "sources": list(docs.values())}

    # -- internals -----------------------------------------------------------------
    def _find_section(self, p: Principal, doc_id: str, section: str):
        """Look only inside the caller's scope. Restricted and unknown IDs take the same path."""
        want = slugify(section or "")
        num = re.match(r"^\s*(\d+(?:\.\d+)*)\.?\s*$", section or "")
        for s in self.retriever.visible_sections(p.team):
            if s.doc_id != doc_id:
                continue
            if want and (s.section_id == want or slugify(s.heading) == want):
                return s
            if num and s.heading.startswith(num.group(1) + " "):
                return s
        return None
