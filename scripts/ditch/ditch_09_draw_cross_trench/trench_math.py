"""Pure geometry of the Arhyz cross-ditch trench (no Civil 3D imports -> testable offline).

The ditch_04 line is the trench bottom axis. Each side slope (1:m) rises from the bottom edge
(axis +- half_b) until it meets the surface -- the бровка (daylight). The start end at the cut
slope is closed by a 1:m end slope; its top edge has the bottom width, joined to the бровки
diagonally (the chamfered tip of the scheme).
"""

from __future__ import annotations

import math
from typing import Callable, Optional

from ditch_core.cut_start import bottom_start, fit_cut_slope  # noqa: F401  (re-export)

Elev = Callable[[float], Optional[float]]


def daylight_offset(
    z_bot: float,
    half_b: float,
    m: float,
    elev_at: Elev,
    w_max: float,
    scan: float = 0.05,
    tol: float = 0.002,
) -> tuple[float, str]:
    """Offset w >= half_b where the slope z_bot + (w - half_b) / m meets the surface elev_at(w).

    Returns (w, status): "ok"; "shallow" (bottom at/above ground at the edge -> w = half_b);
    "off_surface" (surface lost before daylight -> last offset with ground); "w_max" (no daylight
    within w_max). Scans outward by `scan`, then bisects the bracket.
    """

    def gap(w: float) -> Optional[float]:
        z = elev_at(w)
        if z is None:
            return None
        return z - (z_bot + (w - half_b) / m)

    g0 = gap(half_b)
    if g0 is None:
        return half_b, "off_surface"
    if g0 <= 0.0:
        return half_b, "shallow"
    lo = half_b
    w = half_b
    while w < w_max:
        w = min(w + scan, w_max)
        g = gap(w)
        if g is None:
            return lo, "off_surface"
        if g <= 0.0:
            hi = w
            while hi - lo > tol:
                mid = 0.5 * (lo + hi)
                gm = gap(mid)
                if gm is None or gm <= 0.0:
                    hi = mid
                else:
                    lo = mid
            return 0.5 * (lo + hi), "ok"
        lo = w
    return w_max, "w_max"


def connector_section(
    s: float,
    length: float,
    d_join: float,
    depth_end: float,
    bw: float,
    bw_end: float,
    apron_w: float,
    transition: float,
    apron_depth: float,
) -> tuple[float, float]:
    """(depth, bottom half-width) at distance s along the connector of `length`.

    Over [0, length - transition]: depth d_join -> depth_end, bottom bw -> bw_end linearly. Over the
    last `transition` m (scheme: 1000 before the подошва): depth -> apron_depth and bottom -> apron_w,
    so at the подошва the ditch bottom meets the apron (щебень) bottom at its near edge.
    """
    tr = max(0.0, min(transition, length))
    main = length - tr
    if s <= main + 1e-9 and main > 1e-9:
        f = s / main
        return d_join + (depth_end - d_join) * f, 0.5 * (bw + (bw_end - bw) * f)
    g = (s - main) / tr if tr > 1e-9 else 1.0
    d0, b0 = (depth_end, bw_end) if main > 1e-9 else (d_join, bw)
    return d0 + (apron_depth - d0) * g, 0.5 * (b0 + (apron_w - b0) * g)


def hachures(
    pairs: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    step: float,
    short_frac: float,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    """Slope ticks (бергштрихи) for one side: `pairs` = consecutive cross-sections (бровка point,
    bottom-edge point). A tick every `step` m of plan length along the бровка, from the бровка toward
    the bottom edge, alternating full length and `short_frac` of it (first one full)."""
    ticks: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    if len(pairs) < 2:
        return ticks
    k = 0
    next_s = 0.0
    run = 0.0
    for (ta, ba), (tb, bb) in zip(pairs, pairs[1:]):
        seg = math.hypot(tb[0] - ta[0], tb[1] - ta[1])
        while seg > 1e-9 and next_s <= run + seg + 1e-9:
            f = (next_s - run) / seg
            top = _lerp(ta, tb, f)
            bot = _lerp(ba, bb, f)
            frac = 1.0 if k % 2 == 0 else short_frac
            ticks.append((top, _lerp(top, bot, frac)))
            k += 1
            next_s += step
        run += seg
    return ticks


def _lerp(
    a: tuple[float, float, float], b: tuple[float, float, float], f: float
) -> tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * f,
        a[1] + (b[1] - a[1]) * f,
        a[2] + (b[2] - a[2]) * f,
    )


def sample_params(length: float, step: float) -> list[float]:
    """Distances 0..length every `step`, both ends included (a short tail is kept, not merged)."""
    if length <= 0.0:
        return [0.0]
    n = max(1, int(math.ceil(length / step - 1e-9)))
    return [length * i / n for i in range(n + 1)]


class AxisPath:
    """Piecewise-linear 3D path (the ditch_04 polyline) with plan-distance parametrisation."""

    def __init__(self, pts: list[tuple[float, float, float]]) -> None:
        self.pts = [p for i, p in enumerate(pts) if i == 0 or _d2(p, pts[i - 1]) > 1e-9]
        self.cum = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.cum.append(self.cum[-1] + _d2(a, b))

    @property
    def length(self) -> float:
        return self.cum[-1]

    def at(self, s: float) -> tuple[float, float, float, float, float]:
        """(x, y, z, ux, uy) at plan distance s (clamped); u = unit plan direction of the segment."""
        s = max(0.0, min(self.length, s))
        i = 0
        while i < len(self.cum) - 2 and self.cum[i + 1] < s:
            i += 1
        a, b = self.pts[i], self.pts[i + 1]
        seg = self.cum[i + 1] - self.cum[i]
        t = (s - self.cum[i]) / seg if seg > 0 else 0.0
        ux, uy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
        return (
            a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t,
            ux,
            uy,
        )


def _d2(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])
