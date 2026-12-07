"""Key administration CLI.

  python -m ska.keys create hr_key hr        # prints the raw key once
  python -m ska.keys revoke hr_key
  python -m ska.keys list
  python -m ska.keys seed-demo               # hr_key / finance_key / general_key + data/demo_keys.json
"""
from __future__ import annotations

import json
import sys

from .auth import KeyStore
from .config import Settings


def main(argv: list[str]) -> int:
    s = Settings.load()
    ks = KeyStore(s.keys_file)
    cmd = argv[0] if argv else ""
    if cmd == "create" and len(argv) == 3:
        print(ks.create(argv[1], argv[2]))
    elif cmd == "revoke" and len(argv) == 2:
        print("revoked" if ks.revoke(argv[1]) else "no such key")
    elif cmd == "list":
        print(json.dumps(ks.list(), indent=2))
    elif cmd == "seed-demo":
        if s.keys_file.exists() and "--force" not in argv:
            print(f"{s.keys_file} exists; use --force to replace")
            return 0
        demo = {f"{t}_key": ks.create(f"{t}_key", t) for t in ("hr", "finance", "general")}
        out = s.keys_file.with_name("demo_keys.json")
        out.write_text(json.dumps(demo, indent=2))
        print(f"wrote {s.keys_file} and {out} (demo only; do not commit)")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
