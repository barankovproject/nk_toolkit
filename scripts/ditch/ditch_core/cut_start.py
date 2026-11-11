"""Cross-ditch start at the trasse cut slope (pure math, no Civil 3D imports).

The ditch end face continues the trasse cut slope (откос выемки) down to the ditch bottom (user
2026-11-11, Arhyz scheme type 1): the bottom starts where the cut-slope plane, read from the surface
behind the start, meets the bottom line -- about depth * m into the trasse from the slope toe.
Shared by ditch_04_build_cross (where the ditch line starts) and ditch_09_draw_cross_trench (the
end-face drawing).
"""

from __future__ import annotations

import math
from typing import Callable, Optional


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


def cut_start_offset(
    elev: Callable[[float, float], Optional[float]],
    start: tuple[float, float, float],
    end: tuple[float, float, float],
    probe: float,
    step: float,
    steep: float,
    fit_len: float,
) -> Optional[tuple[float, float, float]]:
    """(t0, d_toe, k) for a straight ditch start -> end: t0 = shift of the bottom start along the
    ditch (+ = into the trasse, - = back into the cut), d_toe = toe distance behind `start`, k = cut
    slope rise per m along the ditch. None when no cut slope is found within `probe` behind `start`."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 1e-6:
        return None
    ux, uy = dx / length, dy / length
    g = (start[2] - end[2]) / length
    n = max(1, int(math.ceil(probe / step - 1e-9)))
    prof = [
        (
            probe * i / n,
            elev(start[0] - ux * probe * i / n, start[1] - uy * probe * i / n),
        )
        for i in range(n + 1)
    ]
    cut = fit_cut_slope(prof, steep, fit_len)
    if cut is None:
        return None
    d_toe, zp0, k = cut
    return bottom_start(zp0, k, start[2], g), d_toe, k
