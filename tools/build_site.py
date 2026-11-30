#!/usr/bin/env python3
"""build_site.py -- build the whole static site into dist/.

    python3 tools/build_site.py

Three things happen, in order:

1. **Bun bundles the app.** `gallery/index.html` is the entry point; Bun follows
   the module script and the stylesheet, resolves `three` / `three/addons/*`
   from node_modules, and emits a hashed JS + CSS plus a rewritten index.html.
   (Bun is a build-time tool only — the output has no runtime dependency on it.)

2. **The models are copied in** and `models.json` is written, exactly as before.

3. **The models are also packed into `models.tar`.** The page fetches that one
   file and unpacks it in the browser with libarchive-wasm, so the gallery makes
   a single request instead of ~480. libarchive itself is loaded from a CDN with
   a vendored local copy as the fallback, and if any of that fails the plain
   per-file URLs under ./models/ are used unchanged.

Everything in dist/ is static: any bare HTTP server (or any static host) can
serve it, and `python3 -m http.server --directory dist` still works.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = ROOT / "agents"
GALLERY_SRC = ROOT / "gallery"


def load_dotenv() -> None:
    """Read repo-local .env without overriding real environment variables."""
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value:
            os.environ.setdefault(key, value)


load_dotenv()

DIST = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else (ROOT / os.environ.get("DIST_DIR", "dist")).resolve()
)

# Default build is COMPACT: models ship only inside models.tar, so dist/ is a
# handful of files (important for hosts that cap file counts). Pass
# --with-fallback to also write every model as its own file, which restores the
# per-file fallback path if the archive/wasm ever fails to load.
WITH_FALLBACK = "--with-fallback" in sys.argv
# STL files are 8.5 MB of the 18.9 MB archive and nothing in the viewer needs
# them (they were only ever a download extra). Off by default; --with-stl restores.
WITH_STL = "--with-stl" in sys.argv


def find_bun() -> str | None:
    for cand in (
        os.environ.get("BUN"),
        shutil.which("bun"),
        str(ROOT / "node_modules" / ".bin" / "bun"),
    ):
        if cand and Path(cand).exists():
            return cand
    return None


def prop_order() -> tuple[list[str], dict[str, int]]:
    ids = [p["id"] for p in json.loads((ROOT / "props.json").read_text())["props"]]
    return ids, {pid: i for i, pid in enumerate(ids)}


def agent_dirs() -> list[Path]:
    if not AGENTS_DIR.is_dir():
        return []
    return sorted(
        p for p in AGENTS_DIR.iterdir()
        if p.is_dir() and not p.name.startswith("_") and (p / "props").is_dir()
    )


def bundle() -> None:
    bun = find_bun()
    if not bun:
        raise SystemExit(
            "bun not found. Install it (curl -fsSL https://bun.sh/install | bash) "
            "or point BUN at the binary, then re-run."
        )
    print(f"[bundle] bun {bun}")
    r = subprocess.run(
        [bun, "build", "gallery/index.html", "--outdir", str(DIST)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if r.returncode != 0:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"bun build failed ({r.returncode})")
    for line in (r.stdout or "").strip().splitlines():
        print("  " + line)


def copy_libarchive() -> None:
    src = GALLERY_SRC / "vendor" / "libarchive"
    dst = DIST / "vendor" / "libarchive"
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    # The Emscripten glue resolves "libarchive.wasm" against the PAGE, not the
    # module, so it must also exist at the site root or instantiation aborts.
    wasm = src / "libarchive.wasm"
    if wasm.is_file():
        shutil.copy2(wasm, DIST / "libarchive.wasm")


def build_models() -> dict:
    ids, order = prop_order()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    # 1. the bundled app (hashed js/css + rewritten index.html)
    bundle()

    # 2. libarchive (CDN-first, this is the local fallback)
    copy_libarchive()

    # 3. models + index
    items: list[dict] = []
    agents_seen: list[str] = []
    for agent in agent_dirs():
        agent_name = agent.name
        have = False
        for prop_dir in sorted((agent / "props").iterdir()):
            if not prop_dir.is_dir():
                continue
            prop_id = prop_dir.name
            glb = prop_dir / f"{prop_id}.glb"
            if not glb.is_file():
                continue
            copied = {"glb": glb.name}
            stl = prop_dir / f"{prop_id}.stl"
            if WITH_STL and stl.is_file():
                copied["stl"] = stl.name
            preview = prop_dir / f"{prop_id}-preview.png"
            if preview.is_file():
                copied["preview"] = preview.name

            if WITH_FALLBACK:
                out = DIST / "models" / agent_name / prop_id
                out.mkdir(parents=True, exist_ok=True)
                for name in copied.values():
                    shutil.copy2(prop_dir / name, out / name)

            meta = {}
            mp = prop_dir / "meta.json"
            if mp.is_file():
                try:
                    meta = json.loads(mp.read_text())
                except Exception:  # noqa: BLE001
                    meta = {}
            measure = meta.get("measure") or {}
            parts = meta.get("parts")
            if isinstance(parts, list):
                parts = len(parts)
            elif parts is None and isinstance(measure.get("parts"), list):
                parts = len(measure["parts"])

            base = f"./models/{agent_name}/{prop_id}"
            items.append({
                "agent": agent_name,
                "prop": prop_id,
                "title": meta.get("title") or prop_id,
                "glb": f"{base}/{copied['glb']}",
                "stl": f"{base}/{copied['stl']}" if "stl" in copied else None,
                "preview": f"{base}/{copied['preview']}" if "preview" in copied else None,
                "parts": parts,
                "triangles": measure.get("triangles"),
                "size_cm": measure.get("size"),
            })
            have = True
        if have:
            agents_seen.append(agent_name)

    items.sort(key=lambda it: (order.get(it["prop"], 10_000), it["prop"], it["agent"]))
    packs = {name: f"./packs/{name}.tar" for name in agents_seen}
    payload = {
        "count": len(items),
        "agents": agents_seen,
        "props": ids,
        "packs": packs,
        "items": items,
    }
    (DIST / "models.json").write_text(json.dumps(payload, indent=2))
    return payload


def write_archives() -> tuple[int, int]:
    """Pack each agent's model files into its own dist/packs/<agent>.tar.

    Reading from `agents/` (not `dist/models/`) means the packs are complete even
    in the compact build, where no per-file copies are written. One archive per
    agent is what lets the page fetch only the agents in the selected pool.
    """
    packs_dir = DIST / "packs"
    packs_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for agent in agent_dirs():
        n = 0
        with tarfile.open(packs_dir / f"{agent.name}.tar", "w") as tf:
            for prop_dir in sorted((agent / "props").iterdir()):
                if not prop_dir.is_dir():
                    continue
                prop_id = prop_dir.name
                if not (prop_dir / f"{prop_id}.glb").is_file():
                    continue
                for f in sorted(prop_dir.iterdir()):
                    if f.is_file() and f.name in (
                        f"{prop_id}.glb", f"{prop_id}-preview.png",
                    ):
                        tf.add(f, arcname=f"models/{agent.name}/{prop_id}/{f.name}")
                        n += 1
                    elif WITH_STL and f.is_file() and f.name == f"{prop_id}.stl":
                        tf.add(f, arcname=f"models/{agent.name}/{prop_id}/{f.name}")
                        n += 1
        total += n
    return total, len(list(packs_dir.glob("*.tar")))


def main() -> int:
    payload = build_models()
    n, npacks = write_archives()
    files = sum(1 for p in DIST.rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    pack_bytes = sum(p.stat().st_size for p in (DIST / "packs").glob("*.tar"))
    print(f"[done] {DIST}")
    print(f"  {payload['count']} props from {len(payload['agents'])} agents")
    print(f"  {files} files, {size/1e6:.1f} MB  "
          f"({npacks} packs: {n} entries, {pack_bytes/1e6:.1f} MB)")
    print(f"  serve: python3 -m http.server 8099 --directory {DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
