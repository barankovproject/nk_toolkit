"""Pure geometry of the cross-ditch profile line (no Civil 3D imports -> testable offline).

The line follows the ditch in plan: main ditch_04 line + connector + apron end, extended `extend` m past
both ends along the end segments; collinear vertices dropped (the alignment gets one tangent per bend).
Stations = plan distance along it from 0 (the alignment is built from this polyline, tangents only).
"""

from __future__ import annotations

import math
from typing import Optional

P2 = tuple[float, float]
P3 = tuple[float, float, float]


def section_line(
    chain: list[P3], extend: float, min_turn_deg: float = 0.05
) -> list[P2]:
    """Plan polyline through `chain` (ditch -> connector -> apron points), extended at both ends."""
    pts: list[P2] = []
    for p in chain:
        if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-3:
            pts.append((p[0], p[1]))
    if len(pts) < 2:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = out[-1], pts[i], pts[i + 1]
        h1 = math.atan2(b[1] - a[1], b[0] - a[0])
        h2 = math.atan2(c[1] - b[1], c[0] - b[0])
        turn = abs((h2 - h1 + math.pi) % (2.0 * math.pi) - math.pi)
        if math.degrees(turn) >= min_turn_deg:
            out.append(b)
    out.append(pts[-1])
    (x0, y0), (x1, y1) = out[0], out[1]
    d = math.hypot(x1 - x0, y1 - y0)
    out[0] = (x0 - (x1 - x0) / d * extend, y0 - (y1 - y0) / d * extend)
    (xa, ya), (xb, yb) = out[-2], out[-1]
    d = math.hypot(xb - xa, yb - ya)
    out[-1] = (xb + (xb - xa) / d * extend, yb + (yb - ya) / d * extend)
    return out


def station_of(line: list[P2], x: float, y: float) -> tuple[float, float]:
    """(station, distance off the line) of the plan point's nearest foot on the polyline."""
    best = (0.0, math.inf)
    run = 0.0
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        if seg <= 1e-12:
            continue
        t = max(0.0, min(seg, ((x - ax) * dx + (y - ay) * dy) / seg))
        fx, fy = ax + dx / seg * t, ay + dy / seg * t
        off = math.hypot(x - fx, y - fy)
        if off < best[1]:
            best = (run + t, off)
        run += seg
    return best


def chamfer_start(conn: list[P3], along: float) -> Optional[P3]:
    """Point B on the connector `along` m along the slope before its end (the exit): plan distance
    along / hypot(1, g), g = the connector's overall fall per plan m -- the same B ditch_09 cuts the top
    from. None for a connector shorter than that."""
    run = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(conn, conn[1:]))
    if run <= 1e-6:
        return None
    g = (conn[0][2] - conn[-1][2]) / run
    d = along / math.hypot(1.0, g)
    if d >= run:
        return None
    target = run - d
    acc = 0.0
    for a, b in zip(conn, conn[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + seg >= target - 1e-12 and seg > 1e-12:
            f = (target - acc) / seg
            return (
                a[0] + (b[0] - a[0]) * f,
                a[1] + (b[1] - a[1]) * f,
                a[2] + (b[2] - a[2]) * f,
            )
        acc += seg
    return None


def ditch_issues(
    z_bottom_end: float,
    apron_z0: Optional[float],
    apron_z_far: Optional[float],
    tol: float,
    surface_short: bool = False,
    expect_apron: bool = True,
) -> list[str]:
    """Problem codes for one ditch (user 2026-11-16: mark them in red): 'no_apron' (no apron line /
    geometry); 'apron_above' (the apron start is above the ditch bottom end by > tol -- water can't get
    in); 'apron_rises' (the apron's far top is above its start by > tol -- ground rises past the подошва);
    'surface_short' (the connector ends past the trasse surface edge: the corridor model stops above the
    natural ground and the откос was extended). expect_apron False (no connector: ditch_04 found no
    откос насыпи, cut on both sides) -> a missing apron is not a problem."""
    out = ["surface_short"] if surface_short else []
    if apron_z0 is None:
        return out + (["no_apron"] if expect_apron else [])
    if apron_z0 - z_bottom_end > tol:
        out.append("apron_above")
    if apron_z_far is not None and apron_z_far - apron_z0 > tol:
        out.append("apron_rises")
    return out


def pk_label(station: float, prefix: str) -> str:
    """Russian picket notation: 380.0 -> '<prefix>3+80.00' (100 m pickets, the plus part 2 decimals)."""
    cm = int(round(station * 100.0))
    pk, rest = divmod(cm, 10000)
    return f"{prefix}{pk}+{rest / 100.0:05.2f}"


def label_place(
    x0: float, y0: float, x1: float, y1: float, offset: float
) -> tuple[float, float, float]:
    """(x, y, rotation rad) of a plan label at the line start (x0, y0) along the first segment toward
    (x1, y1): rotation folded into (-90°, 90°] so the text is never upside down; the insertion point is
    shifted `offset` to the text's left (above the line in the text's own frame)."""
    rot = math.atan2(y1 - y0, x1 - x0)
    if rot > math.pi / 2.0 + 1e-9:
        rot -= math.pi
    elif rot <= -math.pi / 2.0 + 1e-9:
        rot += math.pi
    return x0 - math.sin(rot) * offset, y0 + math.cos(rot) * offset, rot


def line_length(line: list[P2]) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:]))


def apron_polygon(
    sta0: float,
    z_toe: float,
    s_bl: float,
    s_br: float,
    depth: float,
    s_q: float,
    z_q: float,
    d0: float = 0.0,
) -> list[tuple[float, float]]:
    """Closed (station, elevation) outline of the apron section (trench_math.apron_section frame shifted
    to the подошва station sta0 and elevation z_toe): подошва -> [ditch bottom d0 under it] -> bottom
    start -> bottom end -> far top -> back. First point = the apron start, [-2] = the far top."""
    near = [(sta0, z_toe)] + ([(sta0, z_toe - d0)] if d0 > 1e-3 else [])
    return near + [
        (sta0 + s_bl, z_toe - depth),
        (sta0 + s_br, z_toe - depth),
        (sta0 + s_q, z_toe + z_q),
        (sta0, z_toe),
    ]
