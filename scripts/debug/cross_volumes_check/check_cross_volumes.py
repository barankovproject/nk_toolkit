"""Offline check of ditch_09_draw_cross_trench/quantities.py. Log: logs/check_cross_volumes.log"""

from __future__ import annotations

import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(
    0, os.path.join(_HERE, "..", "..", "ditch", "ditch_09_draw_cross_trench")
)

from quantities import (  # noqa: E402
    csv_text,
    ditch_items,
    integrate,
    lining_extra_gsi,
    section_props,
    totals_table,
)

lines: list[str] = []
fails = 0


def check(name: str, got: float, want: float, tol: float = 0.005) -> None:
    global fails
    ok = abs(got - want) <= tol
    fails += 0 if ok else 1
    lines.append(f"{'OK  ' if ok else 'FAIL'} {name}: got {got:.4f} want {want:.4f}")


# trapezoid: axis along +x at (0,0), bottom 99.6, half bottom 0.2, бровки on flat ground 100 at w = 0.6
a, p = section_props(
    (0.0, 0.0, 99.6), (0.0, 1.0), 0.2, (0.0, 0.6, 100.0), (0.0, -0.6, 100.0)
)
check("section area", a, (0.4 + 1.2) / 2 * 0.4)
check("section perimeter", p, 0.4 + 2 * math.hypot(0.4, 0.4))

# 10 m flat, then the same over a 10 m run falling 1 m (3D length sqrt(101))
vol, area, l3 = integrate([(0.0, 99.6, a, p), (10.0, 99.6, a, p)])
check("volume 10 m", vol, 3.2)
check("surface 10 m", area, 10 * p)
vol, area, l3 = integrate([(0.0, 99.6, a, p), (10.0, 98.6, a, p)])
check("volume on a grade (plan step)", vol, 3.2)
check("surface on a grade (3D step)", area, math.sqrt(101.0) * p)
check("length 3D", l3, math.sqrt(101.0))


class K:
    gsi_thickness = 0.17
    exc_mech_share = 0.85
    reserve_enkamat = 1.2
    reserve_geo = 1.2
    reserve_stone = 1.05
    gsi_mat_area = 6.0
    anchor_area = 1.0


q1 = ditch_items(5.0, 20.0, 1, 10.0, 0.5, 2.0, K)  # ГСИ 10 m2
check("excavation total", q1["exc_mech"] + q1["exc_manual"], 5.0 + 0.5 + 1.7)
check("mech 85 %", q1["exc_mech"], (7.2) * 0.85)
check("gsi pcs", q1["gsi_pcs"], 2.0, 0)
check("stone", q1["stone"], 10 * 0.17 * 1.05)
check("geotextile", q1["geotextile"], 12.0)
check("anchors", q1["anchors"], 10.0, 0)
check("gravel", q1["gravel"], 0.525)
check("no enkamat for ГСИ", q1["enkamat"], 0.0)
q2 = ditch_items(4.0, 15.0, 2, 8.5, 0.4, 1.4, K)  # Энкамат 8.5 m2
check("enkamat x1.2", q2["enkamat"], 10.2)
check("enkamat anchors", q2["anchors"], 9.0, 0)
check("no gsi for Энкамат", q2["gsi_pcs"], 0.0)
check("enkamat: no subcut", q2["exc_mech"] + q2["exc_manual"], 4.4)

# ГСИ extras: strips 0.25 x 2 x 10 m + apron entry (front 0.6 run / 0.41 drop + 0.3) x (1.2 + 0.5)
ex = lining_extra_gsi(10.0, 0.25, (0.6, 0.41), 0.3, 1.2)
check("gsi extra", ex, 5.0 + (math.hypot(0.6, 0.41) + 0.3) * 1.7)

items = [("exc_mech", "мех", "м3"), ("gsi_pcs", "ГСИ", "шт")]
tab = totals_table([("1С", q1), ("1С", q2), ("1В", q1)], items)
lines.append(f"  table: {tab}")
check(
    "table: trasse columns sorted", 1.0 if tab[0][2:4] == ["1В", "1С"] else 0.0, 1.0, 0
)
check("table: total pcs", tab[2][-1], 4.0, 0)
check("table: ditch count", tab[3][-1], 3.0, 0)
text = csv_text(tab)
check("csv decimal comma", 1.0 if "," in text.splitlines()[1] else 0.0, 1.0, 0)

lines.append(f"=== DONE: fails={fails} ===")
os.makedirs(os.path.join(_HERE, "logs"), exist_ok=True)
with open(
    os.path.join(_HERE, "logs", "check_cross_volumes.log"), "w", encoding="utf-8"
) as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
