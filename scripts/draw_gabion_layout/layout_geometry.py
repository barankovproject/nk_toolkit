"""Pure geometry of the gabion plan footprint from a canal's section_points (no Autodesk imports).

section_points: {station_str: [9 points [x, y, z]]}; outer gabion shell = idx 5 P4, 6 P5, 7 P6, 8 P7
(see projects/arhyz_s2/references/section_points.md).
"""

from __future__ import annotations

from typing import Any

BLOCK_PREFIX = "GABION_LAYOUT"
P4, P5, P6, P7 = 5, 6, 7, 8
SHELL_IDX = (P7, P6, P5, P4)  # outer shell order across a section

Pt2 = tuple[float, float]
Pt3 = tuple[float, float, float]


def block_name(canal: str) -> str:
    return f"{BLOCK_PREFIX}_{canal.strip().replace(' ', '_')}"


def _stations(section_pts: dict[str, list[list[Any]]]) -> list[str]:
    return sorted(section_pts, key=float)


def _xyz(p: list[Any]) -> Pt3:
    return (float(p[0]), float(p[1]), float(p[2]))


def outline_ring(section_pts: dict[str, list[list[Any]]]) -> list[Pt2]:
    """Closed plan outline of the gabion: P7 along the canal, then P4 back. Empty with fewer than 2 stations."""
    st = _stations(section_pts)
    if len(st) < 2:
        return []
    left = [_xyz(section_pts[s][P7])[:2] for s in st]
    right = [_xyz(section_pts[s][P4])[:2] for s in reversed(st)]
    return left + right


def shell_rails(section_pts: dict[str, list[list[Any]]]) -> list[list[Pt3]]:
    """One 3D polyline per outer shell point (P7, P6, P5, P4) along the canal."""
    st = _stations(section_pts)
    if len(st) < 2:
        return []
    return [[_xyz(section_pts[s][idx]) for s in st] for idx in SHELL_IDX]


def end_sections(section_pts: dict[str, list[list[Any]]]) -> list[list[Pt3]]:
    """P7-P6-P5-P4 cross-sections at the first and the last station."""
    st = _stations(section_pts)
    if len(st) < 2:
        return []
    return [[_xyz(section_pts[s][idx]) for idx in SHELL_IDX] for s in (st[0], st[-1])]
