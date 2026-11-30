# BRIEF — environmental prop pack

You are building **3D environment props** for a game/level asset pack, using the
`scadify` tool. You are one of three agents; each agent builds **the same full
list** in its own folder so the results can be compared. Only your own folder
matters.

## Your task

Build **every prop listed in `../../props.json`**, in order, one at a time.

For each prop you must:

1. **Author a recipe** — a JSON file at `recipes/<prop_id>.json`.
2. **Build it** with the helper:
   ```bash
   python3 ../../tools/build_prop.py recipes/<prop_id>.json . <prop_id>
   ```
   That single command mints, exports `.glb` + `.stl`, renders a preview PNG, and
   measures the model. It prints `{"ok": true, ...}` on success.
3. Move on to the next prop.

Do **not** invent your own scadify invocation — use `build_prop.py` exactly as above.

## The recipe format (this is the whole craft)

```jsonc
{
  "kind": "scad",              // "scad" (an OpenSCAD program) or "csg"
  "title": "Wooden Shipping Crate",
  "units": "cm",               // keep "cm"; exports normalize to metres at 1:1
  "seed": 11,
  "program": "module plank(w,h,t){ cube([w,h,t], center=true); }",
  "parts": {                   // every entry becomes a NAMED, tinted mesh
    "walls": "...opencad statements...",
    "floor": "translate([0,0,-3]) cube([60,60,3], center=true);",
    "posts": "for(i=[-1,1]) for(j=[-1,1]) translate([28*i,28*j,4]) cube([5,5,60], center=true);"
  },
  "tints": { "walls": "#8a6a43", "floor": "#6f5334", "posts": "#5c4426" }
}
```

Rules that matter:

- **`units` stays `"cm"`** and the numbers you write are centimetres.
  `props.json` gives each prop's `dims` in cm — use those numbers directly, so a
  `60x60x60 cm` crate is built from pieces like `cube([60,60,3])`. scadify
  normalizes the export to metres at 1:1, so do not rescale.
- Use `parts` (plural named pieces) — NOT one anonymous blob. A crate = walls +
  floor + posts. A tree = trunk + foliage. This is what makes the prop read well.
- Give every part a `tints` colour (hex). Use the `palette` given in `props.json`
  as your guide.
- OpenSCAD available: `cube`, `cylinder`, `sphere`, `polyhedron`, `translate`,
  `rotate`, `scale`, `for`, `module`, `union`, `difference`, `hull`, `mirror`.
- **`program` holds the `module` definitions; `parts` calls them.** Keep module
  code in `program` and the placement/calls in `parts`.
- Deterministic: same recipe + seed = same mesh. Do not use `$fn` randomness.

## Worked example (a real, working recipe)

```jsonc
{"kind":"scad","title":"Wooden Shipping Crate","units":"cm","seed":11,
 "program":"module crate(){ for(i=[-2:2]) translate([0,i*11,0]) cube([56,8,3],center=true); for(j=[-2:2]) translate([j*11,0,0]) cube([8,56,3],center=true); }",
 "parts":{"walls":"crate();","floor":"translate([0,0,-3]) cube([60,60,3],center=true);",
          "posts":"for(i=[-1,1]) for(j=[-1,1]) translate([28*i,28*j,4]) cube([5,5,60],center=true);"},
 "tints":{"walls":"#8a6a43","floor":"#6f5334","posts":"#5c4426"}}
```

## Rules

- Work **strictly in order** through `props.json`. One prop at a time.
- Read `../../props.json` yourself — it carries each prop's `title`, `dims`, `hint`
  and `palette`. Follow the `hint`; it describes the shape that is wanted.
- If `build_prop.py` fails, **read the error**, fix the recipe (usually bad
  OpenSCAD syntax or a module used before it is defined), and retry that prop.
  Do not skip a prop — every prop must end up in `built.jsonl`.
- Keep every command inside this folder. Do not touch other agents' folders.
- Track progress: `wc -l built.jsonl` should reach the number of props in
  `props.json`.

## You are done when

`built.jsonl` has one line for **every** prop in `../../props.json`.

Then reply with the single line: `ALL_DONE <built_count>/<total>`
