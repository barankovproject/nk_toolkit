"""Apron (щебень гаситель) geometry for one ditch_04 apron line, with the project parameters applied.
Pure (no Civil 3D imports): shared by ditch_09 (the solid) and ditch_11 (its section on the profile)."""

from __future__ import annotations

import math
from typing import Any, Callable, Optional

from ditch_core.config import CONFIG

from .config import TRENCH
from .trench_math import apron_section, fit_cut_slope, sample_params

P3 = tuple[float, float, float]


def apron_geometry(
    apron: list[P3],
    elev: Callable[[float, float], Optional[float]],
    conn: Optional[list[P3]] = None,
) -> Optional[dict[str, Any]]:
    """Section of the apron along the fall for the ditch_04 apron line (apron[0] = its start).

    With `conn` (the ditch_04 connector ending at apron[0], user 2026-11-16): the start is where the
    connector bottom meets the natural ground, at its z; the front face continues the connector bottom
    (fill_m = its plan run per m of drop); `elev` should be the natural ground. Without: the start is the
    подошва on `elev` and the front face continues the fill slope fitted behind it (old behaviour).

    Keys: d0 (ditch bottom depth under the apron start, conn mode), origin (x, y, z_toe), u (plan unit fall direction), fill_m, fitted (False = TRENCH.apron_fill_m
    fallback), depth, s_bl, s_br, s_q, z_q (s along u from the start, z relative to z_toe; see
    trench_math.apron_section). None if the line is degenerate.
    """
    (xa, ya, za), (xb, yb, _) = apron[0], apron[-1]
    length = math.hypot(xb - xa, yb - ya)
    if length <= 1e-6:
        return None
    ux, uy = (xb - xa) / length, (yb - ya) / length
    fit: Any = None
    run = (
        sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(conn, conn[1:]))
        if conn
        else 0.0
    )
    drop = conn[0][2] - conn[-1][2] if conn else 0.0
    d0 = 0.0
    if conn and run > 1e-6 and drop > 1e-6:
        # the apron at the подошва on the ground; the ditch bottom ends d0 under it (thin fill / dug in,
        # user 2026-11-16) and the front face continues it
        zg = elev(xa, ya)
        z_toe = zg if zg is not None and zg > za else za
        d0 = z_toe - za
        fill_m = run / drop
        fit = True
    else:
        z_toe = elev(xa, ya)
        if z_toe is None:
            z_toe = za
        # fill slope behind the подошва (rising along -u)
        prof = [
            (d, elev(xa - ux * d, ya - uy * d))
            for d in sample_params(CONFIG.cut_probe, CONFIG.cut_step)
        ]
        fit = fit_cut_slope(prof, CONFIG.scarp_min_slope, CONFIG.cut_fit_len)
        fill_m = 1.0 / fit[2] if fit is not None else TRENCH.apron_fill_m

    def ground(s: float) -> Optional[float]:
        z = elev(xa + ux * s, ya + uy * s)
        return None if z is None else z - z_toe

    depth = TRENCH.apron_solid_depth
    s_bl, s_br, s_q, z_q = apron_section(
        fill_m, depth, TRENCH.apron_bottom_len, TRENCH.apron_back_m, ground, d0=d0
    )
    return {
        "d0": d0,
        "origin": (xa, ya, z_toe),
        "u": (ux, uy),
        "fill_m": fill_m,
        "fitted": fit is not None,
        "depth": depth,
        "s_bl": s_bl,
        "s_br": s_br,
        "s_q": s_q,
        "z_q": z_q,
    }
