"""API-key authentication. The caller's team comes from the key record, never from request content.

Only SHA-256 digests of keys are stored. The keys file is re-read when it changes, so revoking a
key takes effect without a restart.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
from dataclasses import dataclass
from pathlib import Path

VALID_TEAMS = ("hr", "finance", "general")


@dataclass(frozen=True)
class Principal:
    key_id: str   # public label such as "hr_key"; safe to log
    team: str


def digest(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


class KeyStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._mtime = None
        self._records: list[dict] = []

    def _load(self) -> list[dict]:
        with self._lock:
            try:
                m = self.path.stat().st_mtime_ns
            except FileNotFoundError:
                self._records, self._mtime = [], None
                return self._records
            if m != self._mtime:
                self._records = json.loads(self.path.read_text()).get("keys", [])
                self._mtime = m
            return self._records

    def authenticate(self, raw_key: str | None) -> Principal | None:
        if not raw_key:
            return None
        d = digest(raw_key.strip())
        found = None
        for rec in self._load():            # no early exit: same work for every attempt
            if hmac.compare_digest(rec["sha256"], d) and not rec.get("revoked", False):
                found = rec
        return Principal(found["key_id"], found["team"]) if found else None

    # -- administration ------------------------------------------------------------
    def _save(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"keys": records}, indent=2))
        tmp.replace(self.path)

    def create(self, key_id: str, team: str, raw_key: str | None = None) -> str:
        if team not in VALID_TEAMS:
            raise ValueError(f"team must be one of {VALID_TEAMS}")
        raw = raw_key or "sk_" + secrets.token_urlsafe(32)
        recs = [r for r in self._load() if r["key_id"] != key_id]
        recs.append({"key_id": key_id, "team": team, "sha256": digest(raw), "revoked": False})
        self._save(recs)
        return raw

    def revoke(self, key_id: str) -> bool:
        recs = [dict(r) for r in self._load()]
        hit = False
        for r in recs:
            if r["key_id"] == key_id:
                r["revoked"], hit = True, True
        self._save(recs)
        return hit

    def list(self) -> list[dict]:
        return [{k: v for k, v in r.items() if k != "sha256"} for r in self._load()]


def extract_key(headers) -> str | None:
    """Accept `Authorization: Bearer <key>` or `X-API-Key: <key>`."""
    auth = headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("x-api-key")
