"""Offline check of ditch_10_report_connectors/report_math.py. Log: logs/check_connector_report.log"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(
    0, os.path.join(_HERE, "..", "..", "ditch", "ditch_10_report_connectors")
)

from report_math import csv_text, poly_lengths, rows_with_totals  # noqa: E402

lines: list[str] = []
fails = 0


def check(name: str, got: object, want: object, tol: float = 0.005) -> None:
    global fails
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        ok = abs(got - want) <= tol
    else:
        ok = got == want
    fails += 0 if ok else 1
    lines.append(f"{'OK  ' if ok else 'FAIL'} {name}: got {got} want {want}")


# 3-4-5 in plan, dropping 1.2 then flat 1 m
l2, l3, drop = poly_lengths([(0.0, 0.0, 10.0), (3.0, 4.0, 8.8), (4.0, 4.0, 8.8)])
check("plan length", l2, 6.0)
check("3d length", l3, (25 + 1.44) ** 0.5 + 1.0)
check("drop", drop, 1.2)

rows = [
    {"trasse": "1С", "index": 2, "station": 40.0, "l2": 2.0, "l3": 2.2, "drop": 1.0},
    {"trasse": "1С", "index": 1, "station": 20.0, "l2": 3.0, "l3": 3.3, "drop": 1.5},
    {"trasse": "1В", "index": None, "station": None, "l2": 1.0, "l3": 1.1, "drop": 0.5},
]
body = rows_with_totals(rows)
for r in body:
    lines.append(f"  {r}")
check("row count", len(body), 6)
check("1В first (sorted)", body[0][0], "1В")
check("1С sorted by station", body[2][1], 1)
check("1С total plan", body[4][3], 5.0)
check("grand total 3d", body[5][4], 6.6)
check("grand count", body[5][1], 3)
text = csv_text([["trasse", "l"], ["1С", 2.5], ['a;"b"', 3]])
check("csv text", text, 'trasse;l\r\n1С;2,5\r\n"a;""b""";3\r\n')

lines.append(f"=== DONE: fails={fails} ===")
os.makedirs(os.path.join(_HERE, "logs"), exist_ok=True)
with open(
    os.path.join(_HERE, "logs", "check_connector_report.log"), "w", encoding="utf-8"
) as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
