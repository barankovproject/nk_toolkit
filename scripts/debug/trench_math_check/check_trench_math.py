"""Offline check of ditch_09_draw_cross_trench/trench_math.py. Log: logs/check_trench_math.log"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "..", "ditch", "ditch_09_draw_cross_trench"))

from trench_math import AxisPath, daylight_offset, sample_params  # noqa: E402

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
with open(os.path.join(_HERE, "logs", "check_trench_math.log"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
