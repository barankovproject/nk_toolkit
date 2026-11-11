"""Offline check of ditch_09_draw_cross_trench/trench_math.py. Log: logs/check_trench_math.log"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "..", "ditch"))
sys.path.insert(
    0, os.path.join(_HERE, "..", "..", "ditch", "ditch_09_draw_cross_trench")
)

from trench_math import (  # noqa: E402
    AxisPath,
    bottom_start,
    connector_section,
    daylight_offset,
    fit_cut_slope,
    hachures,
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

# connector 5 m: 0..4 m depth 0.4->0.3 / bottom 0.4->0.6, last 1 m depth -> 0.3 (apron) / bottom -> 1.2
d, hb = connector_section(4.0, 5.0, 0.4, 0.3, 0.4, 0.6, 1.2, 1.0, 0.3)
check("conn at 4 depth", d, 0.3)
check("conn at 4 half bottom", hb, 0.3)
d, hb = connector_section(5.0, 5.0, 0.4, 0.3, 0.4, 0.6, 1.2, 1.0, 0.3)
check("conn end depth", d, 0.3)
check("conn end half bottom", hb, 0.6)
d, hb = connector_section(2.0, 5.0, 0.4, 0.3, 0.4, 0.6, 1.2, 1.0, 0.3)
check("conn at 2 depth", d, 0.35)
d, hb = connector_section(0.4, 0.8, 0.4, 0.3, 0.4, 0.6, 1.2, 1.0, 0.3)
check("short conn mid depth", d, 0.35)
check("short conn mid half bottom", hb, 0.4)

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
