#!/usr/bin/env python3
"""summarize.py -- roll up every agent's built.jsonl into a progress report.

    python3 tools/summarize.py [--write]

Prints a per-agent table (built / total, missing props, artifacts) and with
--write also drops SUMMARY.md next to props.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_props() -> list[dict]:
    return json.loads((ROOT / "props.json").read_text())["props"]


def agent_dirs() -> list[Path]:
    d = ROOT / "agents"
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith("_"))


def read_built(agent: Path) -> dict[str, dict]:
    f = agent / "built.jsonl"
    out: dict[str, dict] = {}
    if not f.exists():
        return out
    for line in f.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        out[rec.get("prop_id", "?")] = rec
    return out


def probe(url: str) -> str:
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return "up" if r.status == 200 else f"http{r.status}"
    except Exception:  # noqa: BLE001
        return "down"


def main() -> int:
    props = load_props()
    ids = [p["id"] for p in props]
    total = len(ids)
    write = "--write" in sys.argv

    agents = agent_dirs()
    if not agents:
        print("no agent folders yet")
        return 0

    lines = [
        "# Prop pack — build summary",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M:%S')} · {total} props per agent · "
        f"{len(agents)} agents · target {total * len(agents)} artifacts",
        "",
        "| agent | built | missing | status |",
        "|---|---|---|---|",
    ]
    grand = 0
    detail: list[str] = []
    for a in agents:
        built = read_built(a)
        got = [i for i in ids if i in built]
        missing = [i for i in ids if i not in built]
        grand += len(got)
        exit_code = (a / "exit.code")
        ec = exit_code.read_text().strip() if exit_code.exists() else "running"
        state = "DONE" if not missing else f"{len(missing)} to go"
        lines.append(f"| `{a.name}` | {len(got)}/{total} | {len(missing)} | {state} (exit {ec}) |")
        detail.append(f"\n### {a.name}\n\n- built: {', '.join(got) or '—'}\n- missing: {', '.join(missing) or '—'}")

    lines += ["", f"**Total built: {grand}/{total * len(agents)}**", ""] + detail
    report = "\n".join(lines)

    # console view
    print(f"agents: {', '.join(a.name for a in agents)}")
    print(f"total built: {grand}/{total * len(agents)}")
    for a in agents:
        built = read_built(a)
        got = [i for i in ids if i in built]
        missing = [i for i in ids if i not in built]
        ec = (a / "exit.code").read_text().strip() if (a / "exit.code").exists() else "running"
        print(f"  {a.name:22s} {len(got):2d}/{total}  exit={ec}  missing={len(missing)}")

    if write:
        (ROOT / "SUMMARY.md").write_text(report)
        print(f"wrote {ROOT / 'SUMMARY.md'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
