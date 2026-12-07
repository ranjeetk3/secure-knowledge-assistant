"""Decide whether retrieved text really answers a question, and pick the answering sentences.

The same check is used by the search tool, the agent's grader and the extractive answerer, so a
chunk that merely mentions the topic ("the handbook does not give salary bands") is not treated
as an answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .answering_rules import DISCLAIMER
from .retrieval import SECONDARY_CHAPTERS, Hit, ScopedIndex
from .text import has_number, tokens, units

NUMERIC_Q = re.compile(
    r"\b(how (many|much|long|soon|often|early|quickly|fast|far)|range|allowance|stipend|bonus|limit|"
    r"salary|match|severance|lump sum|notice period|percent|percentage)\b", re.I)
POINTER = re.compile(
    r"(does not (set out|cover|give|include|contain|specify|describe)|do not (set out|cover)|"
    r"not (set out|covered|described) (in|here)|refer to the|see the|are in the|is in the|maintained by|"
    r"ask the team)", re.I)
MIN_UNIT_COVERAGE = 0.5
MIN_HIT_SCORE = 0.5    # chunk-level score below this is topical noise (tuned on the eval set)
TIME_Q = re.compile(r"\bwhat time\b|\bat what time\b", re.I)
CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
_FAQ = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$")
# "learning days ... do not count as annual leave": words after these cues do not match the topic
_NEGATED = re.compile(r"\b(?:do(?:es)? not count (?:as|towards)|not count (?:as|towards)|separate from|in addition to|"
                      r"excluding|other than|apart from|(?:is|are) not included in|not part of)\s+(?:\w+\s+){0,3}", re.I)
_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numeric_expected(query: str) -> bool:
    return bool(NUMERIC_Q.search(query))


@dataclass
class Unit:
    text: str
    coverage: float
    hit: Hit
    order: int
    own: float = 0.0
    need_num: bool = False
    anchor: bool = True   # False: a numeric sentence kept only as a companion of a matching sentence
    rare: int = 0    # how many distinctive question words the sentence (plus heading) contains
    top: str = ""    # the most distinctive question word the sentence (plus heading) contains
    matched: frozenset = frozenset()
    fit: int = 0     # +1 if an amount in the question falls inside the unit's range, -1 if outside


def _amounts(s: str) -> list[float]:
    return [float(a.replace(",", "")) for a in _AMOUNT.findall(s) if a.replace(",", "").replace(".", "").isdigit()]


def amount_fit(query: str, unit: str) -> int:
    """Compare an amount in the question (7,500 USD) with limits in a sentence or table row
    ("under 1,000", "from 1,000 to 10,000", "above 10,000"). Returns +1, -1 or 0 (not comparable)."""
    qa = [a for a in _amounts(query) if a >= 100]
    if not qa:
        return 0
    a = qa[0]
    t = unit.lower()
    m = re.search(r"(?:from|between)\s+\$?([\d,]+)\s+(?:to|and|-)\s+\$?([\d,]+)", t)
    if m:
        lo, hi = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
        return 1 if lo <= a <= hi else -1
    m = re.search(r"(?:under|below|less than|up to)\s+\$?([\d,]+)", t)
    if m:
        return 1 if a < float(m.group(1).replace(",", "")) else -1
    m = re.search(r"(?:above|over|more than|exceed\w*)\s+\$?([\d,]+)", t)
    if m:
        return 1 if a > float(m.group(1).replace(",", "")) else -1
    return 0


def answerable_units(index: ScopedIndex, query: str, qterms: list[str], hit: Hit) -> list[Unit]:
    """Units of `hit` that cover enough of the question and are not mere pointers."""
    if hit.score < MIN_HIT_SCORE:
        return []
    if DISCLAIMER.search(hit.chunk.text):
        return []   # "this handbook does not set out its details": a pointer to a restricted or other document
    # A distinctive question word that appears in the visible documents only inside "does not set out"
    # sections names a topic these documents defer elsewhere ("disciplinary"): nothing here answers it.
    if qterms and index.deferred_terms:
        top = max(index.term_weight(t) for t in qterms)
        if any(t in index.deferred_terms and index.term_weight(t) >= 0.8 * top for t in set(qterms)):
            return []
    need_num = numeric_expected(query)
    need_clock = bool(TIME_Q.search(query))
    phrases = index.phrases(qterms)
    heading_terms = set(tokens(hit.chunk.heading))
    chunk_terms = set(tokens(hit.chunk.heading + " " + hit.chunk.text))
    if any((a in chunk_terms) != (b in chunk_terms) for a, b in phrases):
        return []   # has "annual" but never "leave": talks about something else
    secondary = any(m in hit.chunk.chapter.lower() for m in SECONDARY_CHAPTERS)
    out = []
    for i, (text, ctx) in enumerate(units(hit.chunk.text)):
        if POINTER.search(text):
            continue
        faq = _FAQ.match(text)
        # FAQ entries are matched on their question, like question-to-question search.
        own_terms = set(tokens(faq.group(1))) if faq else set(tokens(_NEGATED.sub(" ", text) + " " + ctx))
        own = index.coverage(qterms, own_terms)
        cov = index.coverage(qterms, own_terms | (set() if faq else heading_terms))
        if need_clock and not CLOCK.search(text):
            continue
        fit = amount_fit(query, text)
        if fit < 0:
            continue
        if cov < MIN_UNIT_COVERAGE:
            if need_num and has_number(text) and hit.coverage >= 0.5 and not faq:
                out.append(Unit(text, cov, hit, i, own, need_num, anchor=False))
            continue
        score = 0.5 * cov + 0.5 * own + (0.1 if fit > 0 else 0)
        if secondary:
            score *= 0.85   # FAQ, glossary and appendices repeat facts from primary sections
        rare = sum(1 for t in set(qterms) if t in own_terms | heading_terms and index.term_weight(t) >= 0.5 * index.max_idf)
        matched = {t for t in set(qterms) if t in own_terms | heading_terms}
        top = max(matched, key=index.term_weight, default="")
        out.append(Unit(text, score, hit, i, own, need_num, True, rare, top, frozenset(matched), fit))
    return out


def rank(u: Unit, top_score: float) -> float:
    bonus = 0.1 if (u.need_num and has_number(u.text)) else 0.0
    return 0.5 * u.coverage + 0.5 * u.hit.score / max(top_score, 1e-9) + bonus


def _near_dup(a: str, b: str) -> bool:
    x, y = set(tokens(a)), set(tokens(b))
    return bool(x and y) and len(x & y) / len(x | y) >= 0.5


def select(units_: list[Unit], index: ScopedIndex, max_units: int = 3) -> list[Unit]:
    """Pick the answer sentences: the best matching sentence, companions from the same section,
    and one more section if it adds a fact. A numeric question needs a number in the first section;
    otherwise the section is skipped. Returns [] if nothing qualifies."""
    groups: dict[int, list[Unit]] = {}
    for u in units_:
        groups.setdefault(id(u.hit), []).append(u)
    if not groups:
        return []
    top = max(u.hit.score for u in units_)
    candidates = []
    for g in groups.values():
        anchors = [u for u in g if u.anchor]
        if not anchors:
            continue
        best = max(anchors, key=lambda u: rank(u, top))
        chosen = [u for u in g if u is best or u.coverage >= 0.5 * best.coverage
                  or (best.need_num and best.coverage >= 0.6 and has_number(u.text) and not u.text.startswith("|"))]
        chosen = sorted(sorted(chosen, key=lambda u: -rank(u, top))[:max_units], key=lambda u: u.order)
        if best.need_num and not any(has_number(u.text) and (u is best or u.own > 0) for u in chosen):
            continue
        candidates.append((rank(best, top), best, chosen))
    if not candidates:
        return []
    primary = [c for c in candidates if not any(m in c[1].hit.chunk.chapter.lower() for m in SECONDARY_CHAPTERS)]
    if primary and max(c[0] for c in primary) >= 0.5 * max(c[0] for c in candidates):
        candidates = primary   # FAQ, glossary and appendices only repeat primary sections
    candidates.sort(key=lambda c: -c[0])
    _, best, chosen = candidates[0]
    for _, b2, ch2 in candidates[1:]:
        sec = any(m in b2.hit.chunk.chapter.lower() for m in SECONDARY_CHAPTERS)
        # same subject = it shares at least half (by distinctiveness) of the question words the best sentence matched
        w = index.term_weight
        share = sum(w(t) for t in best.matched & b2.matched) / max(sum(w(t) for t in best.matched), 1e-9)
        if not sec and (b2.fit > 0 or (share >= 0.5 and b2.coverage >= 0.4 * best.coverage)) \
                and (has_number(b2.text) or b2.fit > 0) \
                and not any(_near_dup(b2.text, c.text) for c in chosen):
            chosen.append(b2)
            break
    return chosen
