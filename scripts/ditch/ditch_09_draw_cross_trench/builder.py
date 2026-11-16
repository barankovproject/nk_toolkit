from __future__ import annotations

import datetime
import glob
import math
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
    Solid3d,
)
from Autodesk.AutoCAD.Geometry import (
    Matrix3d,
    Plane,
    Point3d,
    Point3dCollection,
    Vector3d,
)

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
    apron_planes,
    apron_section,
    bottom_start,
    connector_section,
    hachures,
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
_APRON = "inf_mdt_apron"
_HATCH = "inf_mdt_hatch"

P3 = tuple[float, float, float]
# ditch_04 sources: main ditch, connector down the fill slope, apron at its foot (same trasse suffix)
_CONNECTOR, _KILLER = "inf_md_connector", "inf_md_killer"
_SOURCES = (CROSS_DITCH_LAYER, _CONNECTOR, _KILLER)
_JOIN_TOL = 0.05  # m, a connector / apron belongs to the ditch whose end it starts at


def _starting_at(lines: list[list[P3]], p: P3) -> Optional[list[P3]]:
    """The line whose first vertex is within _JOIN_TOL of p (plan), else None."""
    for pts in lines:
        if math.hypot(pts[0][0] - p[0], pts[0][1] - p[1]) <= _JOIN_TOL:
            return pts
    return None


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
                    found: dict[str, list[tuple[str, list[P3]]]] = {
                        b: [] for b in _SOURCES
                    }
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
                        for base in _SOURCES:
                            trasse = trasse_for_layer(layer, base)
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
                                found[base].append((trasse, pts))
                            break
                    ditches = found[CROSS_DITCH_LAYER]
                    connectors = [p for _, p in found[_CONNECTOR]]
                    aprons = [p for _, p in found[_KILLER]]
                    log(
                        f"purged {purged} previous trench entities; {len(ditches)} ditch line(s), "
                        f"{len(connectors)} connector(s), {len(aprons)} apron(s) found"
                    )

                    for i, (trasse, pts) in enumerate(ditches, 1):
                        try:
                            conn = _starting_at(connectors, pts[-1])
                            apron = _starting_at(
                                aprons, conn[-1] if conn is not None else pts[-1]
                            )
                            if self._draw_one(
                                i, trasse, pts, conn, apron, surface, ms, db, tx
                            ):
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
        conn: Optional[list[P3]],
        apron: Optional[list[P3]],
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
        b_left: list[P3] = []
        b_right: list[P3] = []
        widths: list[float] = []
        bad: dict[str, int] = {}

        def section(
            x: float, y: float, z: float, ux: float, uy: float, hb: float
        ) -> None:
            """One cross-section: bottom (z, half width hb) -> both бровки + both bottom edges."""
            nx, ny = -uy, ux
            for side, out, b_out in ((1.0, left, b_left), (-1.0, right, b_right)):
                w, st = daylight_offset(
                    z,
                    hb,
                    m,
                    lambda w, side=side: elev(x + side * nx * w, y + side * ny * w),
                    TRENCH.w_max,
                    TRENCH.scan,
                )
                if st != "ok":
                    bad[st] = bad.get(st, 0) + 1
                px, py = x + side * nx * w, y + side * ny * w
                out.append((px, py, elev(px, py) if st == "ok" else z + (w - hb) / m))
                b_out.append((x + side * nx * hb, y + side * ny * hb, z))
                widths.append(w)

        # main ditch (in the trasse): bottom = the ditch_04 line; samples before t0 (between the toe and the
        # bottom start) use the extended line -- only their бровки are kept, the bottom starts at t0
        stations = [
            t_top + s for s in sample_params(path.length - t_top, TRENCH.sample_step)
        ]
        for t in stations:
            section(*axis(t), half_b)
        xs, ys, zs, uxs, uys = axis(t0)
        n_pre = sum(1 for t in stations if t < t0 - 1e-9)
        if n_pre:
            nxs, nys = -uys, uxs
            b_left[:n_pre] = [(xs + nxs * half_b, ys + nys * half_b, zs)]
            b_right[:n_pre] = [(xs - nxs * half_b, ys - nys * half_b, zs)]
        x1, y1, z1, _, _ = path.at(path.length)
        dep1 = elev(x1, y1)
        d_join = (dep1 - z1) if dep1 is not None else CONFIG.ditch_depth

        # connector down the fill slope: bottom = slope surface - depth; depth d_join -> depth_end and
        # bottom -> bottom_w_end, then over the last apron_transition m before the подошва the bottom widens
        # to apron_w_near at apron_depth, meeting the apron (щебень) bottom at its near edge
        conn_note = "no connector"
        if conn is not None:
            cpath = AxisPath(conn)
            n_off = 0
            for s in sample_params(cpath.length, TRENCH.sample_step)[1:]:
                x, y, z_line, ux, uy = cpath.at(s)
                d, hb = connector_section(
                    s,
                    cpath.length,
                    d_join,
                    TRENCH.depth_end,
                    TRENCH.bottom_w,
                    TRENCH.bottom_w_end,
                    TRENCH.apron_w_near if apron is not None else TRENCH.bottom_w_end,
                    TRENCH.apron_transition if apron is not None else 0.0,
                    TRENCH.apron_depth,
                )
                zg = elev(x, y)
                if zg is None:
                    n_off += 1
                    zg = z_line  # the connector line ends on the подошва surface level
                section(x, y, zg - d, ux, uy, hb)
            if apron is not None:
                # last section = the apron's near edge: бровка on its ground corner, bottom edge on its
                # bottom corner (apron_depth under the подошва)
                z_ap = apron[0][2]
                for tops, bots in ((left, b_left), (right, b_right)):
                    cx_, cy_, _ = bots[-1]
                    cz = elev(cx_, cy_)
                    tops[-1] = (cx_, cy_, cz if cz is not None else z_ap)
                    bots[-1] = (cx_, cy_, z_ap - TRENCH.apron_depth)
            conn_note = (
                f"connector L={cpath.length:.2f} depth {d_join:.2f}->{TRENCH.depth_end}"
                + (
                    f" -> {TRENCH.apron_depth} under the apron"
                    if apron is not None
                    else ""
                )
                + (f" ({n_off} off-surface samples on the line)" if n_off else "")
            )

        top_layer = self._layer(_TOP, trasse, db, tx)
        bot_layer = self._layer(_BOTTOM, trasse, db, tx)
        axis_layer = self._layer(_AXIS, trasse, db, tx)
        # бровки: right top edge (end -> toe) -> across the toe line -> left top edge (toe -> end)
        self._pl(list(reversed(right)) + left, top_layer, ms, tx)
        # bottom edges joined across the bottom start
        self._pl(list(reversed(b_right)) + b_left, bot_layer, ms, tx)
        if t0 > t_top + 1e-3:
            # end face edges: bottom corners up the extended cut slope to the toe-line corners
            self._pl([b_left[0], left[0]], bot_layer, ms, tx)
            self._pl([b_right[0], right[0]], bot_layer, ms, tx)
        axis_pts = [(xs, ys, zs)] + [p for p, c in zip(path.pts, path.cum) if c > t0]
        self._pl(axis_pts, axis_layer, ms, tx)

        # бергштрихи on both side slopes (from the bottom start on; the toe -> t0 stretch is the end face)
        hatch_layer = self._layer(_HATCH, trasse, db, tx)
        n_ticks = 0
        for tops, bots in ((left, b_left), (right, b_right)):
            pairs = list(zip(tops[n_pre:], bots[1:] if n_pre else bots))
            for a, b in hachures(pairs, TRENCH.hatch_step, TRENCH.hatch_short):
                self._pl([a, b], hatch_layer, ms, tx)
                n_ticks += 1

        apron_note = "no apron"
        if apron is not None:
            apron_note = self._draw_apron(
                apron, elev, self._layer(_APRON, trasse, db, tx), ms, tx
            )

        log(
            f"  ditch {i} ({trasse}): L={path.length:.2f} {start_note}; depth at the бровка насыпи "
            f"{d_join:.2f}; {conn_note}; {apron_note}; {n_ticks} hachures; half-top min={min(widths):.2f} "
            f"max={max(widths):.2f} samples={len(left)}"
            + (f" not-ok={bad}" if bad else "")
        )
        return True

    def _draw_apron(
        self, apron: list[P3], elev: Any, layer: str, ms: Any, tx: Any
    ) -> str:
        """End apron (щебень гаситель) as a Solid3d from the подошва (apron[0]) along the fall
        (apron[0] -> apron[-1] in plan): a box sliced by the 6 half-spaces of trench_math.apron_planes."""
        (xa, ya, za), (xb, yb, _) = apron[0], apron[-1]
        length = math.hypot(xb - xa, yb - ya)
        if length <= 1e-6:
            return "apron line degenerate -- skipped"
        ux, uy = (xb - xa) / length, (yb - ya) / length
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
        _, s_br, s_q, z_q = apron_section(
            fill_m, depth, TRENCH.apron_bottom_len, TRENCH.apron_back_m, ground
        )
        planes, corners = apron_planes(
            (xa, ya, z_toe),
            (ux, uy),
            fill_m,
            depth,
            s_br,
            TRENCH.apron_back_m,
            s_q,
            z_q,
            TRENCH.apron_w_near,
            TRENCH.apron_w_far,
            TRENCH.apron_side_m,
        )
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        z_lo, z_hi = z_toe - depth - 1.0, z_toe + 1.0
        sol = Solid3d()
        sol.CreateBox(
            max(xs) - min(xs) + 2.0, max(ys) - min(ys) + 2.0, z_hi - z_lo
        )  # centred on the origin
        sol.TransformBy(
            Matrix3d.Displacement(
                Vector3d(
                    0.5 * (max(xs) + min(xs)),
                    0.5 * (max(ys) + min(ys)),
                    0.5 * (z_hi + z_lo),
                )
            )
        )
        # Slice(plane, True) keeps the POSITIVE-normal half and returns the other one
        try:
            for p, n in planes:
                rest = sol.Slice(Plane(Point3d(*p), Vector3d(*n)), True)
                if rest is not None:
                    rest.Dispose()
        except _ANY_ERROR:
            sol.Dispose()
            raise
        sol.Layer = layer
        ms.AppendEntity(sol)
        tx.AddNewlyCreatedDBObject(sol, True)
        return (
            f"apron solid fill 1:{fill_m:.2f}"
            + ("" if fit is not None else " (fallback)")
            + f" L={s_q:.2f} far depth {z_q + depth:.2f}"
        )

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
