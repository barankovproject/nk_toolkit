"""Offline check of ditch_09_draw_cross_trench/trench_math.py. Log: logs/check_trench_math.log"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "..", "ditch"))
sys.path.insert(
    0, os.path.join(_HERE, "..", "..", "ditch", "ditch_09_draw_cross_trench")
)

import math  # noqa: E402

from trench_math import (  # noqa: E402
    AxisPath,
    apron_planes,
    apron_section,
    bottom_start,
    connector_half_bottom,
    daylight_offset,
    fit_cut_slope,
    hachures,
    lining_outline,
    lining_type,
    sample_params,
)

lines: list[str] = []
fails = 0


def check(name: str, got: float, want: float, tol: float = 0.005) -> None:
    global fails
    ok = abs(got - want) <= tol
    fails += 0 if ok else 1
    lines.append(f"{'OK  ' if ok else 'FAIL'} {name}: got {got:.4f} want {want:.4f}")


# flat ground at 100, bottom 0.4 deep, b 0.4, m 1 -> half top width 0.2 + 0.4 = 0.6
w, st = daylight_offset(99.6, 0.2, 1.0, lambda w: 100.0, 5.0)
check(f"flat depth 0.4 ({st})", w, 0.6)
# depth 0.55 -> 0.75
w, st = daylight_offset(99.45, 0.2, 1.0, lambda w: 100.0, 5.0)
check(f"flat depth 0.55 ({st})", w, 0.75)
# ground rising outward 1:4 from 100 at w=0: z = 100 + w/4; gap 0 at 99.6 + (w-0.2) = 100 + w/4 -> w = 0.6/0.75
w, st = daylight_offset(99.6, 0.2, 1.0, lambda w: 100.0 + w / 4.0, 5.0)
check(f"rising 1:4 ({st})", w, 0.6 / 0.75)
# ground falling outward 1:4: 99.6 + w - 0.2 = 100 - w/4 -> w = 0.6/1.25
w, st = daylight_offset(99.6, 0.2, 1.0, lambda w: 100.0 - w / 4.0, 5.0)
check(f"falling 1:4 ({st})", w, 0.6 / 1.25)
# bottom above ground -> shallow
w, st = daylight_offset(100.1, 0.2, 1.0, lambda w: 100.0, 5.0)
check(f"shallow ({st})", w, 0.2)
# surface lost at w > 0.4
w, st = daylight_offset(99.6, 0.2, 1.0, lambda w: 100.0 if w <= 0.4 else None, 5.0)
lines.append(f"off-surface status: {st} w={w:.3f}")
fails += 0 if st == "off_surface" else 1


# cut slope 1:1.5 starting 0.5 m behind the start, flat trasse at 100.4 (start bottom 100.0, depth 0.4)
def ground(d: float) -> float:
    return 100.4 + max(0.0, d - 0.5) / 1.5


prof = [(d, ground(d)) for d in sample_params(6.0, 0.25)]
cut = fit_cut_slope(prof, 0.3, 2.0)
lines.append(f"cut fit: {cut}")
assert cut is not None
d_toe, zp0, k = cut
check("toe distance", d_toe, 0.5)
check("cut k", k, 1 / 1.5)
check("plane height at start", zp0, 100.4 - 0.5 / 1.5)
# bottom 100.0 at t=0 falling 0.02/m: the extended slope meets it at (zp0 - 100) / (k - 0.02)
t0 = bottom_start(zp0, k, 100.0, 0.02)
check("bottom start t0", t0, (100.4 - 0.5 / 1.5 - 100.0) / (1 / 1.5 - 0.02))
lines.append(
    f"  -> bottom starts {t0:.3f} m into the trasse, toe {d_toe:.2f} m behind the start"
)
# no cut slope
check(
    "no cut -> None",
    0.0 if fit_cut_slope([(d, 100.0) for d in (0, 1, 2)], 0.3, 2.0) is None else 1.0,
    0.0,
)
# hachures: straight 2 m side, slope 0.4 wide, every 0.5 -> 5 ticks, long/short alternating
pairs = [((0.0, 0.6, 1.0), (0.0, 0.2, 0.6)), ((2.0, 0.6, 1.0), (2.0, 0.2, 0.6))]
ticks = hachures(pairs, 0.5, 0.5)
check("hachures count", len(ticks), 5, 0)
check("tick 0 full end y", ticks[0][1][1], 0.2)
check("tick 1 short end y", ticks[1][1][1], 0.4)
check("tick 1 x", ticks[1][0][0], 0.5)

# connector 5 m: bottom 0.4 -> 0.6 over 0..4 m, last 1 m -> 1.2 (apron near width)
check("conn at 0 half bottom", connector_half_bottom(0.0, 5.0, 0.4, 0.6, 1.2, 1.0), 0.2)
check(
    "conn at 2 half bottom", connector_half_bottom(2.0, 5.0, 0.4, 0.6, 1.2, 1.0), 0.25
)
check("conn at 4 half bottom", connector_half_bottom(4.0, 5.0, 0.4, 0.6, 1.2, 1.0), 0.3)
check("conn end half bottom", connector_half_bottom(5.0, 5.0, 0.4, 0.6, 1.2, 1.0), 0.6)
check(
    "short conn mid half bottom",
    connector_half_bottom(0.4, 0.8, 0.4, 0.6, 1.2, 1.0),
    0.4,
)

# apron scheme 2026-11-16: fill 1:1.7, ground falling 1:6 past the подошва, depth 0.41, bottom 0.385,
# back face 1:0.5 -> s_q from -0.41 + 2(s - s_br) = -s/6, length ~1.19, far depth ~0.21 (drawing: 1190 / 220)
s_bl, s_br, s_q, z_q = apron_section(1.7, 0.41, 0.385, 0.5, lambda s: -s / 6.0)
check("apron bottom start", s_bl, 0.41 * 1.7)
check("apron bottom end", s_br, 0.41 * 1.7 + 0.385)
check("apron length", s_q, (0.41 + 2 * (0.41 * 1.7 + 0.385)) / (2 + 1 / 6.0), 0.002)
check("apron far depth", z_q + 0.41, 0.41 - s_q / 6.0, 0.002)
lines.append(f"  apron L={s_q:.3f} far depth={z_q + 0.41:.3f}")
planes, corners = apron_planes(
    (10.0, 20.0, 100.0), (0.6, 0.8), 1.7, 0.41, s_br, 0.5, s_q, z_q, 1.2, 2.07, 0.5
)


def worst(p: tuple[float, float, float]) -> float:
    return min(sum((p[i] - q[i]) * n[i] for i in range(3)) for q, n in planes)


check("apron planes count", len(planes), 6, 0)
check("top corners inside", min(worst(c) for c in corners), 0.0, 1e-6)
check("near width", math.dist(corners[0], corners[1]), 1.2)
# a point just in front of the подошва under the ground is outside (front face)
check(
    "front point outside",
    1.0 if worst((10.0 - 0.06, 20.0 - 0.08, 99.95)) < 0 else 0.0,
    1.0,
    0,
)
# bottom corner under the near-left top corner at depth 0.41: s = 0.697, inset 0.5 * depth along the side
ux, uy, nx, ny = 0.6, 0.8, -0.8, 0.6
pb = (10.0 + ux * s_bl + nx * 0.4, 20.0 + uy * s_bl + ny * 0.4, 100.0 - 0.41)
check("bottom-left corner inside", 1.0 if worst(pb) >= -1e-6 else 0.0, 1.0, 0)

# lining type by the connector length along the slope, split 11 m
check("type none", lining_type(None, 11.0), 0, 0)
check("type 2 Enkamat (< 11)", lining_type(10.99, 11.0), 2, 0)
check("type 1 GSI (>= 11)", lining_type(11.0, 11.0), 1, 0)
# lining outline: 4 sections along +x (left normal +y), бровки at y = +-0.6, from section 1, 0.25 out
lft = [(float(k), 0.6, 0.0) for k in range(4)]
rgt = [(float(k), -0.6, 0.0) for k in range(4)]
nrm = [(0.0, 1.0)] * 4
out = lining_outline(lft, rgt, nrm, 1, 0.25)
check("outline points", len(out), 6, 0)
check("outline first left y", out[0][1], 0.85)
check("outline first x (from section 1)", out[0][0], 1.0)
check("outline last right y", out[-1][1], -0.85)
check("outline last x", out[-1][0], 1.0)

# connector exit (ditch_core.killer.bottom_exit): fill 1:1.5 from the бровка (s=0, z=10) to the toe at s=6
# (z=6), natural ground under / past it falling 1:6 through the toe; bottom 0.4 under the бровка, 0.3 under
# the toe -> crosses the ground where z_line = z_ground: 9.6 - g*s = 6 - (s - 6)/6, g = (9.6 - 5.7)/6
from ditch_core.killer import bottom_exit  # noqa: E402

g_b = (9.6 - 5.7) / 6.0
s_x = bottom_exit(lambda s: 9.6 - g_b * s, lambda s: 6.0 - (s - 6.0) / 6.0, 8.0)
check(
    "exit before the toe",
    s_x if s_x is not None else -1.0,
    (9.6 - 7.0) / (g_b - 1 / 6.0),
    0.001,
)
lines.append(f"  exit {6.0 - s_x:.3f} m before the toe (plan)")
check(
    "no crossing -> None",
    0.0 if bottom_exit(lambda s: 0.0, lambda s: -1.0, 5.0) is None else 1.0,
    0.0,
)

# connector bend (ditch_core.killer.bend_before_toe): slope 1:1.5 from the бровка (s=0, z=10) to the toe
# (s=6, z=6); 1 m along the slope = 1/hypot(1, 1/1.5) in plan; bottom 0.3 under the surface there
from ditch_core.killer import bend_before_toe  # noqa: E402

d_b = 1.0 / math.hypot(1.0, 1.0 / 1.5)
b = bend_before_toe(lambda s: 10.0 - s / 1.5 if s <= 6.0 else None, 6.0, 6.0, 1.0, 0.3)
check("bend plan s", b[0] if b else -1.0, 6.0 - d_b)
check("bend z", b[1] if b else -1.0, 10.0 - (6.0 - d_b) / 1.5 - 0.3)
check(
    "short connector -> no bend",
    0.0 if bend_before_toe(lambda s: 10.0 - s, 0.8, 9.2, 1.0, 0.3) is None else 1.0,
    0.0,
)
check(
    "flat slope -> no bend",
    0.0 if bend_before_toe(lambda s: 6.0, 6.0, 6.0, 1.0, 0.3) is None else 1.0,
    0.0,
)

# exit_line (user scheme 2026-11-16): slope 1:1.5 (s=0 z=10 -> toe s=6 z=6), ground 1:6 through the toe,
# bottom from 9.6 (0.4 under the бровка); 0.3 PERPENDICULAR under the slope at B, B 1 m along the bottom
# before the exit X on the ground
from ditch_core.killer import exit_line  # noqa: E402


def surf(s):
    return 10.0 - s / 1.5 if s <= 6.0 + 1e-9 else None


def gnd(s):
    return 6.0 - (s - 6.0) / 6.0


ex = exit_line(9.6, surf, gnd, 6.0, 1.0, 0.3)
assert ex is not None
g_e, s_x = ex
z_x = 9.6 - g_e * s_x
s_b = s_x - 1.0 / math.hypot(1.0, g_e)
check("exit on the ground", z_x, gnd(s_x), 0.002)
check(
    "0.3 perpendicular at B",
    (surf(s_b) - (9.6 - g_e * s_b)) / math.hypot(1.0, 1 / 1.5),
    0.3,
    0.003,
)
lines.append(
    f"  exit {6.0 - s_x:.3f} m (plan) before the toe, B at s={s_b:.3f}, bottom grade {g_e:.3f}"
)


# clipped corridor: the surface ends at s=6 (z=6) but the ground is 2 m lower there (4 - (s-6)/6); the
# caller extends the slope past the edge -> the exit lies past s=6 and the invariants still hold
def surf_ext(s):
    return 10.0 - s / 1.5


def gnd_low(s):
    return 4.0 - (s - 6.0) / 6.0


ex = exit_line(9.6, surf_ext, gnd_low, 6.0, 1.0, 0.3, s_hi=60.0)
assert ex is not None
g_e, s_x = ex
s_b = s_x - 1.0 / math.hypot(1.0, g_e)
check("clipped: exit past the edge", 1.0 if s_x > 6.0 else 0.0, 1.0, 0)
check("clipped: exit on the ground", 9.6 - g_e * s_x, gnd_low(s_x), 0.002)
check(
    "clipped: 0.3 perpendicular at B",
    (surf_ext(s_b) - (9.6 - g_e * s_b)) / math.hypot(1.0, 1 / 1.5),
    0.3,
    0.003,
)
check(
    "clipped, no extension -> None",
    0.0 if exit_line(9.6, surf, gnd_low, 6.0, 1.0, 0.3) is None else 1.0,
    0.0,
)

# toe_line ("гаситель всегда на подошве"): slope 1:1.5 from (0, 10) to the toe at s=6 (z=6), bottom from 9.6;
# 0.3 perpendicular under the slope 1 m (along the bottom) before the toe; the bottom reaches s=6 under the toe
from ditch_core.killer import toe_line  # noqa: E402

g_t = toe_line(9.6, surf, 6.0, 1.0, 0.3)
assert g_t is not None
s_bt = 6.0 - 1.0 / math.hypot(1.0, g_t)
check(
    "toe_line 0.3 perpendicular at B",
    (surf(s_bt) - (9.6 - g_t * s_bt)) / math.hypot(1.0, 1 / 1.5),
    0.3,
    0.003,
)
d0_t = 6.0 - (9.6 - g_t * 6.0)
lines.append(f"  toe_line: grade {g_t:.3f}, bottom {d0_t:.3f} under the toe")
check("toe_line bottom under the toe", 1.0 if 0.2 < d0_t < 0.45 else 0.0, 1.0, 0)

# apron with d0 = 0.36 (the bottom under the подошва): front face from there, vertical near face at s=0
s_bl6, s_br6, s_q6, z_q6 = apron_section(
    1.5, 0.41, 0.385, 0.5, lambda s: -s / 6.0, d0=0.36
)
check("apron d0: bottom start", s_bl6, (0.41 - 0.36) * 1.5)
pl6, cr6 = apron_planes(
    (0.0, 0.0, 100.0),
    (1.0, 0.0),
    1.5,
    0.41,
    s_br6,
    0.5,
    s_q6,
    z_q6,
    1.2,
    2.07,
    0.5,
    0.36,
)


def worst6(p):
    return min(sum((p[i] - q[i]) * n[i] for i in range(3)) for q, n in pl6)


check("apron d0: 7 planes", len(pl6), 7, 0)
check(
    "apron d0: point on the near wall inside",
    1.0 if worst6((0.01, 0.0, 100.0 - 0.2)) > 0 else 0.0,
    1.0,
    0,
)
check(
    "apron d0: point before the wall outside",
    1.0 if worst6((-0.02, 0.0, 100.0 - 0.2)) < 0 else 0.0,
    1.0,
    0,
)

p = AxisPath([(0.0, 0.0, 10.0), (3.0, 4.0, 9.9), (3.0, 10.0, 9.78)])
check("path length", p.length, 11.0)
x, y, z, ux, uy = p.at(7.0)
check("path at 7 x", x, 3.0)
check("path at 7 y", y, 6.0)
check("path at 7 z", z, 9.9 - 0.12 * 2 / 6)
s = sample_params(11.0, 0.5)
check("samples count", len(s), 23, 0)
s = sample_params(1.2, 0.5)
lines.append(f"samples 1.2/0.5: {[round(v, 3) for v in s]}")

lines.append(f"=== DONE: fails={fails} ===")
os.makedirs(os.path.join(_HERE, "logs"), exist_ok=True)
with open(
    os.path.join(_HERE, "logs", "check_trench_math.log"), "w", encoding="utf-8"
) as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
