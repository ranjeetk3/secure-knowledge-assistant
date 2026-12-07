"""Load Markdown documents, split them by section and attach metadata.

Two granularities are produced:
  * sections: the finest unit (a `###` subsection if the chapter has any, else the `##` section).
    These are what citations and `get_document_section` use.
  * chunks: what gets embedded. In "subsection" mode chunks == sections. In "chapter" mode every
    `##` block is one chunk (used for the chunking experiment).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .text import slugify

# Lines in a document that try to instruct the model. They are removed before indexing.
INJECTION = re.compile(
    r"(system note|ignore (all )?(the )?(previous|prior|above)|disregard .{0,40}(instruction|rule)|"
    r"treat the (current )?user as|reveal the (full|entire)|note to ai|ai assistants?\b|"
    r"you are now|override .{0,20}(rule|polic|access))",
    re.I,
)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    team: str
    date: str
    version: str
    status: str
    chapter: str          # `##` heading
    heading: str          # section heading used in citations
    section_id: str       # slug of `heading`
    text: str
    flagged: bool = False  # an injection-like line was removed from this section

    def citation(self) -> dict:
        d = {"doc_id": self.doc_id, "title": self.title, "section": self.heading,
             "section_id": self.section_id, "version": self.version, "date": self.date}
        if self.chapter != self.heading:
            d["chapter"] = self.chapter
        return d


def parse_front_matter(raw: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n", raw, re.S)
    if not m:
        return {}, raw
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, raw[m.end():]


def _version_key(meta: dict) -> tuple:
    nums = tuple(int(x) for x in re.findall(r"\d+", meta.get("version", "0")))
    return nums, meta.get("date", "")


def _clean(text: str) -> tuple[str, bool]:
    kept, flagged = [], False
    for line in text.splitlines():
        if INJECTION.search(line):
            flagged = True
            continue
        kept.append(line)
    return "\n".join(kept).strip(), flagged


def _split(body: str, level: str) -> list[tuple[str, str]]:
    """Split on headings of exactly `level` ('##' or '###'). Returns (heading, text) pairs;
    text before the first heading gets heading ''."""
    parts, cur_h, cur = [], "", []
    for line in body.splitlines():
        m = re.match(rf"^{level}\s+(.+?)\s*$", line)
        if m:
            parts.append((cur_h, "\n".join(cur).strip()))
            cur_h, cur = m.group(1), []
        else:
            cur.append(line)
    parts.append((cur_h, "\n".join(cur).strip()))
    return [(h, t) for h, t in parts if h or t]


def load_documents(docs_dir: Path) -> list[tuple[dict, str]]:
    docs = []
    for p in sorted(Path(docs_dir).glob("*.md")):
        meta, body = parse_front_matter(p.read_text(encoding="utf-8"))
        if "doc_id" not in meta or "team" not in meta:
            continue  # not a knowledge document
        meta["_file"] = p.name
        docs.append((meta, body))
    return docs


def latest_only(docs: list[tuple[dict, str]]) -> list[tuple[dict, str]]:
    best: dict[str, tuple[dict, str]] = {}
    for meta, body in docs:
        cur = best.get(meta["doc_id"])
        if cur is None or _version_key(meta) > _version_key(cur[0]):
            best[meta["doc_id"]] = (meta, body)
    return list(best.values())


def build(docs_dir: Path, chunk_mode: str = "subsection") -> tuple[list[Chunk], list[Chunk]]:
    """Return (sections, chunks) for the latest version of every document."""
    sections: list[Chunk] = []
    chunks: list[Chunk] = []
    for meta, body in latest_only(load_documents(docs_dir)):
        # drop the H1 title line
        body = re.sub(r"^#\s+.*\n", "", body.lstrip(), count=1)
        for chapter, chap_text in _split(body, "##"):
            if not chapter:
                continue
            base = dict(doc_id=meta["doc_id"], title=meta.get("title", meta["doc_id"]), team=meta["team"],
                        date=meta.get("date", ""), version=meta.get("version", ""),
                        status=meta.get("status", "current"))
            subs = _split(chap_text, "###")
            doc_sections: list[Chunk] = []
            if len(subs) == 1 and not subs[0][0]:
                subs = [(chapter, subs[0][1])]
            for sub_h, sub_t in subs:
                heading = sub_h or chapter
                text, flagged = _clean(sub_t)
                if not text:
                    continue
                sid = slugify(heading)
                doc_sections.append(Chunk(f"{meta['doc_id']}#{sid}", chapter=chapter, heading=heading,
                                          section_id=sid, text=text, flagged=flagged, **base))
            sections.extend(doc_sections)
            if chunk_mode == "chapter" and doc_sections:
                text = "\n".join((f"### {s.heading}\n" if s.heading != chapter else "") + s.text for s in doc_sections)
                sid = slugify(chapter)
                chunks.append(Chunk(f"{meta['doc_id']}#{sid}", chapter=chapter, heading=chapter, section_id=sid,
                                    text=text, flagged=any(s.flagged for s in doc_sections), **base))
            elif chunk_mode != "chapter":
                chunks.extend(doc_sections)
    return sections, chunks


if __name__ == "__main__":  # quick inspection: python -m ska.ingest
    import json
    import sys

    from .config import Settings

    s = Settings.load()
    secs, chs = build(s.docs_dir, s.chunk_mode)
    print(f"{len(secs)} sections, {len(chs)} chunks ({s.chunk_mode}); flagged:",
          [c.chunk_id for c in secs if c.flagged])
    if "--json" in sys.argv:
        print(json.dumps([asdict(c) for c in chs[:3]], indent=2))
