"""Offline check of draw_gabion_layout/layout_geometry.py on real canals. Log: logs/check_gabion_layout.log"""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", ".."))  # scripts/
sys.path.insert(0, os.path.join(_HERE, "..", "..", "..", "common"))  # env for paths

from draw_gabion_layout.layout_geometry import (
    P4,
    P7,
    block_name,
    end_sections,
    outline_ring,
    shell_rails,
)
from paths import CANALS_DATA_DIR

CANALS = ("НК-5А-3", "НК-4А-6")
_LOG = os.path.join(_HERE, "logs", "check_gabion_layout.log")
FAILS: list[str] = []


def log(msg: str) -> None:
    print(msg)
    with open(_LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def check(name: str, ok: bool) -> None:
    log(f"[{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        FAILS.append(name)


def area(ring: list[tuple[float, float]]) -> float:
    return 0.5 * abs(
        sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))
    )


def main() -> int:
    os.makedirs(os.path.dirname(_LOG), exist_ok=True)
    open(_LOG, "w", encoding="utf-8").close()
    check("block name", block_name(" НК 5А-3 ") == "GABION_LAYOUT_НК_5А-3")
    check(
        "no stations -> nothing",
        outline_ring({}) == [] and shell_rails({}) == [] and end_sections({}) == [],
    )
    for canal in CANALS:
        with open(
            os.path.join(CANALS_DATA_DIR, f"{canal}.json"), encoding="utf-8"
        ) as f:
            sp = json.load(f)["section_points"]
        st = sorted(sp, key=float)
        ring = outline_ring(sp)
        # the outline the loose-entity version drew: P7 forward + P4 back
        old = [tuple(sp[s][P7][:2]) for s in st] + [
            tuple(sp[s][P4][:2]) for s in reversed(st)
        ]
        check(
            f"{canal}: outline = old P7/P4 outline ({len(ring)} vertices)", ring == old
        )
        check(
            f"{canal}: outline encloses an area ({area(ring):.1f} m2)", area(ring) > 1.0
        )
        rails = shell_rails(sp)
        check(
            f"{canal}: 4 rails of {len(st)} points",
            len(rails) == 4 and all(len(r) == len(st) for r in rails),
        )
        ends = end_sections(sp)
        check(
            f"{canal}: 2 end sections P7-P6-P5-P4",
            len(ends) == 2
            and ends[0][0] == rails[0][0]
            and ends[1][-1] == rails[-1][-1],
        )
    log(f"FAILS={len(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
