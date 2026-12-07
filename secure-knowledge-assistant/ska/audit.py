"""Append-only JSON-lines audit log.

Each record has: ts, key_id, team, tool, query, outcome, results (count), flags.
It never stores raw API keys, and never stores document text or titles from search results.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

MAX_QUERY = 500


class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def record(self, *, tool: str, query: str, outcome: str, principal=None, results: int = 0,
               flags: list[str] | None = None) -> None:
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "key_id": principal.key_id if principal else None,
            "team": principal.team if principal else None,
            "tool": tool,
            "query": (query or "")[:MAX_QUERY],
            "outcome": outcome,           # ok | not_found | unauthorized | error
            "results": results,
            "flags": flags or [],
        }
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
