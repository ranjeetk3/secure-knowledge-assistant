"""Runtime settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _p(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, str(default)))


@dataclass(frozen=True)
class Settings:
    docs_dir: Path
    keys_file: Path
    audit_log: Path
    chunk_mode: str          # "subsection" (default) or "chapter" for the handbook
    embedder: str            # "hash" (offline, default) or "st" (sentence-transformers)
    reranker: str            # "heuristic" (default) or "cross-encoder"
    llm_model: str
    use_llm: bool            # True only when ANTHROPIC_API_KEY is present and SKA_USE_LLM != 0
    top_k: int

    @staticmethod
    def load() -> "Settings":
        use_llm = bool(os.environ.get("ANTHROPIC_API_KEY")) and os.environ.get("SKA_USE_LLM", "1") != "0"
        return Settings(
            docs_dir=_p("SKA_DOCS_DIR", ROOT / "data" / "docs"),
            keys_file=_p("SKA_KEYS_FILE", ROOT / "data" / "keys.json"),
            audit_log=_p("SKA_AUDIT_LOG", ROOT / "data" / "audit.jsonl"),
            chunk_mode=os.environ.get("SKA_CHUNK_MODE", "subsection"),
            embedder=os.environ.get("SKA_EMBEDDER", "hash"),
            reranker=os.environ.get("SKA_RERANKER", "heuristic"),
            llm_model=os.environ.get("SKA_LLM_MODEL", "claude-sonnet-4-5"),
            use_llm=use_llm,
            top_k=int(os.environ.get("SKA_TOP_K", "5")),
        )


# One reply for "missing", "restricted" and "irrelevant". Never vary it.
NOT_FOUND_MESSAGE = "I don't know. I couldn't find this in the documents available to you."
