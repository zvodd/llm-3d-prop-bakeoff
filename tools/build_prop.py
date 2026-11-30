#!/usr/bin/env python3
"""build_prop.py -- turn one scadify recipe into finished prop artifacts.

    build_prop.py <recipe.json> <agent_dir> <prop_id>

Does exactly what the scadify skill documents, deterministically:
  mint_solid -> export_solid(glb) -> export_solid(stl) -> render_standard -> measure_solid
and collects the outputs into:

    <agent_dir>/props/<prop_id>/<prop_id>.glb
    <agent_dir>/props/<prop_id>/<prop_id>.stl
    <agent_dir>/props/<prop_id>/<prop_id>-preview.png
    <agent_dir>/props/<prop_id>/<prop_id>.recipe.json   (the source, copied in)
    <agent_dir>/props/<prop_id>/meta.json

then appends one line to <agent_dir>/built.jsonl.

Exit 0 = prop built. Exit != 0 = it failed (reason on stderr), and nothing is
recorded in built.jsonl. Re-running a prop overwrites its artifacts.

Why a helper instead of raw npx: it removes shell-quoting and path-handling
fragility from the agent loop, so the model only has to author the RECIPE (the
creative part) and call one command.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

def _find_scadify() -> str:
    """Resolve the scadify binary RELATIVE TO THIS SCRIPT, so the same file works
    on the host and inside a container. Order: explicit override, then any
    node_modules/.bin/scadify at the script dir or one/two levels up, then PATH."""
    if os.environ.get("SCADIFY_BIN"):
        return os.environ["SCADIFY_BIN"]
    here = Path(__file__).resolve().parent
    for base in (here, here.parent, here.parent.parent):
        c = base / "node_modules" / ".bin" / "scadify"
        if c.exists():
            return str(c)
    return "scadify"


SCADIFY = _find_scadify()
CALL_TIMEOUT = int(os.environ.get("SCADIFY_TIMEOUT", "180"))


def scadify(tool: str, payload: dict) -> dict:
    proc = subprocess.run(
        [SCADIFY, "call", tool, "--json", json.dumps(payload)],
        capture_output=True,
        text=True,
        timeout=CALL_TIMEOUT,
    )
    out = (proc.stdout or "").strip()
    if proc.returncode != 0:
        raise RuntimeError(f"{tool} exited {proc.returncode}: {(proc.stderr or out)[:600]}")
    # scadify may print npm noise before the JSON object; take from the first '{'
    start = out.find("{")
    if start < 0:
        raise RuntimeError(f"{tool} produced no JSON: {out[:300]}")
    try:
        return json.loads(out[start:])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{tool} JSON parse failed: {exc}: {out[start:start+300]}") from exc


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    recipe_path, agent_dir, prop_id = sys.argv[1], Path(sys.argv[2]), sys.argv[3]

    try:
        recipe = json.loads(Path(recipe_path).read_text())
    except Exception as exc:  # noqa: BLE001
        print(f"BAD RECIPE {recipe_path}: {exc}", file=sys.stderr)
        return 3

    if not isinstance(recipe, dict) or "parts" not in recipe:
        print(f"BAD RECIPE {recipe_path}: needs an object with a 'parts' map", file=sys.stderr)
        return 3

    dest = agent_dir / "props" / prop_id
    dest.mkdir(parents=True, exist_ok=True)

    try:
        t0 = time.time()
        minted = scadify("mint_solid", {"recipe": recipe})
        ref = minted.get("ref")
        if not ref:
            raise RuntimeError(f"mint_solid returned no ref: {minted}")

        artifacts = {}
        for fmt in ("glb", "stl"):
            r = scadify("export_solid", {"ref": ref, "format": fmt})
            src = r.get("path")
            if src and Path(src).exists():
                target = dest / f"{prop_id}.{fmt}"
                shutil.copy2(src, target)
                artifacts[fmt] = {"file": target.name, "sha256": r.get("sha256")}

        shot = scadify("render_standard", {"ref": ref, "size": 1024})
        src = shot.get("path")
        if src and Path(src).exists():
            target = dest / f"{prop_id}-preview.png"
            shutil.copy2(src, target)
            artifacts["preview"] = {"file": target.name}

        measured = scadify("measure_solid", {"ref": ref})

        shutil.copy2(recipe_path, dest / f"{prop_id}.recipe.json")

        meta = {
            "prop_id": prop_id,
            "title": recipe.get("title", prop_id),
            "ref": ref,
            "units": recipe.get("units", "dm"),
            "seed": recipe.get("seed"),
            "parts": sorted((recipe.get("parts") or {}).keys()),
            "artifacts": artifacts,
            "measure": measured,
            "seconds": round(time.time() - t0, 2),
        }
        (dest / "meta.json").write_text(json.dumps(meta, indent=2))

        with (agent_dir / "built.jsonl").open("a") as fh:
            fh.write(json.dumps({
                "prop_id": prop_id,
                "ref": ref,
                "artifacts": list(artifacts),
                "seconds": meta["seconds"],
                "ts": int(time.time()),
            }) + "\n")

        print(json.dumps({"ok": True, "prop_id": prop_id, "ref": ref,
                          "artifacts": sorted(artifacts),
                          "seconds": meta["seconds"]}))
        return 0

    except Exception as exc:  # noqa: BLE001
        print(f"FAILED {prop_id}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
