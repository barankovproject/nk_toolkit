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
    Hatch,
    HatchLoopTypes,
    HatchPatternType,
    HatchStyle,
    ObjectIdCollection,
    OpenMode,
    Poly3dType,
    Polyline,
    Polyline3d,
    PolylineVertex3d,
    Solid3d,
)
from Autodesk.AutoCAD.Geometry import (
    Matrix3d,
    Plane,
    Point2d,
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
from ditch_core.selection import find_alignment_and_surface, find_surface

from .apron import apron_geometry
from .config import TRENCH
from .layers import ensure_filter, ensure_layer, ensure_layers
from .quantities import (
    csv_text,
    ditch_items,
    integrate,
    lining_extra_gsi,
    section_props,
    totals_table,
)
from .trench_math import (
    AxisPath,
    apron_planes,
    bottom_start,
    connector_half_bottom,
    hachures,
    daylight_offset,
    fit_cut_slope,
    lining_outline,
    TYPE_GSI,
    lining_type,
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
_LINING = {
    1: "inf_mdt_lining_t1",
    2: "inf_mdt_lining_t2",
}  # Энкамат / ГСИ-М outline + hatch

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
    for pattern in (f"{_LOG_PREFIX}_*.log", "cross_volumes_*.csv"):
        for f in sorted(glob.glob(os.path.join(_LOG_DIR, pattern)))[:-keep]:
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
                    # natural ground for the apron past the connector exit (corridor surface ends at the
                    # подошва); not found -> the trasse surface
                    self._ground = find_surface(tx, CONFIG.ground_surface_name)
                    log(
                        f"ground surface: "
                        f"{repr(self._ground.Name) if self._ground is not None else 'NOT FOUND -- trasse surface used'}"
                    )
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

                    self._qrows: list[tuple[str, dict[str, float]]] = []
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
                self._write_volumes()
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
        # left normal per section (index = left / right index)
        normals: list[tuple[float, float]] = []
        # quantity samples: (s plan along the axis, z bottom, area, perimeter, section index)
        qs: list[tuple[float, float, float, float, int]] = []
        bad: dict[str, int] = {}

        def section(
            x: float,
            y: float,
            z: float,
            ux: float,
            uy: float,
            hb: float,
            cap: Optional[float] = None,
            s_q: Optional[float] = None,
        ) -> None:
            """One cross-section: bottom (z, half width hb) -> both бровки + both bottom edges. `cap` = the
            cut-down top level over the last chamfer_len m of the connector (the ground is lowered to it).
            s_q = plan distance along the whole axis -> the section goes into the quantities (qs)."""
            nx, ny = -uy, ux
            normals.append((nx, ny))

            def top(px: float, py: float) -> Optional[float]:
                e = elev(px, py)
                if cap is None:
                    return e
                return cap if e is None else min(e, cap)

            for side, out, b_out in ((1.0, left, b_left), (-1.0, right, b_right)):
                w, st = daylight_offset(
                    z,
                    hb,
                    m,
                    lambda w, side=side: top(x + side * nx * w, y + side * ny * w),
                    TRENCH.w_max,
                    TRENCH.scan,
                )
                if st != "ok":
                    bad[st] = bad.get(st, 0) + 1
                px, py = x + side * nx * w, y + side * ny * w
                out.append((px, py, top(px, py) if st == "ok" else z + (w - hb) / m))
                b_out.append((x + side * nx * hb, y + side * ny * hb, z))
                widths.append(w)
            if s_q is not None:
                a_, p_ = section_props((x, y, z), (nx, ny), hb, left[-1], right[-1])
                qs.append((s_q, z, a_, p_, len(normals) - 1))

        # main ditch (in the trasse): bottom = the ditch_04 line; samples before t0 (between the toe and the
        # bottom start) use the extended line -- only their бровки are kept, the bottom starts at t0
        stations = [
            t_top + s for s in sample_params(path.length - t_top, TRENCH.sample_step)
        ]
        for t in stations:
            # before the bottom start (the end face on the cut-slope extension) no full section -> not counted
            section(*axis(t), half_b, None, t if t >= t0 - 1e-9 else None)
        xs, ys, zs, uxs, uys = axis(t0)
        n_pre = sum(1 for t in stations if t < t0 - 1e-9)
        if n_pre:
            nxs, nys = -uys, uxs
            b_left[:n_pre] = [(xs + nxs * half_b, ys + nys * half_b, zs)]
            b_right[:n_pre] = [(xs - nxs * half_b, ys - nys * half_b, zs)]
        x1, y1, z1, _, _ = path.at(path.length)
        dep1 = elev(x1, y1)
        d_join = (dep1 - z1) if dep1 is not None else CONFIG.ditch_depth

        # connector down the fill slope: bottom = the ditch_04 connector line itself (user 2026-11-16: the
        # ditch, not its excavation -- from the main ditch bottom at the бровка насыпи to the ground at the
        # подошва); bottom width bottom_w -> bottom_w_end, then over the last apron_transition m -> apron_w_near
        conn_note = "no connector"
        if conn is not None:
            cpath = AxisPath(conn)
            # chamfer (user 2026-11-16): over the last chamfer_len m along the slope before the connector end
            # (where its bottom meets the natural ground) the top is cut down linearly from the slope surface
            # on the axis to that end point
            g_c = (conn[0][2] - conn[-1][2]) / cpath.length if cpath.length > 0 else 0.0
            ch_plan = min(cpath.length, CONFIG.chamfer_len / math.hypot(1.0, g_c))
            s_b = cpath.length - ch_plan
            xb_, yb_, zb_line, _, _ = cpath.at(s_b)
            # past the trasse surface edge (clipped corridor, killer.build_killer_fall extended the откос):
            # the top = the extended slope, connector_depth_toe perpendicular above the bottom
            v_ext = CONFIG.connector_depth_toe * math.hypot(1.0, g_c)
            zb_top = elev(xb_, yb_)
            if zb_top is None:
                zb_top = zb_line + v_ext
            z_end = conn[-1][2]

            def cap_at(s: float) -> Optional[float]:
                if (
                    not CONFIG.connector_to_ground
                    or apron is None
                    or ch_plan <= 1e-6
                    or s < s_b - 1e-9
                ):
                    return None
                return zb_top + (z_end - zb_top) * (s - s_b) / ch_plan

            n_ext = 0
            for s in sample_params(cpath.length, TRENCH.sample_step)[1:]:
                x, y, z_line, ux, uy = cpath.at(s)
                hb = connector_half_bottom(
                    s,
                    cpath.length,
                    TRENCH.bottom_w,
                    TRENCH.bottom_w_end,
                    TRENCH.apron_w_near if apron is not None else TRENCH.bottom_w_end,
                    TRENCH.apron_transition if apron is not None else 0.0,
                )
                cap = cap_at(s)
                if CONFIG.connector_to_ground and elev(x, y) is None:
                    cap = z_line + v_ext if cap is None else min(cap, z_line + v_ext)
                    n_ext += 1
                section(x, y, z_line, ux, uy, hb, cap, path.length + s)
            if apron is not None:
                # last section = the apron's near top edge: the line ends on the ground, so бровка = bottom
                # corner (depth 0), the apron solid's near top corners
                for tops, bots in ((left, b_left), (right, b_right)):
                    tops[-1] = bots[-1]
            z_c1 = conn[-1][2]
            g1 = elev(conn[-1][0], conn[-1][1])
            conn_note = (
                f"connector L={cpath.length:.2f} = ditch_04 line, depth {d_join:.2f} -> "
                + (f"{zb_top - zb_line:.2f}" if apron is not None else "")
                + f" {ch_plan:.2f} plan m (chamfer_len along the slope) before the end"
                + (" = chamfer start" if CONFIG.connector_to_ground else "")
                + ", "
                + "surface over the end "
                + (f"{g1 - z_c1:.2f}" if g1 is not None else "off the trasse surface")
                + (
                    f"; {n_ext} section(s) past the trasse surface edge on the extended откос"
                    if n_ext
                    else ""
                )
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
        apron_g: Optional[dict[str, Any]] = None
        apron_vol = 0.0
        if apron is not None:
            apron_note, apron_g, apron_vol = self._draw_apron(
                apron, conn, self._layer(_APRON, trasse, db, tx), ms, tx, elev
            )

        # slope lining by type (connector length along the slope): plan outline + hatch from lining_back m
        # before the бровка насыпи to the подошва
        conn_l3 = (
            sum(math.dist(a, b) for a, b in zip(conn, conn[1:]))
            if conn is not None
            else None
        )
        ltype = lining_type(conn_l3, TRENCH.type_split_len)
        lining_note = "no connector -> no lining"
        if ltype:
            t_back = path.length - TRENCH.lining_back
            i0 = next(
                (k for k, t in enumerate(stations) if t >= t_back - 1e-9),
                len(stations) - 1,
            )
            outline = lining_outline(
                left, right, normals, i0, TRENCH.gsi_side if ltype == TYPE_GSI else 0.0
            )
            pattern, scale = TRENCH.lining_hatch[ltype]
            self._hatch(
                outline,
                self._layer(_LINING[ltype], trasse, db, tx),
                pattern,
                scale,
                ms,
                tx,
            )
            lining_note = (
                f"type {ltype} (connector {conn_l3:.2f} m along the slope, split "
                f"{TRENCH.type_split_len}): lining from t={stations[i0]:.2f} (back {path.length - stations[i0]:.2f})"
            )

        # quantities (user 2026-11-16): the trench by its sections, the lining from i0 on, the apron solid
        ditch_vol, ditch_area, _ = integrate([q[:4] for q in qs])
        lining_area = 0.0
        trench_len = 0.0
        if ltype:
            _, lining_area, l_len3 = integrate([q[:4] for q in qs if q[4] >= i0])
            side = TRENCH.gsi_side if ltype == TYPE_GSI else 0.0
            trench_len = (
                math.hypot(left[i0][0] - right[i0][0], left[i0][1] - right[i0][1])
                + 2.0 * side
            )
            if ltype == TYPE_GSI:
                lining_area += lining_extra_gsi(
                    l_len3,
                    side,
                    (apron_g["s_bl"], apron_g["depth"]) if apron_g else None,
                    TRENCH.apron_gsi_tail,
                    TRENCH.apron_w_near,
                )
        items = ditch_items(
            ditch_vol, ditch_area, ltype, lining_area, apron_vol, trench_len, TRENCH
        )
        self._qrows.append((trasse, items))
        quant_note = (
            f"quantities: trench {ditch_vol:.2f} m3 / {ditch_area:.2f} m2, apron {apron_vol:.2f} m3, "
            f"lining type {ltype} {lining_area:.2f} m2"
        )

        log(
            f"  ditch {i} ({trasse}): L={path.length:.2f} {start_note}; depth at the бровка насыпи "
            f"{d_join:.2f}; {conn_note}; {apron_note}; {lining_note}; {quant_note}; {n_ticks} hachures; half-top min={min(widths):.2f} "
            f"max={max(widths):.2f} samples={len(left)}"
            + (f" not-ok={bad}" if bad else "")
        )
        return True

    def _write_volumes(self) -> None:
        """The quantity ведомость: totals per trasse -> logs/cross_volumes_<ts>.csv (Excel, ';', decimal
        comma) + the same table in the log."""
        rows = getattr(self, "_qrows", [])
        if not rows:
            self._log("no ditches -> no volumes", "WARN")
            return
        table = totals_table(rows, TRENCH.quant_items)
        name = os.path.basename(self._log_path)
        path = os.path.join(
            _LOG_DIR, name.replace(_LOG_PREFIX, "cross_volumes").replace(".log", ".csv")
        )
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                f.write(csv_text(table))
            self._log(f"volumes ({len(rows)} ditch(es)) -> {path}")
        except OSError as e:
            self._log(f"volumes CSV not written: {e}", "ERROR")
        for r in table:
            self._log("  " + " | ".join(str(v) for v in r)[:200])

    def _draw_apron(
        self,
        apron: list[P3],
        conn: Optional[list[P3]],
        layer: str,
        ms: Any,
        tx: Any,
        elev_trasse: Any,
    ) -> tuple[str, Optional[dict[str, Any]], float]:
        """End apron (щебень гаситель) as a Solid3d from apron[0] (where the connector bottom meets the
        ground) along the fall (apron[0] -> apron[-1] in plan): a box sliced by the 6 half-spaces of
        trench_math.apron_planes. Ground past it = the natural ground surface (trasse surface if absent).
        Returns (log note, the apron geometry dict, the solid volume m3)."""
        ground = getattr(self, "_ground", None)
        if not CONFIG.connector_to_ground:
            # old variant: apron from the подошва on the trasse surface, front face = fill slope fitted
            # behind it
            g = apron_geometry(apron, elev_trasse)
        else:

            def elev_ground(x: float, y: float) -> Optional[float]:
                if ground is None:
                    return elev_trasse(x, y)
                try:
                    return float(ground.FindElevationAtXY(x, y))
                except _ANY_ERROR:
                    return None

            g = apron_geometry(apron, elev_ground, conn)
        if g is None:
            return "apron line degenerate -- skipped", None, 0.0
        z_toe = g["origin"][2]
        fill_m, depth = g["fill_m"], g["depth"]
        s_br, s_q, z_q = g["s_br"], g["s_q"], g["z_q"]
        planes, corners = apron_planes(
            g["origin"],
            g["u"],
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
        try:
            vol = float(sol.MassProperties.Volume)
        except _ANY_ERROR:
            vol = 0.0
        return (
            (
                f"apron solid fill 1:{fill_m:.2f}"
                + ("" if g["fitted"] else " (fallback)")
                + f" L={s_q:.2f} far depth {z_q + depth:.2f} V={vol:.3f}"
            ),
            g,
            vol,
        )

    def _hatch(
        self,
        outline: list[tuple[float, float]],
        layer: str,
        pattern: str,
        scale: float,
        ms: Any,
        tx: Any,
    ) -> None:
        """Closed plan outline (LWPolyline, elevation 0) + associative hatch inside it, both on `layer`."""
        pl = Polyline()
        for k, (x, y) in enumerate(outline):
            pl.AddVertexAt(k, Point2d(x, y), 0.0, 0.0, 0.0)
        pl.Closed = True
        pl.Layer = layer
        ms.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)
        ids = ObjectIdCollection()
        ids.Add(pl.ObjectId)
        h = Hatch()
        h.SetDatabaseDefaults()
        h.PatternScale = scale
        h.SetHatchPattern(HatchPatternType.PreDefined, pattern)
        h.HatchStyle = HatchStyle.Normal
        h.Layer = layer
        ms.AppendEntity(h)
        tx.AddNewlyCreatedDBObject(h, True)
        h.Associative = True
        h.AppendLoop(HatchLoopTypes.Outermost, ids)
        h.EvaluateHatch(True)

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
