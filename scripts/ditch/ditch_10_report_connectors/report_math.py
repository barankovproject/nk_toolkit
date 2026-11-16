"""Pure part of the connector length report (no Civil 3D imports -> testable offline)."""

from __future__ import annotations

import math
from typing import Any

P3 = tuple[float, float, float]


def poly_lengths(pts: list[P3]) -> tuple[float, float, float]:
    """(plan length, 3D length along the slope, drop first -> last vertex) of a polyline."""
    l2 = l3 = 0.0
    for a, b in zip(pts, pts[1:]):
        d2 = math.hypot(b[0] - a[0], b[1] - a[1])
        l2 += d2
        l3 += math.hypot(d2, b[2] - a[2])
    return l2, l3, pts[0][2] - pts[-1][2] if pts else 0.0


def csv_text(rows: list[list[Any]]) -> str:
    """';'-separated CSV for a Russian-locale Excel: decimal comma, cells with ';' or '"' quoted.
    (Dynamo's CPython3 ships without the `csv` module.)"""

    def cell(v: Any) -> str:
        s = str(v).replace(".", ",") if isinstance(v, float) else str(v)
        if any(c in s for c in ';"\n'):
            s = '"' + s.replace('"', '""') + '"'
        return s

    return "".join(";".join(cell(v) for v in r) + "\r\n" for r in rows)


def rows_with_totals(rows: list[dict[str, Any]]) -> list[list[Any]]:
    """CSV body: rows sorted by (trasse, station) with a TOTAL row after each trasse and a grand TOTAL.
    Row keys: trasse, index, station, l2, l3, drop (index / station may be None), type (lining type)."""
    out: list[list[Any]] = []
    rows = sorted(
        rows,
        key=lambda r: (
            r["trasse"],
            r["station"] if r["station"] is not None else math.inf,
        ),
    )
    grand = [0, 0.0, 0.0]
    i = 0
    while i < len(rows):
        trasse = rows[i]["trasse"]
        acc = [0, 0.0, 0.0]
        while i < len(rows) and rows[i]["trasse"] == trasse:
            r = rows[i]
            out.append(
                [
                    trasse,
                    "" if r["index"] is None else r["index"],
                    "" if r["station"] is None else round(r["station"], 2),
                    round(r["l2"], 2),
                    round(r["l3"], 2),
                    round(r["drop"], 2),
                    r.get("type", ""),
                ]
            )
            acc[0] += 1
            acc[1] += r["l2"]
            acc[2] += r["l3"]
            i += 1
        out.append(
            [f"TOTAL {trasse}", acc[0], "", round(acc[1], 2), round(acc[2], 2), "", ""]
        )
        for k in range(3):
            grand[k] += acc[k]
    if rows:
        out.append(
            ["TOTAL", grand[0], "", round(grand[1], 2), round(grand[2], 2), "", ""]
        )
    return out
