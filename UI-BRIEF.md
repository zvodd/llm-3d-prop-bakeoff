# UI-BRIEF — model selection + compare a chosen pool

Read this first. You are editing a **purely static** three.js gallery. Work only in
`gallery/` (`index.html`, `app.js`, `styles.css`). Do NOT touch `tools/`, `agents/`,
or `dist/`.

## What exists today

- `gallery/app.js` renders a card grid from `models.json` (`state.items`,
  `state.agents`, `state.props`).
- Agent **chips** in `#agent-chips` filter the grid — but they are single-select
  (clicking one replaces the filter).
- **Compare Mode** (`state.mode === 'compare'`) shows ONE prop across agents via
  `#compare-prop-select` and `#compare-panels`, built in `renderCompareView()`.
  It is hard-capped at 3 columns:
  `dom.comparePanels.style.setProperty('--panel-cols', String(Math.min(Math.max(agentsToShow.length, 1), 3)))`
  and it shows **all** agents, not a chosen subset.
- Models are shipped ONLY inside `models.tar`, unpacked in-browser by libarchive-wasm
  into `blob:` URLs (`state.items[].glb` / `.preview`). Per-file URLs are a fallback.
- **STL files are no longer shipped.** `models.json` items have no `stl` key now.
- There is a Z-up fix toggle (`state.upFix`, `#btn-modal-upfix`) — props are authored
  Z-up (OpenSCAD) and rotated `-PI/2` for three.js Y-up. Keep it working.

## What to build

1. **A real multi-select agent picker.** Replace the single-select chips with a
   control that lets the user select ANY pool of agents (2, 3, 4, … all 11).
   Checkbox-style chips, a dropdown, or a `<details>` panel — your call, but it must
   be obvious which are selected and offer **All** / **None** (or clear) actions.
   Keep it usable with 11 agents.

2. **Gallery follows the selection.** The grid shows only items whose `agent` is in
   the selected pool. The header stats and the sort must reflect the filtered set.

3. **Compare mode compares the SELECTED pool.** `renderCompareView()` must build one
   panel per **selected** agent — not all agents. **Support at least 4 panels
   side-by-side** (remove the 3-column cap; make `--panel-cols` track the real
   count and keep panels readable at 4+, wrapping or narrowing as needed).
   - If fewer than 2 agents are selected when entering compare mode, show a clear
     message telling the user to select more (do not render 1 panel silently).
   - Keep the prop stepper (`#btn-prev-prop` / `#btn-next-prop`) and the per-panel
     placeholder for a selected agent that did not build that prop.
   - A "compare these" affordance from the gallery (e.g. the existing
     `⇄ Compare` card button) should enter compare mode **with the current
     selection**, not reset it.

4. **STL download:** hide or disable the STL button when `item.stl` is absent.
   Never render a dead link.

## Must not regress

- The `models.tar` → libarchive-wasm → `blob:` URL path, and the per-file fallback.
- The modal viewer (open a card, orbit, the Z-up fix toggle, downloads).
- The existing sort control and the stats pill.
- The build: `python3 tools/build_site.py` must still produce `dist/` (9 files).

## Verify before you say done

1. `python3 tools/build_site.py` succeeds.
2. Serve it and check in a real browser: select 4 agents, open Compare Mode, step
   through props, confirm 4 panels render with models. Also confirm selecting 1
   agent shows the "select more" message, and that the gallery filter matches.
3. Report exactly what you ran and what you saw — do not claim it works unverified.

Report back concisely: what changed, how you verified, anything you could not check.
