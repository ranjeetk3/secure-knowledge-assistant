"""Tokenising, light stemming and sentence splitting shared by indexing and answering."""
from __future__ import annotations

import re

STOPWORDS = set("""
a an the of to in on at for from by with and or but if as is are was were be been being am do does did done
can could should would will shall may might must have has had having i me my we our us you your he she it its
they them their this that these those there here what which who whom whose when where why how many much long soon
often tell give show please about any some no not than then so such into out up over under again also
get got need needs want per each every other another one new
minimum maximum length time regular typical usual total amount spend exactly approximately
""".split())

_TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


IRREGULAR = {"paid": "pay", "repaid": "repay", "left": "leave", "taken": "take", "given": "give", "bought": "buy"}


def stem(w: str) -> str:
    w = IRREGULAR.get(w, w)
    if len(w) <= 3 or w.isdigit():
        return w
    for suf, rep in (("ies", "y"), ("ments", ""), ("ment", ""), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: len(w) - len(suf)] + rep
            break
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def tokens(text: str, drop_stop: bool = True) -> list[str]:
    """Lower-cased, stemmed content words. A hyphenated word yields the compound plus its
    longer parts ("check-ins" -> "check-in", "check")."""
    out = []
    for t in _TOKEN.findall(text.lower()):
        parts = [t] if "-" not in t else [t] + [p for p in t.split("-") if len(p) > 3]
        for p in parts:
            if drop_stop and p in STOPWORDS:
                continue
            out.append(stem(p))
    return out


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(*])")


def units(text: str) -> list[tuple[str, str]]:
    """Split a section into answerable units: sentences, bullet items and table rows.
    Returns (display_text, context) pairs; context is the table header row for table rows."""
    out: list[tuple[str, str]] = []
    header = ""
    in_table = False
    for line in text.splitlines():
        line = line.strip()
        if not line:
            in_table = False
            continue
        if line.startswith("|"):
            if re.fullmatch(r"\|?[\s:\-|]+\|?", line):
                continue
            if not in_table:
                header, in_table = line, True
                continue  # header row is context for the rows below
            out.append((line, header))
            continue
        in_table = False
        line = re.sub(r"^[-*]\s+", "", line)
        out.extend((s.strip(), "") for s in _SENT.split(line) if s.strip())
    return out


NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twice", "half"}


def has_number(text: str) -> bool:
    return bool(re.search(r"\d", text)) or bool(set(re.findall(r"[a-z]+", text.lower())) & NUMBER_WORDS)


# Query words that policy documents usually phrase differently. A question word counts as present
# when the word itself or any of these alternatives (all stemmed) appears.
ALTERNATIVES = {
    "clos": ["hour", "shutdown", "open"], "shut": ["clos", "shutdown"],
    "length": ["charact", "long"], "vacation": ["leave", "annual"], "fly": ["air", "flight"], "pay": ["salary", "reimburs"],
    "month": ["month"], "regular": ["other", "employee"], "salary": ["pay", "base"], "boss": ["manager"],
    "cost": ["allowanc", "expens", "fee"], "quit": ["resign", "notice"], "fired": ["terminat"],
    "wfh": ["remote", "home"], "resolv": ["outcom", "result", "decision"], "perk": ["benefit"], "refund": ["reimburs", "claim"],
}
