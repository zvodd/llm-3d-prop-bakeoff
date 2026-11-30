# Props Bakeoff

A head-to-head model bakeoff: each model drives its own coding agent in its own
subfolder, builds the **same** list of 26 environment props with `scadify`, and the
results are published as a browsable, purely static 3D gallery.

The repo contains the worklist, the shared brief, deterministic build tooling, the
runners and the site generator. You supply the agent launcher and whatever model
entitlement you want to compare — no credentials or subscriptions are included.

## Layout

```
props.json              the worklist: 26 props (id, title, dims, hint, palette)
BRIEF.md                the instruction every agent follows (scadify recipe format + rules)
run_bakeoff.sh          launch the agents, each in agents/<slug>/
resume_agent.sh         re-drive one agent through only its MISSING props
resume_codex_agent.sh   same, for a model driven by the native codex CLI
finish_bakeoff.sh       retry every agent with missing props until they finish
queue_step.sh           wait until the others finish, then retry a starved agent
tools/build_prop.py     recipe -> mint + glb + stl + preview PNG + measure, into props/<id>/
tools/missing.py        print the prop ids an agent has not built yet
tools/summarize.py      roll up every agent's built.jsonl -> table (+ SUMMARY.md with --write)
tools/build_site.py     BUILD: bun bundles the app -> dist/, writes models.json,
                        packs models.tar (no server logic at runtime)
gallery/                static site source: index.html, app.js, styles.css, vendor/
                        vendor/three = three.js r187 (bundled in by Bun)
                        vendor/libarchive = libarchive-wasm (local fallback for the CDN)
dist/                   GENERATED: static site (gitignored) — ~22 files
                        index.html + hashed js/css + models.json
                        + packs/<agent>.tar (one per agent) + libarchive.wasm
                        + vendor/libarchive/  (models live ONLY in the packs;
                        see --with-fallback)
agents/<slug>/          one agent: recipes/, props/, built.jsonl, agent.log, exit.code
```

## Configuration

Copy `.env.example` to `.env` and fill in only what your machine needs. `.env` is
gitignored; `.env.example` is the tracked sample. Values already present in the
environment win over the file, so CI and one-off commands can override anything.

| key | purpose |
|---|---|
| `BUN` | bun binary for the site build (blank = resolve from `PATH` / `node_modules/.bin`) |
| `CCNOUS`, `CCCLAUDE`, `CODEX`, `CLAUDE` | agent launcher commands (blank = name on `PATH`) |
| `DIST_DIR` | build output directory, relative to the repo root (default `dist`) |
| `AGENT_TIMEOUT` | per-agent timeout in seconds (default 10800) |

No absolute paths live in the scripts.

## Running

Install `scadify`, make a launcher available on `PATH` (or set it in `.env`), then:

```bash
./run_bakeoff.sh                 # one agent per model, each in agents/<slug>/
./finish_bakeoff.sh              # retry anything that died partway
python3 tools/summarize.py --write
python3 tools/build_site.py      # -> dist/
```

The runners take the launcher command from the environment so the repo stays
agnostic about which harness or provider you use. Each slug→model mapping lives in
the runner scripts; edit it to match the models you have access to.

## GitHub Actions + GitHub Pages

`.github/workflows/build.yml` builds the gallery with no secrets and no `.env`:
checkout → `npm ci` → install bun → `python3 tools/build_site.py` → verify
`dist/models.json` → publish `dist/` as a Pages artifact → deploy.

**One-time setup in the repo:** Settings → Pages → Build and deployment →
**Source: GitHub Actions**. Nothing else — no `gh-pages` branch, no base path.

The site works at `https://<user>.github.io/<repo>/` unchanged because every URL
in the build is relative (`./index-*.js`, `./models.tar`, `./vendor/libarchive/`),
so no `base`/`baseUrl` configuration is needed for project pages.

Builds run on pushes to `main` and on pull requests; only `main` deploys. The
`deploy` job is skipped for PRs.

Sizing notes: the published site is ~17 MB (`models.tar` is ~13 MB), well inside
the Pages limits. Pages allows 1 GB per site and soft-caps bandwidth at 100 GB per
month — roughly 5,000 full page loads a month on this payload.

## The gallery is static — no Python server

The gallery is plain files:

```bash
python3 tools/build_site.py                    # -> dist/  (bundled app + models + models.tar)
python3 -m http.server 8099 --directory dist   # any bare static server works
```

`build_site.py` does three things:

1. **Bun bundles the app.** `gallery/index.html` is the entry point; Bun follows the
   module script and stylesheet, resolves `three` / `three/addons/*` from
   `node_modules`, and emits a hashed JS + CSS with a rewritten `index.html`.
   Bun is build-time only (`npm i bun` or https://bun.sh — point `BUN` at the binary).
2. **Copies the models in** and writes `models.json`.
3. **Packs them per agent into `packs/<agent>.tar`.** The page fetches only the
   packs for the agents currently selected, and unpacks each in the browser with
   **libarchive-wasm**. libarchive is loaded from jsDelivr with a **vendored local
   copy as the fallback**.

The default build is **compact — about 22 files total**, with the models living only
inside the per-agent packs. First paint fetches just the default 4-agent pool, so a
visitor never downloads the whole bakeoff. There is no per-file fallback path; to get
one back, build with:

```bash
python3 tools/build_site.py --with-fallback   # also writes models/<agent>/<prop>/*
```

STL files are excluded by default — nothing in the viewer needs them, and they
roughly double the archive size. Restore them with `--with-stl`.

So `dist/` is self-contained and can go on any static host — no runtime logic, no
API, no server-side dependency. `libarchive.wasm` sits at the site root because the
Emscripten glue resolves it against the page, not the module.

Three.js r187 is bundled in (so no CDN at runtime), and `gallery/vendor/libarchive/`
carries the fallback copy of libarchive-wasm.

## The UI

The gallery shows every prop as a card. A multi-select agent picker filters the grid
to any pool of models, and **Compare Mode** renders one panel per selected agent for
a single prop — pick two, three, four or more and step through the props
side-by-side.

Only the **default pool of four Claude agents** (`claude-fable-5-2`,
`claude-opus-5-5`, `claude-sonnet-5-5`, `haiku-5.5`) is fetched and shown on first
load. Selecting any other agent lazily downloads that agent's pack, so the page
never pays for models nobody asked to see. Change the default in `DEFAULT_AGENTS` in
`gallery/app.js`.

The Z-up fix (OpenSCAD props are +Z up; three.js is +Y up) is a toggle in the viewer.

## How an agent builds a prop

1. Author `recipes/<prop_id>.json` (an OpenSCAD "recipe" — the model is source).
2. `python3 ../../tools/build_prop.py recipes/<prop_id>.json . <prop_id>`
3. Repeat for the next prop.

`build_prop.py` does the whole deterministic sequence (`mint_solid` →
`export_solid` glb + stl → `render_standard` → `measure_solid`) and records the
result in `built.jsonl`. Progress is therefore always measurable with
`wc -l built.jsonl` — never take the model's word for it.

## Notes

- A single agent that finishes its props but never exits can hold a "wait for
  others" guard open. Kill it by PID, not by pattern.
- Recipes use `units: "cm"` throughout, matching `props.json` dims.
- Generated output (`dist/`, the zip, logs, local config) is gitignored; commit
  source and recipes only.

## Status

See `SUMMARY.md` (regenerated by `summarize.py --write`) for the tally of the run
that produced the bundled results.
