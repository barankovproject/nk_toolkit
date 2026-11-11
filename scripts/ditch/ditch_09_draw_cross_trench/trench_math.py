"""Pure geometry of the Arhyz cross-ditch trench (no Civil 3D imports -> testable offline).

The ditch_04 line is the trench bottom axis. Each side slope (1:m) rises from the bottom edge
(axis +- half_b) until it meets the surface -- the бровка (daylight). The start end at the cut
slope is closed by a 1:m end slope; its top edge has the bottom width, joined to the бровки
diagonally (the chamfered tip of the scheme).
"""

from __future__ import annotations

import math
from typing import Callable, Optional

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


def fit_cut_slope(
    profile: list[tuple[float, Optional[float]]],
    steep: float,
    fit_len: float,
) -> Optional[tuple[float, float, float]]:
    """Trasse cut slope behind the ditch start, from a ground profile [(d, z)] sampled along -u
    (d >= 0 = distance back from the start into the cut, ascending).

    Toe = first sample whose next segment rises at >= `steep`; the slope k (rise per plan m along the
    ditch direction) is the least-squares fit over [d_toe, d_toe + fit_len] while it stays steep.
    Returns (d_toe, z_plane0, k) or None when no cut slope is found; the fitted plane is
    z(d) = z_plane0 + k*d, i.e. z_plane0 is its height above the ditch start (d = 0).
    """
    pts = [(d, z) for d, z in profile if z is not None]
    for i in range(len(pts) - 1):
        d0, z0 = pts[i]
        d1, z1 = pts[i + 1]
        if d1 > d0 and (z1 - z0) / (d1 - d0) >= steep:
            fit = [(d0, z0)]
            for j in range(i + 1, len(pts)):
                dj, zj = pts[j]
                dp, zp = pts[j - 1]
                if dj - d0 > fit_len + 1e-9 or (zj - zp) / (dj - dp) < steep:
                    break
                fit.append((dj, zj))
            n = len(fit)
            md = sum(p[0] for p in fit) / n
            mz = sum(p[1] for p in fit) / n
            sdd = sum((p[0] - md) ** 2 for p in fit)
            if (
                sdd <= 0.0
            ):  # fit_len shorter than one sample step: the first steep segment alone
                k = (z1 - z0) / (d1 - d0)
                return d0, z0 - k * d0, k
            k = sum((p[0] - md) * (p[1] - mz) for p in fit) / sdd
            return d0, mz - k * md, k
    return None


def bottom_start(z_plane0: float, k: float, z_a: float, g: float) -> float:
    """Axis coordinate t (+ = into the trasse) where the cut-slope plane z_plane0 - k*t meets the
    trench bottom z_a - g*t (g = bottom fall per m along +t)."""
    return (z_plane0 - z_a) / (k - g)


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
