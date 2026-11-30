#!/usr/bin/env python3
"""missing.py <agent_dir> -- print the prop ids that agent has NOT built yet."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: missing.py <agent_dir>", file=sys.stderr)
        return 2
    agent = Path(sys.argv[1])
    ids = [p["id"] for p in json.loads((ROOT / "props.json").read_text())["props"]]
    built: set[str] = set()
    f = agent / "built.jsonl"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                built.add(json.loads(line)["prop_id"])
            except Exception:  # noqa: BLE001
                pass
    print(" ".join(i for i in ids if i not in built))
    return 0


if __name__ == "__main__":
    sys.exit(main())
