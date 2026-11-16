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


def connector_half_bottom(
    s: float,
    length: float,
    bw: float,
    bw_end: float,
    apron_w: float,
    transition: float,
) -> float:
    """Bottom half-width at distance s along the connector of `length` (its height is the ditch_04
    line itself). Over [0, length - transition]: bw -> bw_end linearly; over the last `transition` m
    (scheme: 1000 before the подошва): -> apron_w, the apron's near width."""
    tr = max(0.0, min(transition, length))
    main = length - tr
    if s <= main + 1e-9 and main > 1e-9:
        return 0.5 * (bw + (bw_end - bw) * s / main)
    g = (s - main) / tr if tr > 1e-9 else 1.0
    b0 = bw_end if main > 1e-9 else bw
    return 0.5 * (b0 + (apron_w - b0) * g)


def apron_section(
    fill_m: float,
    depth: float,
    bottom_len: float,
    back_m: float,
    ground: Callable[[float], Optional[float]],
    reach: float = 3.0,
    scan: float = 0.02,
    tol: float = 0.001,
    d0: float = 0.0,
) -> tuple[float, float, float, float]:
    """Apron (щебень гаситель) longitudinal section, s = plan distance from the подошва along the
    fall, z relative to the подошва (user scheme 2026-11-16): the front face continues the fill slope
    1:fill_m from d0 under the подошва (the ditch bottom there; 0 = the bottom reaches the ground) down to
    the flat bottom `depth` under the подошва, the bottom runs `bottom_len`, the back face rises at
    1:back_m until it meets the ground `ground(s)` (relative z; None = off surface).

    Returns (s_bl, s_br, s_q, z_q): bottom start / end and the far top point. Off-surface ground ->
    the last known ground height is held flat."""
    s_bl = max(0.0, depth - d0) * fill_m
    s_br = s_bl + bottom_len
    last = 0.0

    def gap(s: float) -> float:
        nonlocal last
        g = ground(s)
        if g is not None:
            last = g
        return (-depth + (s - s_br) / back_m) - last

    lo, s = s_br, s_br
    while s < s_br + reach:
        s = min(s + scan, s_br + reach)
        if gap(s) >= 0.0:
            hi = s
            while hi - lo > tol:
                mid = 0.5 * (lo + hi)
                if gap(mid) >= 0.0:
                    hi = mid
                else:
                    lo = mid
            s_q = 0.5 * (lo + hi)
            return s_bl, s_br, s_q, -depth + (s_q - s_br) / back_m
        lo = s
    return s_bl, s_br, s, -depth + (s - s_br) / back_m


def apron_planes(
    origin: tuple[float, float, float],
    u: tuple[float, float],
    fill_m: float,
    depth: float,
    s_br: float,
    back_m: float,
    s_q: float,
    z_q: float,
    w_near: float,
    w_far: float,
    side_m: float,
    d0: float = 0.0,
) -> tuple[
    list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    list[tuple[float, float, float]],
]:
    """World half-spaces (point, inward normal) whose intersection is the apron, and its 4 top
    corners. origin = the подошва point, u = unit plan fall direction. Top = plane through the
    подошва line and the far top line (level across the fall); plan outline of the top = trapezoid
    w_near at the подошва -> w_far at s_q; sides slope inward 1:side_m. d0 > 0 (the ditch bottom d0
    under the подошва): the front face starts from there and a vertical near face closes s = 0."""
    ox, oy, oz = origin
    ux, uy = u
    nx, ny = -uy, ux

    def w(s: float, n: float, z: float) -> tuple[float, float, float]:
        return ox + ux * s + nx * n, oy + uy * s + ny * n, oz + z

    def vec(s: float, n: float, z: float) -> tuple[float, float, float]:
        return ux * s + nx * n, uy * s + ny * n, z

    a = z_q / s_q  # top plane rise per m along the fall
    corners = [
        w(0.0, w_near / 2.0, 0.0),
        w(0.0, -w_near / 2.0, 0.0),
        w(s_q, -w_far / 2.0, z_q),
        w(s_q, w_far / 2.0, z_q),
    ]
    s_bl = max(0.0, depth - d0) * fill_m
    s_mid = s_br - 0.5 * (s_br - s_bl)  # middle of the flat bottom
    inside = w(s_mid, 0.0, 0.5 * (-depth + a * s_mid))  # between the bottom and the top
    planes = [
        (w(0.0, 0.0, -depth), (0.0, 0.0, 1.0)),  # bottom
        (
            w(0.0, 0.0, -d0),
            vec(1.0 / fill_m, 0.0, 1.0),
        ),  # front = the ditch bottom extended
        (w(s_br, 0.0, -depth), vec(-1.0 / back_m, 0.0, 1.0)),  # back face
        (w(0.0, 0.0, 0.0), vec(a, 0.0, -1.0)),  # top
    ]
    if d0 > 1e-3:
        planes.append(
            (w(0.0, 0.0, 0.0), vec(1.0, 0.0, 0.0))
        )  # vertical near face at the подошва
    dw = (w_far - w_near) / 2.0 / s_q
    for side in (1.0, -1.0):
        e = vec(1.0, side * dw, a)  # top edge direction
        o = vec(-dw * side, side, 0.0)  # outward plan normal (unnormalised)
        lo_ = math.hypot(o[0], o[1])
        d = (
            -side_m * o[0] / lo_,
            -side_m * o[1] / lo_,
            -1.0,
        )  # down-inward along the face
        p0 = w(0.0, side * w_near / 2.0, 0.0)
        planes.append((p0, _cross(e, d)))
    out = []
    for p, n in planes:
        k = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        n = (n[0] / k, n[1] / k, n[2] / k)
        if sum((inside[i] - p[i]) * n[i] for i in range(3)) < 0.0:
            n = (-n[0], -n[1], -n[2])
        out.append((p, n))
    return out, corners


def _cross(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


# Lining type numbers as the project names them (user 2026-11-16): type 1 = ГСИ-М (long slopes),
# type 2 = Энкамат А20 (short slopes)
TYPE_GSI = 1
TYPE_ENKAMAT = 2


def lining_type(conn_len_3d: Optional[float], split: float) -> int:
    """Slope lining type by the connector length along the slope: >= split -> TYPE_GSI (1, ГСИ-М),
    < split -> TYPE_ENKAMAT (2, Энкамат А20); no connector -> 0 (no slope, no lining)."""
    if conn_len_3d is None:
        return 0
    return TYPE_GSI if conn_len_3d >= split else TYPE_ENKAMAT


def lining_outline(
    left: list[tuple[float, float, float]],
    right: list[tuple[float, float, float]],
    normals: list[tuple[float, float]],
    i0: int,
    side_off: float,
) -> list[tuple[float, float]]:
    """Closed plan outline of the slope lining: the бровки from section i0 on (1 m back from the бровка
    насыпи) to the last section (the подошва), each pushed outward by side_off along its section's
    left normal (ГСИ-М goes 0.25 past the бровки; Энкамат 0). Order: left forward, right back."""
    out: list[tuple[float, float]] = []
    for i in range(i0, len(left)):
        nx, ny = normals[i]
        out.append((left[i][0] + nx * side_off, left[i][1] + ny * side_off))
    for i in range(len(right) - 1, i0 - 1, -1):
        nx, ny = normals[i]
        out.append((right[i][0] - nx * side_off, right[i][1] - ny * side_off))
    return out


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
