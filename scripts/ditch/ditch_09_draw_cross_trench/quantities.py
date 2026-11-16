"""Cross-ditch quantity ведомость (user 2026-11-16) -- pure math, no Civil 3D imports (testable offline).

ditch_09 records every trench cross-section (vertical plane across the axis): its area under the ground
line between the бровки and its wetted perimeter (bottom + both slopes). Integrated along the axis:
  volume  = sum of mean area x plan step       (Cavalieri: vertical sections, plan spacing)
  area 3D = sum of mean perimeter x 3D step    (the surface strip follows the axis grade)
The per-ditch items are then built from these + the lining type + the apron solid, see ditch_items.
"""

from __future__ import annotations

import math
from typing import Any, Optional

P3 = tuple[float, float, float]


def section_props(
    axis: P3, n: tuple[float, float], hb: float, left: P3, right: P3
) -> tuple[float, float]:
    """(area, perimeter) of one trench cross-section. axis = the bottom centre (x, y, z_bottom),
    n = left unit normal, hb = bottom half width, left / right = the бровки. Area = polygon бровка L ->
    bottom edge L -> bottom edge R -> бровка R (top closed by the straight line between the бровки)."""
    x, y, zb = axis
    wl = (left[0] - x) * n[0] + (left[1] - y) * n[1]
    wr = -((right[0] - x) * n[0] + (right[1] - y) * n[1])
    poly = [(wl, left[2]), (hb, zb), (-hb, zb), (-wr, right[2])]
    a = 0.0
    for (u1, v1), (u2, v2) in zip(poly, poly[1:] + poly[:1]):
        a += u1 * v2 - u2 * v1
    perim = (
        2.0 * hb
        + math.hypot(wl - hb, left[2] - zb)
        + math.hypot(wr - hb, right[2] - zb)
    )
    return abs(a) / 2.0, perim


def integrate(
    samples: list[tuple[float, float, float, float]],
) -> tuple[float, float, float]:
    """samples = [(s plan along the axis, z bottom, area, perimeter)] in order -> (volume, surface area
    3D, axis length 3D). Trapezoid rule between consecutive samples."""
    vol = area = l3 = 0.0
    for (s1, z1, a1, p1), (s2, z2, a2, p2) in zip(samples, samples[1:]):
        ds = s2 - s1
        if ds <= 1e-9:
            continue
        d3 = math.hypot(ds, z2 - z1)
        vol += 0.5 * (a1 + a2) * ds
        area += 0.5 * (p1 + p2) * d3
        l3 += d3
    return vol, area, l3


def ditch_items(
    ditch_vol: float,
    ditch_area: float,
    lining_type: int,
    lining_area: float,
    apron_vol: float,
    anchor_trench_len: float,
    k: Any,
) -> dict[str, float]:
    """Per-ditch ведомость items (keys = k.items keys). lining_type: 1 ГСИ-М, 2 Энкамат, 0 none;
    lining_area = 3D area of the lining (for ГСИ incl. the side strips and the apron entry).
    k = the factor config (TRENCH)."""
    gsi = lining_area if lining_type == 1 else 0.0
    enk = lining_area if lining_type == 2 else 0.0
    exc = ditch_vol + apron_vol + gsi * k.gsi_thickness
    return {
        "exc_mech": exc * k.exc_mech_share,
        "exc_manual": exc * (1.0 - k.exc_mech_share),
        "planning": ditch_area,
        "backfill_anchor": 0.0,  # anchor trench sections not given yet (user 2026-11-16)
        "geotextile": gsi * k.reserve_geo,
        "bentomat": gsi * k.reserve_geo,
        "gsi_pcs": float(math.ceil(gsi / k.gsi_mat_area - 1e-9)) if gsi > 0 else 0.0,
        "anchors": float(math.ceil(lining_area / k.anchor_area - 1e-9))
        if lining_area > 0
        else 0.0,
        "stone": gsi * k.gsi_thickness * k.reserve_stone,
        "gravel": apron_vol * k.reserve_stone,
        "enkamat": enk * k.reserve_enkamat,
        "anchor_trench_len": anchor_trench_len if lining_type else 0.0,
    }


def totals_table(
    rows: list[tuple[str, dict[str, float]]],
    items: list[tuple[str, str, str]],
) -> list[list[Any]]:
    """[(trasse, items)] per ditch -> table rows: header, then one row per item: name; unit; one column
    per trasse (sorted); total. Pieces (шт) are summed per ditch (each ditch rounded up on its own)."""
    trasses = sorted({t for t, _ in rows})
    out: list[list[Any]] = [["Наименование работ", "Ед. изм."] + trasses + ["Итого"]]
    for key, name, unit in items:
        per = [sum(q.get(key, 0.0) for t, q in rows if t == tr) for tr in trasses]
        nd = 0 if unit == "шт" else 2
        out.append(
            [name, unit]
            + [round(v, nd) if nd else int(v) for v in per]
            + [round(sum(per), nd) if nd else int(sum(per))]
        )
    out.append(
        ["Количество канав", "шт"]
        + [sum(1 for t, _ in rows if t == tr) for tr in trasses]
        + [len(rows)]
    )
    return out


def csv_text(rows: list[list[Any]]) -> str:
    """';'-separated CSV for a Russian-locale Excel (decimal comma); Dynamo's CPython3 has no `csv`."""

    def cell(v: Any) -> str:
        s = str(v).replace(".", ",") if isinstance(v, float) else str(v)
        if any(c in s for c in ';"\n'):
            s = '"' + s.replace('"', '""') + '"'
        return s

    return "".join(";".join(cell(v) for v in r) + "\r\n" for r in rows)


def lining_extra_gsi(
    lining_len3d: float,
    side: float,
    apron_front: Optional[tuple[float, float]],
    apron_tail: float,
    apron_w_near: float,
) -> float:
    """ГСИ beyond the ditch surface: the side strips (side m past each бровка along the lining) + the
    entry into the apron -- down its front face to its bottom and apron_tail further along the bottom
    (user 2026-11-16), over the apron near width + both side strips. apron_front = (plan run, drop) of
    the front face, None = no apron."""
    extra = 2.0 * side * lining_len3d
    if apron_front is not None:
        extra += (math.hypot(*apron_front) + apron_tail) * (apron_w_near + 2.0 * side)
    return extra
