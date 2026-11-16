"""Offline check of ditch_11_build_cross_profiles/profile_math.py. Log: logs/check_cross_profile.log"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(
    0, os.path.join(_HERE, "..", "..", "ditch", "ditch_11_build_cross_profiles")
)

from profile_math import (  # noqa: E402
    apron_polygon,
    chamfer_start,
    ditch_issues,
    label_place,
    line_length,
    pk_label,
    section_line,
    station_of,
)

lines: list[str] = []
fails = 0


def check(name: str, got: float, want: float, tol: float = 0.005) -> None:
    global fails
    ok = abs(got - want) <= tol
    fails += 0 if ok else 1
    lines.append(f"{'OK  ' if ok else 'FAIL'} {name}: got {got:.4f} want {want:.4f}")


# main ditch 10 m along +x (2 collinear pts + a duplicate), connector bends 90 deg down -y for 6 m,
# apron 1.2 m further down -y
chain = [
    (0.0, 0.0, 100.0),
    (5.0, 0.0, 99.9),
    (10.0, 0.0, 99.8),
    (10.0, 0.0, 99.8),
    (10.0, -6.0, 96.0),
    (10.0, -7.2, 96.0),
]
line = section_line(chain, 5.0)
lines.append(f"line: {line}")
check("vertex count (collinear dropped)", len(line), 3, 0)
check("start extended x", line[0][0], -5.0)
check("end extended y", line[-1][1], -12.2)
check("length", line_length(line), 5 + 10 + 7.2 + 5)
s, off = station_of(line, 10.0, -6.0)
check("station of the подошва", s, 5 + 10 + 6)
check("off-line of an on-line point", off, 0.0)
s, off = station_of(line, 3.0, 0.5)
check("station of an off-line point", s, 8.0)
check("its offset", off, 0.5)
poly = apron_polygon(21.0, 96.0, 0.6, 0.985, 0.41, 1.19, -0.2)
check("apron closed", poly[0][0] - poly[-1][0], 0.0)
check("apron bottom z", poly[1][1], 95.59)
check("apron far station", poly[3][0], 22.19)

# label: along +x -> rotation 0, offset up; along -x (leftward) -> folded to 0, never upside down
import math  # noqa: E402

x, y, r = label_place(0.0, 0.0, 10.0, 0.0, 0.5)
check("label rot +x", r, 0.0)
check("label offset y", y, 0.5)
x, y, r = label_place(0.0, 0.0, -10.0, 0.0, 0.5)
check("label rot -x folded", r, 0.0)
x, y, r = label_place(0.0, 0.0, 0.0, -10.0, 0.5)
check("label rot down folded to +90", r, math.pi / 2.0)
check("label offset x for +90", x, -0.5)

for sta, want in (
    (380.0, "ПК3+80.00"),
    (1305.854, "ПК13+05.85"),
    (99.999, "ПК1+00.00"),
    (5.5, "ПК0+05.50"),
):
    got = pk_label(sta, "ПК")
    fails += 0 if got == want else 1
    lines.append(f"{'OK  ' if got == want else 'FAIL'} pk {sta}: got {got} want {want}")

for args, want in (
    ((100.0, None, None, 0.05), ["no_apron"]),
    ((100.0, 100.0, 99.8, 0.05), []),
    ((100.0, 100.2, 100.0, 0.05), ["apron_above"]),
    ((100.0, 100.0, 100.3, 0.05), ["apron_rises"]),
    ((100.0, 100.04, 100.08, 0.05), []),
):
    got = ditch_issues(*args)
    fails += 0 if got == want else 1
    lines.append(
        f"{'OK  ' if got == want else 'FAIL'} issues {args}: got {got} want {want}"
    )

# chamfer start: straight connector (0,0,10) -> (6,0,6), 1 m along the slope before its end
b = chamfer_start([(0.0, 0.0, 10.0), (3.0, 0.0, 8.0), (6.0, 0.0, 6.0)], 1.0)
d_pl = 1.0 / math.hypot(1.0, 4.0 / 6.0)
check("chamfer B x", b[0] if b else -1.0, 6.0 - d_pl)
check("chamfer B z", b[2] if b else -1.0, 10.0 - 4.0 / 6.0 * (6.0 - d_pl))
check(
    "short connector -> None",
    0.0 if chamfer_start([(0.0, 0.0, 1.0), (0.5, 0.0, 0.9)], 1.0) is None else 1.0,
    0.0,
)

got = ditch_issues(100.0, 100.0, 99.8, 0.05, surface_short=True)
fails += 0 if got == ["surface_short"] else 1
lines.append(
    f"{'OK  ' if got == ['surface_short'] else 'FAIL'} issues surface_short: {got}"
)

got = ditch_issues(100.0, None, None, 0.05, expect_apron=False)
fails += 0 if got == ["no_fill"] else 1
lines.append(
    f"{'OK  ' if got == ['no_fill'] else 'FAIL'} issues no connector, no apron -> no_fill: {got}"
)

lines.append(f"=== DONE: fails={fails} ===")
os.makedirs(os.path.join(_HERE, "logs"), exist_ok=True)
with open(
    os.path.join(_HERE, "logs", "check_cross_profile.log"), "w", encoding="utf-8"
) as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
