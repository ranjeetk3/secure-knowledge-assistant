import dataclasses
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ska.auth import Principal  # noqa: E402
from ska.config import Settings  # noqa: E402
from ska.service import KnowledgeService  # noqa: E402


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ska")
    s = dataclasses.replace(Settings.load(), keys_file=tmp / "keys.json", audit_log=tmp / "audit.jsonl", use_llm=False)
    svc = KnowledgeService(s)
    keys = {t: svc.keys.create(f"{t}_key", t) for t in ("hr", "finance", "general")}
    return svc, keys, tmp


@pytest.fixture(scope="session")
def svc(env):
    return env[0]


@pytest.fixture(scope="session")
def keys(env):
    return env[1]


def principal(team):
    return Principal(f"{team}_key", team)
