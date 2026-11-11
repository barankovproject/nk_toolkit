from __future__ import annotations

import datetime
import glob
import os
import traceback
from typing import Any, Optional

import System
from Autodesk.AutoCAD.ApplicationServices import Application
from Autodesk.AutoCAD.DatabaseServices import (
    OpenMode,
    Poly3dType,
    Polyline3d,
    PolylineVertex3d,
)
from Autodesk.AutoCAD.Geometry import Point3d, Point3dCollection

from ditch_core.config import (
    CONFIG,
    CROSS_DITCH_LAYER,
    layer_for_trasse,
    trasse_for_layer,
)
from ditch_core.selection import find_alignment_and_surface

from .config import TRENCH
from .layers import ensure_filter, ensure_layer, ensure_layers
from .trench_math import (
    AxisPath,
    bottom_start,
    daylight_offset,
    fit_cut_slope,
    sample_params,
)

_ANY_ERROR = (Exception, System.Exception)
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
_LOG_PREFIX = "draw_cross_trench"
# Own prefix, never inf_md_ditch_*: trasse_for_layer would read such a layer as a cross-ditch
# trasse and the volume refresh / reports would pick the trench lines up.
_PREFIX = "inf_mdt_"
_AXIS, _BOTTOM, _TOP = "inf_mdt_axis", "inf_mdt_bottom", "inf_mdt_top"

P3 = tuple[float, float, float]


def _trim_logs(keep: int = 10) -> None:
    for f in sorted(glob.glob(os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_*.log")))[:-keep]:
        try:
            os.remove(f)
        except OSError:
            pass


class CrossTrenchDrawer:
    """Arhyz cross-ditch trench (stage 1, выемка): bottom edges, бровки and the chamfered start tip as
    3D polylines around every ditch_04 cross-ditch line. Rerun purges inf_mdt_* and redraws all."""

    def __init__(self) -> None:
        os.makedirs(_LOG_DIR, exist_ok=True)
        _trim_logs()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_path = os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_{ts}.log")

    def _log(self, msg: str, level: str = "INFO") -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [{level}] {msg}\n")

    def run(self) -> Any:
        log = self._log
        log("=== SCRIPT STARTED ===")
        log(
            f"params: bottom_w={TRENCH.bottom_w} m={TRENCH.m} sample_step={TRENCH.sample_step} "
            f"w_max={TRENCH.w_max} scan={TRENCH.scan}; ditch_core depth={CONFIG.ditch_depth} "
            f"surface='{CONFIG.surface_name}'"
        )
        errors: list[str] = []
        drawn = 0
        try:
            doc = Application.DocumentManager.MdiActiveDocument
            db = doc.Database
            lock = doc.LockDocument()
            try:
                tx = db.TransactionManager.StartTransaction()
                try:
                    ensure_layers(db, tx)
                    _, surface = find_alignment_and_surface(
                        tx, CONFIG.alignment_name, CONFIG.surface_name
                    )
                    log(f"surface '{surface.Name}'")
                    ms = tx.GetObject(db.CurrentSpaceId, OpenMode.ForWrite)

                    purged = 0
                    ditches: list[tuple[str, list[P3]]] = []
                    for oid in ms:
                        ent = tx.GetObject(oid, OpenMode.ForRead)
                        layer = ent.Layer
                        if layer.startswith(_PREFIX):
                            ent.UpgradeOpen()
                            ent.Erase()
                            purged += 1
                            continue
                        if not isinstance(ent, Polyline3d):
                            continue
                        trasse = trasse_for_layer(layer, CROSS_DITCH_LAYER)
                        if trasse is None:
                            continue
                        pts = [
                            (v.Position.X, v.Position.Y, v.Position.Z)
                            for v in (
                                tx.GetObject(vid, OpenMode.ForRead) for vid in ent
                            )
                            if isinstance(v, PolylineVertex3d)
                        ]
                        if len(pts) >= 2:
                            ditches.append((trasse, pts))
                    log(
                        f"purged {purged} previous trench entities; {len(ditches)} ditch line(s) found"
                    )

                    for i, (trasse, pts) in enumerate(ditches, 1):
                        try:
                            if self._draw_one(i, trasse, pts, surface, ms, db, tx):
                                drawn += 1
                        except _ANY_ERROR as e:
                            errors.append(f"ditch {i}: {e}")
                            log(f"  ditch {i} ({trasse}): ERROR {e}", "ERROR")
                    tx.Commit()
                except Exception:
                    tx.Abort()
                    raise
                finally:
                    tx.Dispose()
                try:
                    log(f"layer filter '{ensure_filter(db)}' ensured")
                except _ANY_ERROR as e:
                    log(f"layer filter warning: {e}", "WARN")
            finally:
                lock.Dispose()
        except _ANY_ERROR as ex:
            errors.insert(0, f"ERROR: {ex}")
            log(f"ERROR: {ex}", "CRITICAL")
            log(traceback.format_exc(), "CRITICAL")
        log(f"=== DONE: drawn={drawn}, errors={len(errors)} ===")
        return drawn if not errors else errors

    def _draw_one(
        self,
        i: int,
        trasse: str,
        pts: list[P3],
        surface: Any,
        ms: Any,
        db: Any,
        tx: Any,
    ) -> bool:
        log = self._log
        path = AxisPath(pts)
        if path.length < 0.1:
            log(f"  ditch {i} ({trasse}): length {path.length:.3f} -- skipped", "WARN")
            return False
        half_b, m = TRENCH.bottom_w / 2.0, TRENCH.m

        def elev(x: float, y: float) -> Optional[float]:
            try:
                return float(surface.FindElevationAtXY(x, y))
            except _ANY_ERROR:
                return None

        # axis coordinate t: 0 = ditch_04 start, + into the trasse; t < 0 extrapolates the first segment
        x0, y0, z0, ux0, uy0 = path.at(0.0)
        probe = min(1.0, path.length)
        g0 = (z0 - path.at(probe)[2]) / probe  # bottom fall per m along +t

        def axis(t: float) -> tuple[float, float, float, float, float]:
            if t >= 0.0:
                return path.at(t)
            return x0 + ux0 * t, y0 + uy0 * t, z0 - g0 * t, ux0, uy0

        # start end: the trasse cut slope behind the start, extended down to the bottom
        prof = [
            (d, elev(x0 - ux0 * d, y0 - uy0 * d))
            for d in sample_params(CONFIG.cut_probe, CONFIG.cut_step)
        ]
        cut = fit_cut_slope(prof, CONFIG.scarp_min_slope, CONFIG.cut_fit_len)
        if cut is not None:
            d_toe, zp0, k = cut
            t0 = bottom_start(zp0, k, z0, g0)
            t0 = max(-CONFIG.cut_probe, min(path.length - TRENCH.sample_step, t0))
            t_top = min(-d_toe, t0)  # top outline closes across the toe line
            start_note = f"cut slope 1:{1.0 / k:.2f} toe {d_toe:.2f} back, bottom starts at t={t0:+.2f}"
        else:
            t0 = t_top = 0.0
            start_note = (
                "no cut slope behind the start -- square end at the ditch_04 start"
            )

        left: list[P3] = []
        right: list[P3] = []
        widths: list[float] = []
        bad: dict[str, int] = {}
        for s in sample_params(path.length - t_top, TRENCH.sample_step):
            x, y, z, ux, uy = axis(t_top + s)
            nx, ny = -uy, ux
            for side, out in ((1.0, left), (-1.0, right)):
                w, st = daylight_offset(
                    z,
                    half_b,
                    m,
                    lambda w, side=side: elev(x + side * nx * w, y + side * ny * w),
                    TRENCH.w_max,
                    TRENCH.scan,
                )
                if st != "ok":
                    bad[st] = bad.get(st, 0) + 1
                px, py = x + side * nx * w, y + side * ny * w
                out.append(
                    (px, py, elev(px, py) if st == "ok" else z + (w - half_b) / m)
                )
                widths.append(w)

        xs, ys, zs, uxs, uys = axis(t0)
        nxs, nys = -uys, uxs
        x1, y1, z1, ux1, uy1 = path.at(path.length)
        nx1, ny1 = -uy1, ux1

        top_layer = self._layer(_TOP, trasse, db, tx)
        bot_layer = self._layer(_BOTTOM, trasse, db, tx)
        axis_layer = self._layer(_AXIS, trasse, db, tx)
        # бровки: right top edge (end -> toe) -> across the toe line -> left top edge (toe -> end)
        self._pl(list(reversed(right)) + left, top_layer, ms, tx)
        b_l0 = (xs + nxs * half_b, ys + nys * half_b, zs)
        b_r0 = (xs - nxs * half_b, ys - nys * half_b, zs)
        b_l1 = (x1 + nx1 * half_b, y1 + ny1 * half_b, z1)
        b_r1 = (x1 - nx1 * half_b, y1 - ny1 * half_b, z1)
        self._pl([b_r1, b_r0, b_l0, b_l1], bot_layer, ms, tx)
        if t0 > t_top + 1e-3:
            # end face edges: bottom corners up the extended cut slope to the toe-line corners
            self._pl([b_l0, left[0]], bot_layer, ms, tx)
            self._pl([b_r0, right[0]], bot_layer, ms, tx)
        axis_pts = [(xs, ys, zs)] + [p for p, c in zip(path.pts, path.cum) if c > t0]
        self._pl(axis_pts, axis_layer, ms, tx)

        dep1 = elev(x1, y1)
        log(
            f"  ditch {i} ({trasse}): L={path.length:.2f} {start_note}; depth end="
            f"{(dep1 - z1) if dep1 is not None else float('nan'):.2f} "
            f"half-top min={min(widths):.2f} max={max(widths):.2f} "
            f"samples={len(left)}" + (f" not-ok={bad}" if bad else "")
        )
        return True

    def _layer(self, base: str, trasse: str, db: Any, tx: Any) -> str:
        name = layer_for_trasse(base, trasse)
        ensure_layer(db, tx, name, base)
        return name

    def _pl(self, pts: list[P3], layer: str, ms: Any, tx: Any) -> Any:
        coll = Point3dCollection()
        for p in pts:
            coll.Add(Point3d(*p))
        pl = Polyline3d(Poly3dType.SimplePoly, coll, False)
        pl.Layer = layer
        ms.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)
        return pl
