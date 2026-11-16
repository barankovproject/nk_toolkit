from __future__ import annotations

import math
from typing import Any, NamedTuple, Optional

from .geometry import line_intersect_s


class Killer(NamedTuple):
    """Stilling-apron construction at the foot of the откос насыпи.

    connector_top — where the (extended) ditch meets the connector = new ditch
                    end. The main ditch is drawn start → connector_top. When
                    has_connector is False the main ditch connects straight to the
                    apron and connector_top == near (no separate connector drawn).
    near, far     — the two ends of the horizontal гаситель apron (near = the
                    trasse-side end where the connector / ditch lands).
    has_connector — True when a connector segment (connector_top → near) runs down
                    the откос; False when the ditch joins the apron directly.
    bend          — optional connector vertex between connector_top and near: the
                    bottom 1 m (along the slope) before the подошва, connector_depth_toe
                    under the surface (bend_before_toe); None = straight connector.
    """

    connector_top: tuple[float, float, float]
    near: tuple[float, float, float]
    far: tuple[float, float, float]
    has_connector: bool = True
    bend: Optional[tuple[float, float, float]] = None
    # m the trasse surface edge sits above the natural ground when the откос had to be extended past it
    # (clipped corridor model); 0 = the surface reaches the ground
    surface_gap: float = 0.0


def bend_before_toe(
    z_surf: Any,
    s_foot: float,
    z_foot: float,
    along: float,
    depth: float,
) -> Optional[tuple[float, float]]:
    """(s, z) of the connector bottom bend (user scheme 2026-11-16, section 1-1): `along` m along the
    slope before the подошва (s_foot, z_foot on the surface), `depth` under the surface there (vertical, on
    the axis); from it the bottom rises to the подошва. z_surf(s) = surface on the axis (None = off).
    None when the connector is too short or the slope too flat for the bend to make sense."""
    d = along
    for _ in range(4):  # plan distance whose slope length is `along`
        if s_foot - d <= 0.1:
            return None
        z = z_surf(s_foot - d)
        if z is None:
            return None
        g = (z - z_foot) / d
        d = along / math.hypot(1.0, g)
    s_b = s_foot - d
    if s_b <= 0.1:
        return None
    z = z_surf(s_b)
    if z is None or z - depth <= z_foot:
        return None
    return s_b, z - depth


def _surface_foot(
    surface: Any,
    cx: float,
    cy: float,
    dx: float,
    dy: float,
    step: float,
    max_reach: float,
) -> Optional[tuple[float, float]]:
    """Surface edge (подошва) walking from the axis along (dx,dy).

    Steps out by `step` to the last on-surface sample, then bisects between it
    and the first off-surface point so the edge — and the apron that sits on it —
    lands on the true подошва, not up to one `step` short of it. Returns
    (distance_from_axis, surface_elevation), or None if the axis is off-surface.
    """

    def elev(s: float) -> Optional[float]:
        try:
            return float(surface.FindElevationAtXY(cx + dx * s, cy + dy * s))
        except Exception:
            return None

    last: Optional[tuple[float, float]] = None
    s = 0.0
    while s <= max_reach + 1e-9:
        z = elev(s)
        if z is None:
            break
        last = (s, z)
        s += step
    if last is None:
        return None

    lo_s, lo_z = last
    hi_s = lo_s + step
    if hi_s > max_reach:  # ran into the reach cap, not a real edge — don't refine
        return last
    for _ in range(24):  # bisect to the surface edge (~µm)
        mid = 0.5 * (lo_s + hi_s)
        z = elev(mid)
        if z is None:
            hi_s = mid
        else:
            lo_s, lo_z = mid, z
    return (lo_s, lo_z)


def bottom_exit(
    z_line: Any,
    ground: Any,
    s_hi: float,
    step: float = 0.05,
    tol: float = 1e-4,
) -> Optional[float]:
    """First s in (0, s_hi] where the ditch bottom line z_line(s) comes down to the natural ground
    ground(s) (None = no ground there): the bottom starts above the ground under the fill and crosses
    it near the подошва. Scan by `step`, then bisect. None if it never crosses."""
    lo = 0.0
    s = 0.0
    while s < s_hi:
        s = min(s + step, s_hi)
        g = ground(s)
        if g is None:
            continue
        if z_line(s) <= g:
            hi = s
            while hi - lo > tol:
                mid = 0.5 * (lo + hi)
                gm = ground(mid)
                if gm is not None and z_line(mid) <= gm:
                    hi = mid
                else:
                    lo = mid
            return 0.5 * (lo + hi)
        lo = s
    return None


def exit_line(
    z_bot: float,
    z_surf: Any,
    z_ground: Any,
    s_foot: float,
    along: float,
    depth_perp: float,
    iters: int = 8,
    s_hi: Optional[float] = None,
) -> Optional[tuple[float, float]]:
    """Straight connector bottom from (0, z_bot) (user scheme 2026-11-16, profile along the ditch): at the
    chamfer start B -- `along` m along the slope before the exit X -- it is `depth_perp` under the slope
    surface z_surf, measured perpendicular to the slope; X = where it meets the natural ground z_ground.
    B and X depend on each other -> fixed-point iteration from B = `along` before the подошва. z_surf may
    extend past the surface edge (extrapolated slope); the exit is searched up to s_hi (default
    s_foot + 2). Returns (g = bottom fall per plan m, s_x) or None (surface / ground missing, no exit)."""
    s_hi = s_foot + 2.0 if s_hi is None else s_hi
    s_b = s_foot - along
    s_x: Optional[float] = None
    g = 0.0
    for _ in range(iters):
        if s_b <= 0.05:
            return None
        z0 = z_surf(s_b)
        lo, hi = max(0.0, s_b - 0.25), s_b + 0.25
        za, zc = z_surf(lo), z_surf(hi)
        if (
            zc is None
        ):  # no extrapolation past the edge: slope from the stretch before it
            hi = min(s_foot, hi)
            zc = z_surf(hi)
        if z0 is None or za is None or zc is None or hi - lo <= 1e-6:
            return None
        k = (za - zc) / (hi - lo)  # slope fall per plan m
        z_b = z0 - depth_perp * math.hypot(1.0, k)  # perpendicular offset -> vertical
        g = (z_bot - z_b) / s_b

        def z_line(s: float) -> float:
            return z_bot - g * s

        s_x = bottom_exit(z_line, z_ground, s_hi)
        if s_x is None or s_x <= 0.1:
            return None
        s_b_new = s_x - along / math.hypot(1.0, g)
        if abs(s_b_new - s_b) < 1e-3:
            break
        s_b = s_b_new
    return (g, s_x) if s_x is not None else None


def toe_line(
    z_bot: float,
    z_surf: Any,
    s_toe: float,
    along: float,
    depth_perp: float,
    iters: int = 6,
) -> Optional[float]:
    """Straight connector bottom from (0, z_bot) to the подошва s_toe (user 2026-11-16: the apron always
    at the подошва): at B -- `along` m along the bottom before s_toe -- it is `depth_perp` under the slope
    surface z_surf, perpendicular to the slope. On thin fill it runs into the natural ground near the toe
    (dug in). Returns g (bottom fall per plan m) or None (too short / surface missing)."""
    g = None
    d = along
    for _ in range(iters):
        s_b = s_toe - d
        if s_b <= 0.05:
            return None
        z0 = z_surf(s_b)
        lo, hi = max(0.0, s_b - 0.25), min(s_toe, s_b + 0.25)
        za, zc = z_surf(lo), z_surf(hi)
        if z0 is None or za is None or zc is None or hi - lo <= 1e-6:
            return None
        k = (za - zc) / (hi - lo)  # slope fall per plan m
        z_b = z0 - depth_perp * math.hypot(1.0, k)  # perpendicular offset -> vertical
        g = (z_bot - z_b) / s_b
        d_new = along / math.hypot(1.0, g)
        if abs(d_new - d) < 1e-4:
            break
        d = d_new
    return g


def build_killer_fall(
    surface: Any,
    bot: tuple[float, float, float],
    fall: tuple[float, float],
    cfg: Any,
    ground: Any = None,
) -> Optional[Killer]:
    """Connector + apron turned down the fill slope (Arhyz scheme, user 2026-11-11): the main ditch
    ends at its бровка насыпи end `bot`; there the axis bends and the connector runs along `fall` (unit
    plan direction straight down the откос насыпи, i.e. the trasse normal toward the fill side) to the
    подошва; the apron starts AT the подошва and runs cfg.apron_len beyond it along the same direction
    (scheme: the 1.2 -> 2.0 trapezoid lies past the toe, on the natural ground).

    connector_top = bot (the ditch is not extended); near = the подошва, far = apron_len past it, both
    at the подошва level. A подошва within 0.1 m of the бровка -> no connector (near = bot). None when
    the surface ends right at the бровка (no откос).

    With `ground` (the natural ground TIN, user scheme 2026-11-16): the connector bottom is one straight
    line from `bot`, cfg.connector_depth_toe PERPENDICULAR to the откос under its surface at the chamfer
    start (cfg.chamfer_len along the slope before the exit), ending where it comes down to the natural
    ground (exit_line) -- near = that exit point, the apron runs on from it (its front face continues the
    bottom). No exit found -> the ending on the подошва below.
    """
    fx, fy = fall
    foot = _surface_foot(
        surface, bot[0], bot[1], fx, fy, cfg.sample_step, cfg.max_reach
    )
    if foot is None:
        return None
    s_foot, z_foot = foot
    if s_foot < 1e-3:
        return None
    # no real откос насыпи past the бровка (user 2026-11-16, CD_1С_028/038/059/060: the terrain rises or
    # stays level -- cut on both sides): no connector / apron, the ditch just ends at the бровка
    try:
        z_brovka = float(surface.FindElevationAtXY(bot[0], bot[1]))
    except Exception:
        z_brovka = bot[2] + cfg.ditch_depth
    if z_brovka - z_foot < cfg.min_fill_drop:
        return None

    def pt(s: float, z: float) -> tuple[float, float, float]:
        return (bot[0] + fx * s, bot[1] + fy * s, z)

    def z_ground(s: float) -> Optional[float]:
        try:
            return float(ground.FindElevationAtXY(bot[0] + fx * s, bot[1] + fy * s))
        except Exception:
            return None

    if s_foot > 0.1 and ground is not None:

        def z_surf_raw(s: float) -> Optional[float]:
            try:
                return float(
                    surface.FindElevationAtXY(bot[0] + fx * s, bot[1] + fy * s)
                )
            except Exception:
                return None

        # the trasse (corridor) surface may end in the air above the natural ground (clipped model):
        # then the откос is extended past its edge with its last-metre slope, down to the ground
        zg_foot = z_ground(s_foot)
        gap = (z_foot - zg_foot) if zg_foot is not None else 0.0
        k_end = None
        if gap > cfg.surface_gap_tol:
            z_back = z_surf_raw(max(0.0, s_foot - 1.0))
            if z_back is not None and s_foot > 1e-6:
                k_end = (z_back - z_foot) / min(1.0, s_foot)
                if (
                    k_end <= 0.0
                ):  # the edge is not on a falling откос -- nothing to extend
                    k_end = None

        def z_surf(s: float) -> Optional[float]:
            if s > s_foot and k_end is not None:
                return z_foot - k_end * (s - s_foot)
            return z_surf_raw(s)

        # подошва = where the откос meets the natural ground: the surface edge, or on a clipped corridor
        # where the extended откос comes down to the ground (user 2026-11-16: just extend it and build)
        s_toe = s_foot
        if k_end is not None:
            s_c = bottom_exit(z_surf, z_ground, s_foot + cfg.max_reach)
            if s_c is not None and s_c > s_foot:
                s_toe = s_c
        # the apron always at the подошва (user 2026-11-16, CD_1С_014 thin fill): straight bottom with
        # connector_depth_toe perpendicular under the откос 1 m before the подошва, running to the
        # подошва itself (dug into the ground on thin fill)
        g = toe_line(bot[2], z_surf, s_toe, cfg.chamfer_len, cfg.connector_depth_toe)
        if g is not None and g <= 0.0:
            return None  # the bottom would run uphill: no connector / apron
        if g is not None:
            z_x = bot[2] - g * s_toe
            z_far = z_ground(s_toe + cfg.apron_len)
            far = pt(s_toe + cfg.apron_len, z_far if z_far is not None else z_x)
            return Killer(
                bot,
                pt(s_toe, z_x),
                far,
                has_connector=True,
                surface_gap=gap if k_end is not None else 0.0,
            )

    far = pt(s_foot + cfg.apron_len, z_foot)
    if s_foot <= 0.1:
        return Killer(bot, bot, far, has_connector=False)
    bend = None
    if getattr(cfg, "connector_bend_before_toe", False):

        def z_surf(s: float) -> Optional[float]:
            try:
                return float(
                    surface.FindElevationAtXY(bot[0] + fx * s, bot[1] + fy * s)
                )
            except Exception:
                return None

        b = bend_before_toe(
            z_surf, s_foot, z_foot, cfg.chamfer_len, cfg.connector_depth_toe
        )
        if b is not None and b[1] < bot[2]:
            bend = pt(b[0], b[1])
    return Killer(bot, pt(s_foot, z_foot), far, has_connector=True, bend=bend)


def build_killer(
    surface: Any,
    cx: float,
    cy: float,
    top: tuple[float, float, float],
    bot: tuple[float, float, float],
    depth: float,
    cfg: Any,
) -> Optional[Killer]:
    """Build the гаситель apron + connector at the foot of the откос насыпи.

    Geometry is solved in the (s, Z) profile along the ditch line, s measured
    from the axis toward the fill (низовой) end:
      - подошва = surface edge on the fill side (s_foot, z_foot); apron sits at
        z_foot − depth, horizontal, centred on s_foot (± cfg.killer_half);
      - connector runs from the trasse-side apron end up the откос (its slope =
        бровка→подошва) and meets the extended ditch line (through top & bot) at
        connector_top — the new ditch end.
    When the fill side has no real откос (подошва sits right at the бровка, e.g.
    1e #11 where the surface edge coincides with the бровка), g_scarp is
    ill-defined and the connector intersection runs far away; the connector is
    then dropped and the main ditch joins the apron directly (has_connector False),
    provided the straight ditch→apron run still drains at ≤ slope_max.
    Returns None when the fill side has no откос beyond the бровка (e.g. the axis
    is off-surface, or подошва ≤ бровка), so the caller keeps the plain ditch.
    """
    fdx, fdy = bot[0] - cx, bot[1] - cy
    d = math.hypot(fdx, fdy)
    if d < 1e-6:
        return None
    fdx, fdy = fdx / d, fdy / d

    foot = _surface_foot(surface, cx, cy, fdx, fdy, cfg.sample_step, cfg.max_reach)
    if foot is None:
        return None
    s_foot, z_foot = foot  # подошва: on the SURFACE (apron is not buried)

    # бровка насыпи distance + its SURFACE elevation (bot is buried by depth)
    s_br = (bot[0] - cx) * fdx + (bot[1] - cy) * fdy
    z_br_surf = bot[2] + depth
    if s_foot - s_br < 1e-6:
        return None  # подошва not beyond the бровка — no откос to lay on

    g_scarp = (z_foot - z_br_surf) / (s_foot - s_br)  # откос slope, dZ/ds (negative)

    half = cfg.killer_half
    s_near = s_foot - half

    def pt(s: float, z: float) -> tuple[float, float, float]:
        return (cx + fdx * s, cy + fdy * s, z)

    near = pt(s_near, z_foot)
    far = pt(s_foot + half, z_foot)

    # ditch line (buried, extended) through top & bot in the same profile
    s_top = (top[0] - cx) * fdx + (top[1] - cy) * fdy
    z_top = top[2]
    if abs(s_br - s_top) < 1e-6:
        return None
    g_ditch = (bot[2] - z_top) / (s_br - s_top)

    # connector through the trasse-side apron end (on the surface) up the откос
    inter = line_intersect_s(s_top, z_top, g_ditch, s_near, z_foot, g_scarp)
    if inter is not None:
        s_int, z_int = inter
        # The connector must land on the откос — between the ditch start (s_top)
        # and the подошва (s_foot). On a real откос it does; on a degenerate fill
        # side g_scarp is ill-defined and the intersection runs far away, so reject
        # it and connect the ditch straight to the apron instead.
        if s_top <= s_int <= s_foot:
            return Killer(pt(s_int, z_int), near, far, has_connector=True)

    # No usable connector: join the main ditch directly to the apron (no posrednik),
    # but only when that straight run still drains at an acceptable grade.
    ds2d = math.hypot(near[0] - top[0], near[1] - top[1])
    direct_slope = (top[2] - z_foot) / ds2d if ds2d > 1e-6 else 0.0
    if 0.0 < direct_slope <= cfg.slope_max:
        return Killer(near, near, far, has_connector=False)
    return None
