#!/usr/bin/env python3
"""Generates recipes/<id>.json for the prop pack (all geometry in cm, z-up, base at z=0)."""
import json, math, os, random, sys

R = {}


def n(v):
    return f"{round(float(v), 2):g}"


def v3(x, y, z):
    return f"[{n(x)},{n(y)},{n(z)}]"


def box(w, d, h, x=0, y=0, z=0, rot=None):
    """box centred in xy at (x,y), base at z; optional rotation about its own centre"""
    r = f"rotate({v3(*rot)}) " if rot else ""
    return f"translate({v3(x, y, z + h / 2)}) {r}cube({v3(w, d, h)},center=true);"


def cyl(r1, h, x=0, y=0, z=0, r2=None, fn=16):
    r2 = r1 if r2 is None else r2
    return f"translate({v3(x, y, z)}) cylinder(h={n(h)},r1={n(r1)},r2={n(r2)},$fn={fn});"


def limb(p1, p2, r1, r2=None, fn=8):
    r2 = r1 if r2 is None else r2
    return (f"hull(){{translate({v3(*p1)}) sphere(r={n(r1)},$fn={fn}); "
            f"translate({v3(*p2)}) sphere(r={n(r2)},$fn={fn});}}")


def chain(pts, radii, fn=8):
    return " ".join(limb(pts[i], pts[i + 1], radii[i], radii[i + 1], fn) for i in range(len(pts) - 1))


def beam(p1, p2, t, d):
    """square-ish beam between two points (hull of two small cubes)"""
    return (f"hull(){{translate({v3(*p1)}) cube({v3(t, d, t)},center=true); "
            f"translate({v3(*p2)}) cube({v3(t, d, t)},center=true);}}")


def blob(x, y, z, sx, sy, sz, rot=(0, 0, 0), fn=7):
    return f"translate({v3(x, y, z)}) scale({v3(sx, sy, sz)}) rotate({v3(*rot)}) sphere(r=1,$fn={fn});"


def recipe(pid, title, parts, tints, program="", seed=11):
    assert set(parts) == set(tints), pid
    R[pid] = {"kind": "scad", "title": title, "units": "cm", "seed": seed,
              "program": program or "module unit(){ cube([1,1,1],center=true); }",
              "parts": {k: (" ".join(v) if isinstance(v, list) else v) for k, v in parts.items()},
              "tints": tints}


J = " ".join
CUT = "translate([0,0,-100]) cube([600,600,200],center=true);"

# ---------------------------------------------------------------- crate
slats = []
for i in range(5):
    z = 3 + i * 11.2
    for s in (-1, 1):
        slats.append(box(50, 2, 9.2, 0, s * 28, z))
        slats.append(box(2, 50, 9.2, s * 28, 0, z))
rim = [box(60, 5, 3, 0, s * 27.5, 57) for s in (-1, 1)] + [box(5, 50, 3, s * 27.5, 0, 57) for s in (-1, 1)]
recipe("crate", "Wooden Shipping Crate", {
    "walls": slats,
    "posts": [box(6, 6, 57, sx * 27, sy * 27, 0) for sx in (-1, 1) for sy in (-1, 1)],
    "floor": [box(58, 58, 3)],
    "lid": [box(9.4, 51, 2, i * 10.2, 0, 56) for i in range(-2, 3)],
    "lid_rim": rim + [box(50, 5, 1.2, 0, 0, 58)],
    "interior": [box(53, 53, 52, 0, 0, 3)],
}, {"walls": "#8a6a43", "posts": "#5c4426", "floor": "#6f5334", "lid": "#96754b",
    "lid_rim": "#5c4426", "interior": "#2b2017"})

# ---------------------------------------------------------------- barrel
def br(z):
    return 19 + 6 * math.sin(math.pi * z / 80)


zs = [0, 8, 16, 26, 40, 54, 64, 72, 80]
body = J(cyl(br(zs[i]), zs[i + 1] - zs[i], 0, 0, zs[i], br(zs[i + 1]), 18) for i in range(len(zs) - 1))
staves = (f"difference(){{ union(){{ {body} }} "
          f"translate([0,0,78]) cylinder(h=4,r=17,$fn=18); translate([0,0,-2]) cylinder(h=4,r=17,$fn=18); "
          + J(f"rotate([0,0,{n(a)}]) translate([25.6,0,40]) cube([1.6,0.7,90],center=true);" for a in range(0, 360, 20))
          + " }")
hoops = J(cyl(br(a) + 0.7, 4, 0, 0, a, br(a + 4) + 0.7, 18) for a in (11, 65))
recipe("barrel", "Wooden Barrel", {
    "staves": staves,
    "hoops": hoops,
    "heads": [cyl(17.2, 1.5, 0, 0, 76.5, fn=18), cyl(17.2, 1.5, 0, 0, 2, fn=18)],
    "bung": [f"translate([0,-25,40]) rotate([90,0,0]) cylinder(h=1.6,r=2.2,center=true,$fn=10);"],
}, {"staves": "#7d5a34", "hoops": "#4a4a4a", "heads": "#8c6a42", "bung": "#5a3f22"})

# ---------------------------------------------------------------- boulder
def rockmod(name, lumps, sc=(1, 1, 1)):
    return (f"module {name}(){{ scale({v3(*sc)}) difference(){{ hull(){{ " + J(blob(*l[:6], l[6], l[7]) for l in lumps)
            + f" }} {CUT} }} }}")


BOULDER_SC = (1.005, 1.12, 1.02)
boulder_lumps = [
    (0, 0, 22, 46, 36, 44, (20, 30, 10), 7),
    (-24, 8, 16, 26, 30, 30, (50, 10, 70), 6),
    (26, -8, 12, 24, 28, 26, (15, 65, 30), 5),
    (8, 12, 40, 28, 24, 30, (70, 25, 45), 6),
    (-10, -18, 10, 30, 20, 22, (35, 80, 5), 5),
]


def make_boulder(sc):
    recipe("boulder", "Large Boulder", {"rock": "boulder();",
                                        "base_shadow": "translate([2,0,0]) scale([0.9,0.9,0.12]) boulder();"},
           {"rock": "#7d7d78", "base_shadow": "#5f5f5a"},
           program=rockmod("boulder", boulder_lumps, sc)
           + f" module chip(a,b,c){{ difference(){{ translate([0,0,c*0.3]) scale([a,b,c]) rotate([30,20,10]) sphere(r=1,$fn=6); {CUT} }} }}")


make_boulder(BOULDER_SC)

# ---------------------------------------------------------------- rock pile
rocks = [(-14, 10, 24, 19, 21, (20, 30, 10), 7), (18, 16, 17, 20, 15, (60, 10, 50), 6),
         (12, -18, 21, 16, 17, (15, 70, 35), 6), (-22, -22, 13, 14, 10, (40, 25, 80), 5),
         (30, -2, 9, 9, 8, (10, 50, 20), 6), (-2, -32, 8, 7, 6, (70, 15, 5), 5), (-33, -3, 6, 6, 5, (25, 35, 65), 6)]
prog = (f"module rock(a,b,c,rx,ry,rz,f){{ difference(){{ hull(){{ translate([0,0,c*0.33]) scale([a,b,c]) rotate([rx,ry,rz]) sphere(r=1,$fn=f); "
        f"translate([a*0.25,-b*0.2,c*0.2]) scale([a*0.7,b*0.75,c*0.6]) rotate([ry,rz,rx]) sphere(r=1,$fn=5); }} {CUT} }} }}")


def rk(r):
    x, y, a, b, c, rot, f = r
    return f"translate({v3(x, y, 0)}) rock({n(a)},{n(b)},{n(c)},{rot[0]},{rot[1]},{rot[2]},{f});"


recipe("rock_pile", "Scattered Rocks", {
    "rocks_large": [rk(r) for r in rocks[:1] + rocks[2:3]],
    "rocks_mid": [rk(r) for r in rocks[1:2] + rocks[3:4]],
    "rocks_small": [rk(r) for r in rocks[4:]],
}, {"rocks_large": "#6f6f6a", "rocks_mid": "#7b7b75", "rocks_small": "#62625d"}, program=prog)

# ---------------------------------------------------------------- pine tree
recipe("pine_tree", "Pine Tree", {
    "trunk": [cyl(4.5, 70, r2=2, fn=10), cyl(6.5, 6, r2=4.3, fn=10)],
    "foliage_low": [cyl(15, 40, 0, 0, 26, 3.5, 10)],
    "foliage_mid": [f"rotate([0,0,18]) {cyl(12, 36, 0, 0, 56, 2.5, 10)}"],
    "foliage_top": [f"rotate([0,0,36]) {cyl(8.5, 36, 0, 0, 84, 0.2, 10)}"],
}, {"trunk": "#5a4029", "foliage_low": "#28522d", "foliage_mid": "#2f5d33", "foliage_top": "#3a6e3d"})

# ---------------------------------------------------------------- dead tree
trunk = chain([(0, 0, 0), (1, 1, 28), (-2, 0, 52), (0, -1, 74)], [6.5, 5, 4, 3])
roots = J(limb((0, 0, 6), (11 * math.cos(math.radians(a)), 11 * math.sin(math.radians(a)), 1), 3.5, 1.8)
          for a in (20, 140, 255))
branches = J([
    chain([(1, 1, 36), (10, 3, 62), (11, 5, 86)], [3, 2, 1]),
    chain([(-2, 0, 50), (-11, -4, 74), (-9, -9, 97)], [2.8, 1.8, 0.9]),
    chain([(0, -1, 74), (4, 8, 92), (2, 11, 107)], [3, 1.8, 0.9]),
    chain([(0, -1, 74), (-4, -6, 96), (-2, -9, 108.5)], [3, 1.6, 0.8]),
    chain([(10, 3, 62), (13, -3, 74)], [1.6, 0.7]),
    chain([(-11, -4, 74), (-13.5, 2, 84)], [1.5, 0.7]),
])
recipe("dead_tree", "Dead Bare Tree", {"trunk": "difference(){ union(){ "+trunk+" } "+CUT+" }", "roots": "difference(){ union(){ "+roots+" } "+CUT+" }", "branches": branches,
                                       "knot": [f"translate([3.6,-3.2,24]) rotate([70,0,45]) cylinder(h=3,r1=2.6,r2=1.8,center=true,$fn=8);"]},
       {"trunk": "#6b5a48", "roots": "#5f4f3f", "branches": "#75644f", "knot": "#3d3228"})

# ---------------------------------------------------------------- log pile
logs = [(-30, 9.8, 39, 0.4), (-10.3, 9.6, 37, -1.2), (9.2, 9.9, 38.5, 0.6), (29.4, 9.7, 36.5, -1.5)]
top = [(-20.2, 9.2, 37.5, 1.0), (-0.6, 9.5, 38.8, -0.4), (19.3, 9.0, 36, 1.6)]
bark, ends, rings = [], [], []
for i, (x, r, L, y) in enumerate(logs + top):
    if i < 4:
        z = r
    else:
        a, b = logs[i - 4], logs[i - 3]
        z = max(a[1], b[1]) + math.sqrt((r + (a[1] + b[1]) / 2) ** 2 - ((b[0] - a[0]) / 2) ** 2) - 0.3
    rot = i * 23
    bark.append(f"translate({v3(x, y, z)}) rotate([90,{rot},0]) cylinder(h={n(L)},r={n(r)},center=true,$fn=12);")
    ends.append(f"translate({v3(x, y, z)}) rotate([90,{rot},0]) cylinder(h={n(L + 0.8)},r={n(r - 1.2)},center=true,$fn=12);")
    rings.append(f"translate({v3(x, y, z)}) rotate([90,{rot},0]) cylinder(h={n(L + 1.2)},r={n(r * 0.3)},center=true,$fn=8);")
recipe("log_pile", "Stacked Firewood Logs", {"bark": bark, "ends": ends, "heartwood": rings,
                                             "stakes": [box(3, 3, 26, sx * 38.4, sy * 12, 0) for sx in (-1, 1) for sy in (-1, 1)]},
       {"bark": "#7a5a38", "ends": "#c9a97a", "heartwood": "#a8845a", "stakes": "#5c4426"})

# ---------------------------------------------------------------- fence
recipe("fence_section", "Wooden Fence Section", {
    "posts": [box(10, 10, 55, s * 55, 0, 0) for s in (-1, 1)],
    "caps": [f"translate({v3(s * 55, 0, 55)}) rotate([0,0,45]) cylinder(h=5,r1=7.07,r2=1.5,$fn=4);" for s in (-1, 1)],
    "rails": [box(104, 3.5, 7, 0, 0, 10, (1.2, 0, 0)), box(104, 3.5, 7, 0, 0.6, 26.5, (-2, 0, 0)), box(104, 3.5, 7, 0, -0.4, 43, (1, 0, 0))],
    "pegs": [f"translate({v3(s * 55, 0, z + 3.5)}) rotate([90,0,0]) cylinder(h=10,r=1.1,center=true,$fn=8);" for s in (-1, 1) for z in (10, 26.5, 43)],
}, {"posts": "#86693f", "caps": "#74592f", "rails": "#9a7b52", "pegs": "#4f3c22"})

# ---------------------------------------------------------------- gate
slat = []
for i in range(7):
    x = -36 + i * 12
    slat.append(box(8.5, 2, 56, x, -3, 6))
    slat.append(f"translate({v3(x, -3, 62)}) rotate([90,0,0]) scale([1,1.1,1]) rotate([0,0,45]) cube([6.01,6.01,2],center=true);")
recipe("gate", "Wooden Gate", {
    "frame": [box(8, 6, 70, -46, 0, 0), box(8, 6, 66, 46, 0, 0), box(84, 4, 6, 0, 0, 9), box(84, 4, 6, 0, 0, 52)],
    "slats": slat,
    "brace": [beam((-39, 3.5, 13), (39, 3.5, 53), 5, 3)],
    "iron": [box(30, 1, 3, -35, -4.5, 10.5), box(30, 1, 3, -35, -4.5, 53.5),
             f"translate([-49,-4,12]) cylinder(h=6,r=1.3,center=true,$fn=8);", f"translate([-49,-4,55]) cylinder(h=6,r=1.3,center=true,$fn=8);",
             box(10, 1, 2.5, 43, -4.5, 36), box(2, 1.6, 5, 40, -4.3, 34.8),
             f"translate([34,-4.4,38]) rotate([90,0,0]) cylinder(h=1.2,r=3.2,center=true,$fn=12);"],
}, {"frame": "#7c5f3b", "slats": "#8f6f47", "brace": "#a17f54", "iron": "#3f3f3f"})

# ---------------------------------------------------------------- lamppost
lx = 6
recipe("lamppost", "Street Lamppost", {
    "base": [cyl(10, 4, fn=8), cyl(8, 6, 0, 0, 4, 5.5, 8), cyl(4.6, 16, 0, 0, 10, 3.2, 8), cyl(4.2, 2, 0, 0, 26, fn=12),
             cyl(3.6, 1.5, 0, 0, 60, fn=12)],
    "post": [cyl(2.6, 144, 0, 0, 28, 1.9, 10), cyl(2.8, 2, 0, 0, 166, fn=10), cyl(1.6, 8, 0, 0, 172, 0.3, 8),
             f"translate([0,0,171.5]) sphere(r=2,$fn=10);"],
    "arm": [box(9.5, 1.6, 1.6, 4, 0, 168.2), beam((1.5, 0, 158), (7.5, 0, 167.5), 1.2, 1.2),
            cyl(0.5, 3.4, lx, 0, 165, fn=6), f"translate([9,0,169]) sphere(r=1.2,$fn=8);"],
    "lantern_frame": [f"translate({v3(lx, 0, 160)}) rotate([0,0,45]) cylinder(h=5,r1=5.6,r2=1.2,$fn=4);",
                      box(7.4, 7.4, 1, lx, 0, 159), box(6.4, 6.4, 1, lx, 0, 146.5),
                      f"translate({v3(lx, 0, 143.5)}) rotate([0,0,45]) cylinder(h=3,r1=1,r2=4,$fn=4);"]
                     + [box(0.8, 0.8, 12, lx + sx * 3.1, sy * 3.1, 147.3) for sx in (-1, 1) for sy in (-1, 1)],
    "glass": [box(5.8, 5.8, 11.6, lx, 0, 147.4)],
}, {"base": "#2b2e32", "post": "#33363b", "arm": "#33363b", "lantern_frame": "#24262a", "glass": "#ffdf9e"})

# ---------------------------------------------------------------- hanging lantern
hook = chain([(0, 0, 35.2), (0, 0, 37.6), (1.6, 0, 39), (3.4, 0, 38.4), (3.8, 0, 36.8)], [0.75] * 5, 6)
recipe("hanging_lantern", "Hanging Lantern", {
    "frame": [box(24, 24, 2), box(24, 24, 1.6, 0, 0, 20.4)]
             + [box(2, 2, 18.6, sx * 10.5, sy * 10.5, 1.9) for sx in (-1, 1) for sy in (-1, 1)]
             + [box(19, 0.8, 0.8, 0, s * 10.6, 11) for s in (-1, 1)] + [box(0.8, 19, 0.8, s * 10.6, 0, 11) for s in (-1, 1)]
             + [cyl(1.6, 1.2, sx * 9.5, sy * 9.5, -0.001 + 0, fn=8) for sx in (-1, 1) for sy in (-1, 1)],
    "roof": [f"translate([0,0,22]) rotate([0,0,45]) cylinder(h=7.5,r1=21.2,r2=4,$fn=4);", cyl(3.2, 1.6, 0, 0, 29.4, 2.4, 8)],
    "ring": [f"translate([0,0,33.2]) rotate([90,0,0]) difference(){{ cylinder(h=1.4,r=3.3,center=true,$fn=14); cylinder(h=3,r=2,center=true,$fn=14); }}"],
    "hook": hook,
    "glass": [box(19.6, 19.6, 18.4, 0, 0, 2)],
    "candle": [cyl(2, 0.5, 0, 0, 2, fn=8)],
}, {"frame": "#3a3d42", "roof": "#2e3135", "ring": "#3a3d42", "hook": "#4a4d52", "glass": "#ffd98a", "candle": "#f3ead2"})

# ---------------------------------------------------------------- signpost
def arrow(z, d, y, tilt):
    s = d
    return (f"translate({v3(0, y, z)}) rotate([0,{tilt},0]) hull(){{ translate({v3(-s * 1.5, 0, 0)}) cube([21,2,11],center=true); "
            f"translate({v3(s * 13.6, 0, 0)}) cube([0.6,2,0.6],center=true); }}")


recipe("signpost", "Wooden Signpost", {
    "post": [box(6, 6, 95), f"translate([0,0,95]) rotate([0,0,45]) cylinder(h=5,r1=4.24,r2=0.8,$fn=4);"],
    "footing": [cyl(6.5, 3, r2=4.6, fn=8)],
    "board_upper": [arrow(82, 1, -4, -3)],
    "board_lower": [arrow(64, -1, -4, -4)],
    "nails": [f"translate({v3(x, -5, z)}) rotate([90,0,0]) cylinder(h=0.8,r=0.7,center=true,$fn=6);"
              for z in (82, 64) for x in (-1.6, 1.6)],
}, {"post": "#8b6b43", "footing": "#6f6f6a", "board_upper": "#a8865a", "board_lower": "#9c7a50", "nails": "#3a3a3a"})

# ---------------------------------------------------------------- bench
fr = []
for s in (-1, 1):
    x = s * 46
    fr += [box(4, 4, 36, x, -16, 0), box(4, 4, 50, x, 17, 0), box(4, 34, 3, x, 0.5, 20), box(4, 37, 3, x, -0.5, 36),
           box(4, 30, 2.5, x, 0.5, 6)]
recipe("bench", "Park Bench", {
    "frame": fr,
    "seat": [box(96, 6.6, 2.5, 0, y, 23) for y in (-13.8, -6.3, 1.2, 8.7)] + [box(88, 3, 3, 0, y, 20) for y in (-13, 9)],
    "backrest": [box(96, 2.5, 6.4, 0, 14.2, z, (-6, 0, 0)) for z in (28.5, 36.2, 43.4)],
    "bolts": [f"translate({v3(s * 46, 12.7, z + 3.2)}) rotate([90,0,0]) cylinder(h=1,r=0.9,center=true,$fn=6);"
              for s in (-1, 1) for z in (28.5, 36.2, 43.4)],
}, {"frame": "#3f3f3f", "seat": "#8a6a43", "backrest": "#93714a", "bolts": "#1f1f1f"})

# ---------------------------------------------------------------- table
recipe("table", "Wooden Table", {
    "top": [box(120, 13.7, 6, 0, -28.15 + i * 14.075, 64) for i in range(5)],
    "legs": [box(8, 8, 64, sx * 54, sy * 29, 0) for sx in (-1, 1) for sy in (-1, 1)],
    "apron": [box(100, 3, 10, 0, s * 29, 54) for s in (-1, 1)] + [box(3, 50, 10, s * 54, 0, 54) for s in (-1, 1)],
    "stretcher": [box(3, 50, 4, s * 54, 0, 14) for s in (-1, 1)] + [box(105, 3, 4, 0, 0, 14)],
}, {"top": "#7f5f3a", "legs": "#6c5030", "apron": "#75573a", "stretcher": "#6c5030"})

# ---------------------------------------------------------------- stool
legs, st = [], []
for a in (45, 135, 225, 315):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    legs.append(f"hull(){{ translate({v3(9 * c, 9 * s, 45.5)}) cylinder(h=1,r=2.2,center=true,$fn=8); "
                f"translate({v3(13.2 * c, 13.2 * s, 0.5)}) cylinder(h=1,r=1.7,center=true,$fn=8); }}")
rr = 13.2 - 4.2 * (16 / 45)
for i, a in enumerate((45, 135, 225, 315)):
    b = a + 90
    z = 16 if i % 2 == 0 else 20
    st.append(limb((rr * math.cos(math.radians(a)), rr * math.sin(math.radians(a)), z),
                   (rr * math.cos(math.radians(b)), rr * math.sin(math.radians(b)), z), 1, 1, 6))
recipe("stool", "Wooden Stool", {
    "seat": [cyl(14, 1.2, 0, 0, 46, 15, 16), cyl(15, 2, 0, 0, 47.2, fn=16), cyl(15, 0.8, 0, 0, 49.2, 14, 16)],
    "legs": legs, "stretchers": st,
}, {"seat": "#8a6a43", "legs": "#75583a", "stretchers": "#6a4f33"})

# ---------------------------------------------------------------- bookshelf
rnd = random.Random(7)
bk = {"books": [], "books_blue": [], "books_green": [], "books_tan": []}
keys = list(bk)
x = -36.5
i = 0
while True:
    w = rnd.choice([2.5, 3, 3.5, 4, 4.5, 5, 6])
    if x + w > 30:
        break
    h = rnd.choice([21, 23, 24, 26, 27, 29])
    d = rnd.choice([17, 19, 20, 22])
    k = keys[0] if i % 3 == 0 else rnd.choice(keys)
    bk[k].append(box(w - 0.3, d, h, x + w / 2, -13 + d / 2 + 1.5, 46))
    x += w
    i += 1
bk["books"].append(box(3.4, 20, 26, 33.2, -2, 45.6, (0, -14, 0)))
bk["books_blue"].append(box(24, 18, 3.5, -22, -2, 83))
bk["books_tan"].append(box(21, 17, 3, -22.5, -2, 86.5, (0, 0, 6)))
bk["books_green"].append(box(19, 15, 4, -22, -2, 89.5, (0, 0, -5)))
bk["books_green"] += [box(4, 19, 25, 24, -3, 9), box(3, 21, 28, 27.6, -2, 9)]
bk["books"].append(box(5, 20, 23, 31.8, -2.5, 9))
recipe("bookshelf", "Bookshelf", {
    "sides": [box(3, 30, 120, s * 38.5, 0, 0) for s in (-1, 1)],
    "shelves": [box(74, 28, 3, 0, -0.5, z) for z in (6, 43, 80)],
    "top": [box(74, 30, 3, 0, 0, 117), box(74, 2, 6, 0, -13, 0)],
    "back": [box(74, 1.5, 114, 0, 14.25, 3)],
    **bk,
}, {"sides": "#6f4f2f", "shelves": "#7b5936", "top": "#6f4f2f", "back": "#553b22",
    "books": "#9c3b3b", "books_blue": "#34567f", "books_green": "#4c6b3c", "books_tan": "#c2a063"})

# ---------------------------------------------------------------- chest
def dome(L, r, sz, x=0):
    return (f"difference(){{ translate({v3(x, 0, 28)}) scale([1,1,{n(sz)}]) rotate([0,90,0]) cylinder(h={n(L)},r={n(r)},center=true,$fn=24); "
            f"translate([0,0,-72]) cube([300,300,200],center=true); }}")


recipe("chest", "Treasure Chest", {
    "body": [box(78, 48, 26, 0, 0, 2)] + [box(78.6, 48.6, 0.6, 0, 0, z) for z in (10.5, 19)],
    "base": [box(80, 50, 2)],
    "lid": [dome(78, 24, 21 / 24)],
    "bands": [box(5, 50, 28, s * 27, 0, 0) for s in (-1, 1)] + [dome(5, 25, 22 / 25, s * 27) for s in (-1, 1)]
             + [box(3, 3, 28, sx * 38.5, sy * 23.5, 0) for sx in (-1, 1) for sy in (-1, 1)]
             + [dome(2, 25, 22 / 25, s * 39) for s in (-1, 1)] + [box(80, 50, 1.4, 0, 0, 27.3)],
    "latch": [box(7, 1.2, 9, 0, -24.4, 21), box(4, 1.6, 4, 0, -24.2, 18.5),
              f"translate([0,-25,20.5]) rotate([90,0,0]) cylinder(h=0.8,r=1,center=true,$fn=8);"],
    "studs": [f"translate({v3(s * 27, y, z)}) rotate([90,0,0]) cylinder(h=1.2,r=1.1,center=true,$fn=6);"
              for s in (-1, 1) for y in (-25, 25) for z in (6, 14, 22)],
}, {"body": "#6b4a2a", "base": "#4f361e", "lid": "#74512f", "bands": "#b08d3f", "latch": "#c9a54e", "studs": "#8a6c2c"})

# ---------------------------------------------------------------- cauldron
tilt = math.radians(74)
bail_pts = [(21.5 * math.cos(math.radians(t)), 21.5 * math.sin(math.radians(t)) * math.sin(tilt),
             41.5 + 21.5 * math.sin(math.radians(t)) * math.cos(tilt)) for t in range(0, 181, 15)]
legs = []
for a in (90, 210, 330):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    legs.append(f"hull(){{ translate({v3(13 * c, 13 * s, 12)}) sphere(r=3.2,$fn=8); translate({v3(17 * c, 17 * s, 1)}) cylinder(h=2,r=2,center=true,$fn=8); }}")
recipe("cauldron", "Iron Cauldron", {
    "pot": ["difference(){ translate([0,0,27]) sphere(r=22,$fn=20); translate([0,0,27]) sphere(r=20,$fn=20); "
            "translate([0,0,91]) cube([100,100,100],center=true); }"],
    "rim": ["translate([0,0,39.5]) difference(){ cylinder(h=3.5,r=20.5,$fn=20); translate([0,0,-1]) cylinder(h=6,r=16.5,$fn=20); }"],
    "legs": legs,
    "lugs": [f"translate({v3(s * 21.5, 0, 41.5)}) rotate([90,0,0]) cylinder(h=3,r=2.2,center=true,$fn=8);" for s in (-1, 1)],
    "handle": chain(bail_pts, [1.1] * len(bail_pts), 6),
    "brew": [cyl(18.6, 1, 0, 0, 34.5, fn=20)] + [f"translate({v3(x, y, 35.4)}) scale([1,1,0.5]) sphere(r={r},$fn=8);"
                                                for x, y, r in ((5, 3, 2.2), (-7, -4, 1.6), (-2, 8, 1.2), (8, -8, 1.4))],
}, {"pot": "#3a3a3a", "rim": "#2c2c2c", "legs": "#2c2c2c", "lugs": "#2c2c2c", "handle": "#4a4a4a", "brew": "#5d9a3c"})

# ---------------------------------------------------------------- water trough
sides = []
for s in (-1, 1):
    sides += [box(100, 3, 11.3, 0, s * 17.5, 6.5), box(100, 3, 11.8, 0, s * 17.5, 18.2)]
recipe("water_trough", "Water Trough", {
    "sides": sides,
    "ends": [box(3, 32, 23.5, s * 48.5, 0, 6.5) for s in (-1, 1)],
    "bottom": [box(94, 32, 2.5, 0, 0, 6)],
    "liner": [box(94.4, 0.6, 21, 0, s * 15.8, 8.5) for s in (-1, 1)],
    "cleats": [box(4.5, 1, 22, x, s * 19.5, 7.2) for x in (-32, 0, 32) for s in (-1, 1)],
    "feet": [box(7, 40, 6.5, x, 0, 0) for x in (-36, 36)],
    "water": [box(94, 32, 1.2, 0, 0, 24.5)],
}, {"sides": "#7a5a38", "ends": "#86643f", "bottom": "#5f4529", "liner": "#3f2e1c", "cleats": "#5a4026",
    "feet": "#5a4026", "water": "#3f7fa0"})

# ---------------------------------------------------------------- well
blocks_a, blocks_b = [], []
rnd = random.Random(3)
for c in range(4):
    for k in range(12):
        a = k * 30 + (15 if c % 2 else 0)
        rad = 33 + rnd.choice([-0.5, 0, 0.6])
        b = (f"rotate([0,0,{a}]) translate({v3(rad, 0, c * 10 + 4.8)}) cube([10,16.4,9.2],center=true);")
        (blocks_a if rnd.random() < 0.6 else blocks_b).append(b)
cap = [f"rotate([0,0,{k * 30 + 15}]) translate([32.5,0,41.5]) cube([13,17.2,3],center=true);" for k in range(12)]
recipe("well", "Stone Well", {
    "stones": blocks_a, "stones_dark": blocks_b,
    "mortar": ["difference(){ cylinder(h=39.5,r=36,$fn=24); translate([0,0,-1]) cylinder(h=50,r=27.5,$fn=24); }"],
    "cap": cap,
    "opening": [cyl(27.6, 1, 0, 0, 30, fn=24)],
    "posts": [box(6, 6, 84, s * 42, 0, 0) for s in (-1, 1)] + [beam((s * 40, 0, 70), (s * 28, 0, 82), 3, 4) for s in (-1, 1)],
    "crossbeam": [box(90, 7, 6, 0, 0, 84), "translate([0,0,66]) rotate([0,90,0]) cylinder(h=78,r=2.6,center=true,$fn=10);"],
    "rope": ["translate([0,0,66]) rotate([0,90,0]) cylinder(h=14,r=3.4,center=true,$fn=10);", cyl(0.6, 14, 0, 3, 52, fn=6),
             chain([(-4, 3, 50), (0, 3, 54), (4, 3, 50)], [0.5] * 3, 6)],
    "bucket": [cyl(4, 8, 0, 3, 43, 5, 10)],
}, {"stones": "#8a8a84", "stones_dark": "#77776f", "mortar": "#5e5e58", "cap": "#9a9a93", "opening": "#0e1418",
    "posts": "#6b4a2a", "crossbeam": "#5c3f23", "rope": "#b59b6a", "bucket": "#7a5a38"})

# ---------------------------------------------------------------- bridge
def bz(x):
    return 6 + 11 * math.cos(math.radians(x * 90 / 80))


def bang(x):
    return math.degrees(math.atan(11 * (math.pi / 160) * math.sin(math.radians(x * 90 / 80))))


deck = []
for i in range(16):
    x = -75 + i * 10
    deck.append(f"translate({v3(x, 0, bz(x) + 1.25)}) rotate([0,{n(bang(x))},0]) cube([9.6,{n(52 if i % 2 else 53)},2.5],center=true);")
xs = [-78, -60, -40, -20, 0, 20, 40, 60, 78]
beams = J(J(beam((xs[i], y, bz(xs[i]) - 3), (xs[i + 1], y, bz(xs[i + 1]) - 3), 5, 4) for i in range(len(xs) - 1)) for y in (-21, 21))
px = [-76, -38, 0, 38, 76]
posts = [box(4, 4, 22 + 4, x, s * 28, bz(x) - 4) for x in px for s in (-1, 1)]
rails = J(J(beam((px[i], s * 28, bz(px[i]) + h), (px[i + 1], s * 28, bz(px[i + 1]) + h), t, 3)
            for i in range(len(px) - 1)) for s in (-1, 1) for h, t in ((20.3, 3.4), (11, 2.4)))
recipe("bridge_segment", "Wooden Bridge Segment", {
    "deck": deck, "beams": beams, "rail_posts": posts, "rails": rails,
    "footings": [box(8, 60, 5, s * 76, 0, 0) for s in (-1, 1)],
    "cross_ties": [box(4, 46, 4, x, 0, bz(x) - 5.5) for x in (-40, 0, 40)],
}, {"deck": "#8a6a43", "beams": "#6b5030", "rail_posts": "#5c4426", "rails": "#5c4426", "footings": "#4d3a22", "cross_ties": "#6b5030"})

# ---------------------------------------------------------------- planter
fl = [(-30, 3, 13, 0), (-15, -4, 16, 40), (0, 2, 12, 80), (15, -3, 15.5, 20), (30, 4, 13.5, 60)]
stems, heads, centers, leaves = [], [], [], []
for x, y, h, a in fl:
    lean = (math.cos(math.radians(a * 4)) * 1.5, math.sin(math.radians(a * 4)) * 1.5)
    topp = (x + lean[0], y + lean[1], 21 + h)
    stems.append(limb((x, y, 20.5), topp, 0.6, 0.5, 6))
    heads.append(f"translate({v3(*topp)}) rotate([{n(lean[1] * 8)},{n(-lean[0] * 8)},{a}]) flower();")
    centers.append(f"translate({v3(topp[0], topp[1], topp[2] + 0.6)}) scale([1,1,0.7]) sphere(r=1.5,$fn=8);")
    leaves.append(f"translate({v3(x + 1.6, y, 21 + h * 0.4)}) rotate([0,-35,{a * 3}]) scale([2.6,1.1,0.4]) sphere(r=1,$fn=8);")
    leaves.append(f"translate({v3(x - 1.4, y + 0.5, 21 + h * 0.6)}) rotate([0,35,{a * 3 + 20}]) scale([2.2,1,0.4]) sphere(r=1,$fn=8);")
recipe("planter_box", "Flower Planter Box", {
    "planks": [box(76, 2, 9.6, 0, s * 13.5, z) for s in (-1, 1) for z in (3, 13)] + [box(2, 25, 19.6, s * 38, 0, 3) for s in (-1, 1)],
    "trim": [box(3, 3, 22, sx * 38.5, sy * 13.5, 1.5) for sx in (-1, 1) for sy in (-1, 1)]
            + [box(80, 3.5, 1.5, 0, s * 13.25, 23) for s in (-1, 1)] + [box(3.5, 23, 1.5, s * 38.25, 0, 23) for s in (-1, 1)]
            + [box(5, 28, 3, x, 0, 0) for x in (-30, 30)],
    "bottom": [box(76, 26, 2, 0, 0, 2.5)],
    "soil": [box(74.5, 25.5, 16, 0, 0, 4.5)] + [blob(x, y, 20.3, 5, 4, 1.2, (0, 0, x), 7) for x, y in ((-22, -5), (8, 6), (24, -6), (-8, 7))],
    "stems": stems, "leaves": leaves, "flowers": heads, "flower_centers": centers,
}, {"planks": "#7a5a38", "trim": "#5c4426", "bottom": "#5c4426", "soil": "#4a3a2a", "stems": "#4f7f3a", "leaves": "#5d9444",
    "flowers": "#c94f7c", "flower_centers": "#f0c648"},
    program="module flower(){ for(a=[0:72:359]) rotate([0,0,a]) translate([2.3,0,0]) scale([1.5,1.05,0.45]) sphere(r=1.3,$fn=8); }")

# ---------------------------------------------------------------- market stall
slope = math.degrees(math.atan2(16, 70))
red, white = [], []
for i in range(14):
    x = -65 + i * 10
    s = f"translate({v3(x, 0, 110.5)}) rotate([{n(slope)},0,0]) cube([10,{n(71.6)},1.6],center=true);"
    v = f"translate({v3(x, -34.6, 98.4)}) hull(){{ cube([10,0.8,6],center=true); translate([0,0,-4.5]) cube([5,0.8,1],center=true); }}"
    (red if i % 2 == 0 else white).extend([s, v])
recipe("market_stall", "Market Stall", {
    "posts": [box(5, 5, 101, sx * 64, -29, 0) for sx in (-1, 1)] + [box(5, 5, 116, sx * 64, 29, 0) for sx in (-1, 1)]
             + [beam((sx * 64, -30, 101.2), (sx * 64, 30, 115.2), 3.4, 3.4) for sx in (-1, 1)]
             + [box(126, 3, 3.4, 0, -29, 97.5), box(126, 3, 3.4, 0, 29, 112)],
    "counter": [box(134, 13.3, 4, 0, -24 + j * 13.7, 50) for j in range(4)],
    "panels": [box(13.4, 2, 40, -54 + i * 13.5, -27, 9) for i in range(9)] + [box(2, 46, 40, s * 63, -2, 9) for s in (-1, 1)],
    "frame": [box(124, 3, 4, 0, -27.5, 5), box(124, 3, 4, 0, -27.5, 46), box(124, 3, 4, 0, 26, 46), box(124, 40, 2, 0, -4, 22)],
    "awning_red": red, "awning_white": white,
    "goods": [box(22, 16, 9, -40, -4, 54), box(20, 15, 8, 38, 2, 54, (0, 0, 8))]
             + [f"translate({v3(-40 + dx, -4 + dy, 64)}) sphere(r=3.6,$fn=8);" for dx in (-6, 0, 6) for dy in (-4, 4)],
    "produce": [f"translate({v3(38 + dx, 2 + dy, 63)}) sphere(r=3.3,$fn=8);" for dx in (-5.5, 0, 5.5) for dy in (-3.6, 3.6)]
               + [cyl(6, 9, 2, 0, 54, 7.5, 10)],
}, {"posts": "#5c4426", "counter": "#8f6f47", "panels": "#84653f", "frame": "#5c4426", "awning_red": "#c34f4f",
    "awning_white": "#efe6d2", "goods": "#a8865a", "produce": "#d98a2b"})
R["market_stall"]["tints"]["goods"] = "#9a7b52"

# ---------------------------------------------------------------- campfire
rnd = random.Random(5)
st_a, st_b = [], []
for k in range(10):
    a = math.radians(k * 36 + rnd.uniform(-5, 5))
    rr_ = 27.5 + rnd.uniform(-1, 1)
    sx, sy, sz = rnd.uniform(5.5, 7), rnd.uniform(5, 6.5), rnd.uniform(4.5, 7)
    s = (f"translate({v3(rr_ * math.cos(a), rr_ * math.sin(a), 0)}) rotate([0,0,{n(math.degrees(a) + 90)}]) "
         f"rock({n(sx + 1.2)},{n(sy)},{n(sz)},{rnd.randint(0, 80)},{rnd.randint(0, 80)},{rnd.randint(0, 80)},{rnd.choice([5, 6, 7])});")
    (st_a if k % 3 else st_b).append(s)
logs, ends = [], []
for k, a in enumerate((10, 82, 154, 226, 298)):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    p1, p2 = (19 * c, 19 * s, 3.2), (-3.5 * c + 2 * s, -3.5 * s - 2 * c, 17)
    logs.append(f"hull(){{ translate({v3(*p1)}) sphere(r=3,$fn=8); translate({v3(*p2)}) sphere(r=2.6,$fn=8); }}")
embers = [blob(x, y, 1.6, 2.4, 2, 1.4, (x * 9, y * 7, 0), 6) for x, y in ((6, 2), (-5, 6), (-3, -7), (8, -6), (0, 10), (-10, -1))]
recipe("campfire", "Campfire Ring", {
    "stones": st_a, "stones_dark": st_b,
    "ash": [cyl(22, 1.2, fn=14)],
    "logs": logs,
    "embers": embers,
    "flame": [cyl(7.5, 6, 0, 0, 8, 6.5, 8), cyl(6.5, 15.5, 0, 0, 14, 0.3, 8),
              f"translate([5,3,7]) rotate([0,14,0]) cylinder(h=13,r1=3.4,r2=0.2,$fn=6);",
              f"translate([-5,-3,7]) rotate([8,-14,0]) cylinder(h=11,r1=3,r2=0.2,$fn=6);",
              f"translate([-2,6,7]) rotate([-14,0,0]) cylinder(h=10,r1=2.6,r2=0.2,$fn=6);"],
    "flame_core": [cyl(4.6, 5, 1.5, -5.2, 7, 4.2, 6), f"translate([1.5,-5.2,12]) cylinder(h=9,r1=4.2,r2=0.2,$fn=6);"],
}, {"stones": "#6f6f6a", "stones_dark": "#5c5c57", "ash": "#2a2623", "logs": "#5a4029", "embers": "#b8401c",
    "flame": "#e07030", "flame_core": "#f6c545"}, program=prog)

# ---------------------------------------------------------------- ruin arch
rnd = random.Random(9)
pl = []
for c in range(5):
    pl.append(box(14 - rnd.choice([0, 0.6, 1]), 28 + rnd.choice([0, 1, 2]), 9.4, -23 + rnd.choice([0, 0.4]), 0, 3 + c * 9.4,
                  (0, 0, rnd.choice([-2, 0, 2]))))
pr = [box(13.4, 28, 9.4, 23, 0, 3), box(14, 29.5, 9.4, 22.8, 0, 12.4, (0, 0, 2)), box(13, 27, 9.4, 23.2, 0, 21.8, (0, 0, -3)),
      box(11, 22, 8, 24, 2, 30.6, (5, 9, 12))]
arch, key = [], []
for a in (165, 141, 117, 90, 63, 41):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    if a == 90:
        key.append(f"translate({v3(0, 0, 49.5 + 21.5)}) rotate([0,-90,0]) cube([13,29,9.6],center=true);")
    elif a == 41:
        arch.append(f"translate({v3(21.5 * c, 1, 49.5 + 21.5 * s)}) rotate([4,{-a - 6},5]) cube([10,22,7],center=true);")
    else:
        arch.append(f"translate({v3(21.5 * c, 0, 49.5 + 21.5 * s)}) rotate([0,{-a},0]) cube([11.6,{n(26 + rnd.choice([0, 1, 2]))},9.4],center=true);")
recipe("ruin_arch", "Stone Ruin Arch", {
    "pillar_left": pl, "pillar_right": pr,
    "plinths": [box(16, 30, 3, -22, 0, 0), box(16, 30, 3, 22, 0, 0), box(16, 30, 2.6, -22, 0, 47.4)],
    "arch": arch, "keystone": key,
    "rubble": [box(10, 8, 6, 9, -9, 1.6, (12, 8, 30)), box(7, 9, 5, 12, 8, 1.2, (-10, 6, 65)), box(5, 5, 4, 2, -4, 1.3, (20, 15, 10)),
               box(6, 5, 4, -10, 10, 1, (5, -12, 40))],
    "moss": [blob(-23, -6, 52.6, 5, 4, 0.9, (0, 0, 20), 7), blob(24, 3, 34.6, 3.5, 5, 1.2, (0, 0, 0), 6), blob(-27, 11, 3, 3, 3, 1, (0, 0, 0), 6)],
}, {"pillar_left": "#8d8a80", "pillar_right": "#85827a", "plinths": "#79766d", "arch": "#96938a", "keystone": "#a19e94",
    "rubble": "#7d7a71", "moss": "#5f7a45"})

# ---------------------------------------------------------------- stairs
D = 80 / 3
blk, tr, ch = [], [], []
for i in range(3):
    depth = 80 - i * D
    y0 = -40 + i * D
    blk.append(box(116, depth - 1, 17, 0, y0 + 1 + (depth - 1) / 2 - 0.0, i * 20))
    for k in range(3):
        w = 39.6
        xo = (k - 1) * 40.2 + (6 if i == 1 else 0) * 0
        tr.append(box(w, D if i < 2 else D, 3, xo, y0 + D / 2, i * 20 + 17))
    ch.append(box(2, depth, 20, -59, y0 + depth / 2, i * 20))
    ch.append(box(2, depth, 20, 59, y0 + depth / 2, i * 20))
recipe("stairs", "Wide Stone Steps", {
    "steps": blk, "treads": tr, "cheeks": ch,
    "joints": [box(118, 0.6, 17, 0, -40 + i * D + 1.2, i * 20) for i in range(3)]
              + [box(0.8, D - 1, 2.6, s * 20.1, -40 + i * D + D / 2, i * 20 + 17) for i in range(3) for s in (-1, 1)],
}, {"steps": "#787670", "treads": "#87857d", "cheeks": "#6e6c66", "joints": "#55534e"})

# ----------------------------------------------------------------
if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(here, "recipes"), exist_ok=True)
    for pid in (sys.argv[1:] or R):
        with open(os.path.join(here, "recipes", pid + ".json"), "w") as f:
            json.dump(R[pid], f, indent=1)
        print("wrote", pid)
