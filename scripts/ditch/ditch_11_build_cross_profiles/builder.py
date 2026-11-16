from __future__ import annotations

import datetime
import glob
import math
import os
import traceback
from typing import Any, Optional

import System
from System.Reflection import BindingFlags
from Autodesk.AutoCAD.ApplicationServices import Application
from Autodesk.AutoCAD.DatabaseServices import (
    DBDictionary,
    DBText,
    ObjectId,
    OpenMode,
    Polyline,
    Polyline3d,
    PolylineVertex3d,
)
from Autodesk.AutoCAD.EditorInput import PromptPointOptions, PromptStatus
from Autodesk.AutoCAD.Geometry import Matrix3d, Point2d, Point3d, Vector3d
from Autodesk.Civil.ApplicationServices import CivilApplication
from Autodesk.Civil.DatabaseServices import (
    Alignment,
    ElevationRangeType,
    PolylineOptions,
    Profile,
    ProfileView,
    TinSurface,
)

from civil.utils import find_best_match
from ditch_core.config import CONFIG, CROSS_DITCH_LAYER, trasse_for_layer
from ditch_09_draw_cross_trench.apron import apron_geometry
from ditch_10_report_connectors.builder import _index_station, _psd_id

from .config import PROFILE
from .layers import ensure_filter, ensure_layers
from .profile_math import (
    apron_polygon,
    chamfer_start,
    ditch_issues,
    label_place,
    line_length,
    pk_label,
    section_line,
    station_of,
)

_ANY_ERROR = (Exception, System.Exception)
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
_LOG_PREFIX = "build_cross_profiles"
_PREFIX = "inf_mdp_"
_LINE, _ALIGN, _VIEW = "inf_mdp_line", "inf_mdp_align", "inf_mdp_view"
_BOTTOM, _APRON = "inf_mdp_bottom", "inf_mdp_apron"
_SLOPE = (
    "inf_mdp_slope"  # the cut-down slope top over the last chamfer_len m, in the view
)
_LABEL = "inf_mdp_label"  # plan label next to each ditch = its profile view name
_LABEL_BAD = (
    "inf_mdp_label_bad"  # the same for problem ditches: red, thick (layers.json)
)
_CONNECTOR, _KILLER = "inf_md_connector", "inf_md_killer"
_SOURCES = (CROSS_DITCH_LAYER, _CONNECTOR, _KILLER)
_JOIN_TOL = 0.05  # m, a connector / apron belongs to the ditch whose end it starts at
_STATUS_OK = int(PromptStatus.OK)

P3 = tuple[float, float, float]


def _trim_logs(keep: int = 10) -> None:
    for f in sorted(glob.glob(os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_*.log")))[:-keep]:
        try:
            os.remove(f)
        except OSError:
            pass


def _style_name(style: Any, tx: Any) -> str:
    """Name of a Civil 3D style. `StyleBase.Name` is declared set-only (pythonnet: "property cannot be
    read") and reflection finds no readable `Name` either; styles live in a named DBDictionary, so the
    name is the owner dictionary's key for this style's ObjectId."""
    try:
        owner = tx.GetObject(style.OwnerId, OpenMode.ForRead)
        if isinstance(owner, DBDictionary):
            for entry in owner:
                if entry.Value == style.ObjectId:
                    return str(entry.Key)
    except _ANY_ERROR:
        pass
    for p in style.GetType().GetProperties():
        if p.Name == "Name" and p.CanRead:
            try:
                return str(p.GetValue(style, None))
            except _ANY_ERROR:
                continue
    # a getter hidden by the set-only redeclaration: look for get_Name on every base type
    flags = (
        BindingFlags.Instance
        | BindingFlags.Public
        | BindingFlags.NonPublic
        | BindingFlags.DeclaredOnly
    )
    t = style.GetType()
    while t is not None:
        m = t.GetMethod("get_Name", flags)
        if m is not None:
            try:
                return str(m.Invoke(style, None))
            except _ANY_ERROR:
                pass
        t = t.BaseType
    try:
        owner_type = tx.GetObject(style.OwnerId, OpenMode.ForRead).GetType().FullName
    except _ANY_ERROR:
        owner_type = "?"
    return f"<unnamed {style.ObjectId} owner={owner_type}>"


def _starting_at(lines: list[list[P3]], p: P3) -> Optional[list[P3]]:
    for pts in lines:
        if math.hypot(pts[0][0] - p[0], pts[0][1] - p[1]) <= _JOIN_TOL:
            return pts
    return None


class CrossProfileBuilder:
    """Per cross ditch: plan line (extended), alignment from it, ground + trasse surface profiles, a
    profile view in a grid, the ditch bottom and the apron section drawn in the view. Rerun erases every
    CD_* alignment / profile view and inf_mdp_* entity and rebuilds all."""

    def __init__(self) -> None:
        os.makedirs(_LOG_DIR, exist_ok=True)
        _trim_logs()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_path = os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_{ts}.log")

    def _log(self, msg: str, level: str = "INFO") -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [{level}] {msg}\n")

    # ── entry ────────────────────────────────────────────────────────────────
    def run(self) -> Any:
        log = self._log
        log("=== SCRIPT STARTED ===")
        log(
            f"params: ground='{PROFILE.ground_surface}' trasse='{CONFIG.surface_name}' "
            f"extend={PROFILE.extend} style_hint='{PROFILE.style_hint}' prefix='{PROFILE.name_prefix}' "
            f"grid_cols={PROFILE.grid_cols} gap={PROFILE.grid_gap}"
        )
        errors: list[str] = []
        built = 0
        try:
            doc = Application.DocumentManager.MdiActiveDocument
            db = doc.Database
            civdoc = CivilApplication.ActiveDocument
            # grid origin: picked by the user (before anything is erased, so Esc leaves the drawing as is)
            origin: Optional[tuple[float, float]] = PROFILE.grid_origin
            if PROFILE.pick_origin:
                ppr = doc.Editor.GetPoint(
                    PromptPointOptions(
                        "\nPick the insertion point of the profile views:"
                    )
                )
                if int(ppr.Status) != _STATUS_OK:
                    log("insertion point cancelled -- nothing changed", "WARN")
                    log("=== DONE: profiles=0, errors=0 (cancelled) ===")
                    return None
                origin = (ppr.Value.X, ppr.Value.Y)
            log(
                f"grid origin: {origin if origin is not None else 'right of the drawing extents'}"
            )
            lock = doc.LockDocument()
            try:
                tx = db.TransactionManager.StartTransaction()
                try:
                    ensure_layers(db, tx)
                    self._purge(civdoc, db, tx)
                    tx.Commit()
                finally:
                    tx.Dispose()
                tx = db.TransactionManager.StartTransaction()
                try:
                    built = self._build_all(civdoc, db, tx, errors, origin)
                    tx.Commit()
                finally:
                    tx.Dispose()
                # separate transaction: the views' extents are only real after the build commit (+ regen)
                try:
                    doc.Editor.Regen()
                except _ANY_ERROR as e:
                    log(f"regen warning: {e}", "WARN")
                tx = db.TransactionManager.StartTransaction()
                try:
                    self._layout(tx, self._placed, *self._grid)
                    tx.Commit()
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
        log(f"=== DONE: profiles={built}, errors={len(errors)} ===")
        return built if not errors else errors

    # ── rerun cleanup ────────────────────────────────────────────────────────
    def _purge(self, civdoc: Any, db: Any, tx: Any) -> None:
        pre = PROFILE.name_prefix
        ms = tx.GetObject(db.CurrentSpaceId, OpenMode.ForRead)
        n_view = n_ent = n_al = 0
        for oid in list(ms):
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if isinstance(ent, ProfileView):
                if str(ent.Name).startswith(pre) or ent.Layer == _VIEW:
                    ent.UpgradeOpen()
                    ent.Erase()
                    n_view += 1
            elif ent.Layer.startswith(_PREFIX) and not isinstance(
                ent, (Alignment, Profile)
            ):  # alignments + their profiles go below, by name
                ent.UpgradeOpen()
                ent.Erase()
                n_ent += 1
        for aid in list(civdoc.GetAlignmentIds()) + list(
            civdoc.GetSitelessAlignmentIds()
        ):
            try:
                al = tx.GetObject(aid, OpenMode.ForRead)
            except _ANY_ERROR:
                continue
            if al.IsErased or not str(al.Name).startswith(pre):
                continue
            for pid in al.GetProfileIds():
                try:
                    tx.GetObject(pid, OpenMode.ForWrite).Erase()
                except _ANY_ERROR:
                    pass  # already erased (a siteless id listed twice)
            al.UpgradeOpen()
            al.Erase()
            n_al += 1
        self._log(
            f"purged {n_view} profile view(s), {n_al} alignment(s) (with profiles), {n_ent} line(s)"
        )

    # ── build ────────────────────────────────────────────────────────────────
    def _build_all(
        self,
        civdoc: Any,
        db: Any,
        tx: Any,
        errors: list[str],
        origin: Optional[tuple[float, float]],
    ) -> int:
        log = self._log
        ground = self._surface(civdoc, tx, PROFILE.ground_surface)
        trasse_sf = self._surface(civdoc, tx, CONFIG.surface_name)
        log(f"surfaces: ground '{ground.Name}', trasse '{trasse_sf.Name}'")
        st = self._styles(civdoc, tx)

        ms = tx.GetObject(db.CurrentSpaceId, OpenMode.ForWrite)
        psd_id = _psd_id(db)
        found: dict[str, list[tuple[str, list[P3], Any]]] = {b: [] for b in _SOURCES}
        for oid in ms:
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if not isinstance(ent, Polyline3d):
                continue
            for base in _SOURCES:
                trasse = trasse_for_layer(ent.Layer, base)
                if trasse is None:
                    continue
                pts = [
                    (v.Position.X, v.Position.Y, v.Position.Z)
                    for v in (tx.GetObject(vid, OpenMode.ForRead) for vid in ent)
                    if isinstance(v, PolylineVertex3d)
                ]
                if len(pts) >= 2:
                    found[base].append((trasse, pts, ent))
                break
        connectors = [p for _, p, _ in found[_CONNECTOR]]
        aprons = [p for _, p, _ in found[_KILLER]]
        ditches = []
        for trasse, pts, ent in found[CROSS_DITCH_LAYER]:
            idx, sta = _index_station(ent, psd_id, tx)
            ditches.append((trasse, sta if sta is not None else math.inf, idx, pts))
        ditches.sort(key=lambda d: (d[0], d[1]))
        log(
            f"{len(ditches)} ditch line(s), {len(connectors)} connector(s), {len(aprons)} apron(s)"
        )

        def elev(x: float, y: float) -> Optional[float]:
            try:
                return float(trasse_sf.FindElevationAtXY(x, y))
            except _ANY_ERROR:
                return None

        ext_max = db.Extmax
        ox, oy = origin or (ext_max.X + PROFILE.grid_gap, ext_max.Y)
        self._grid = (ox, oy)
        # all views are created at the grid origin; _layout moves them by their real extents afterwards
        self._placed: list[tuple[str, Any, list[Any]]] = []
        self._n_bad = 0
        built = 0
        for n, (trasse, sta, idx, pts) in enumerate(ditches, 1):
            name = (
                f"{PROFILE.name_prefix}{trasse}_{idx:03d}"
                if idx
                else f"{PROFILE.name_prefix}{trasse}_n{n:03d}"
            )
            try:
                conn = _starting_at(connectors, pts[-1])
                apron = _starting_at(aprons, conn[-1] if conn is not None else pts[-1])
                label = name + (
                    f"  {pk_label(sta, PROFILE.pk_prefix)}"
                    if math.isfinite(sta)
                    else ""
                )
                pv_id, ids = self._build_one(
                    name,
                    label,
                    pts,
                    conn,
                    apron,
                    (ox, oy),
                    civdoc,
                    db,
                    tx,
                    ms,
                    ground,
                    trasse_sf,
                    st,
                    elev,
                )
                built += 1
                self._placed.append((name, pv_id, ids))
            except _ANY_ERROR as e:
                errors.append(f"{name}: {e}")
                log(f"  {name}: ERROR {e}", "ERROR")
                log(traceback.format_exc(), "ERROR")
        log(
            f"{self._n_bad} problem ditch(es) marked red on {_LABEL_BAD}",
            "WARN" if self._n_bad else "INFO",
        )
        return built

    def _build_one(
        self,
        name: str,
        label: str,
        pts: list[P3],
        conn: Optional[list[P3]],
        apron: Optional[list[P3]],
        at: tuple[float, float],
        civdoc: Any,
        db: Any,
        tx: Any,
        ms: Any,
        ground: Any,
        trasse_sf: Any,
        st: dict[str, Any],
        elev: Any,
    ) -> tuple[Any, list[Any]]:
        bottom = pts + (conn[1:] if conn is not None else [])
        chain = bottom + ([apron[-1]] if apron is not None else [])
        line = section_line(chain, PROFILE.extend)
        pl = Polyline()
        for i, (x, y) in enumerate(line):
            pl.AddVertexAt(i, Point2d(x, y), 0.0, 0.0, 0.0)
        pl.Layer = _LINE
        ms.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)

        opts = PolylineOptions()
        opts.PlineId = pl.ObjectId
        opts.AddCurvesBetweenTangents = False
        opts.EraseExistingEntities = False
        al_id = Alignment.Create(
            civdoc,
            opts,
            name,
            ObjectId.Null,
            self._layer_id(db, tx, _ALIGN),
            st["alignment"],
            st["alignment_labels"],
        )
        prof_layer = self._layer_id(db, tx, _ALIGN)
        z_lo, z_hi = math.inf, -math.inf
        for sf, tag in ((ground, "ground"), (trasse_sf, "trasse")):
            pid = Profile.CreateFromSurface(
                f"{name}_{tag}",
                al_id,
                sf.ObjectId,
                prof_layer,
                st["profile"],
                st["profile_labels"],
            )
            pr = tx.GetObject(pid, OpenMode.ForRead)
            z_lo, z_hi = min(z_lo, pr.ElevationMin), max(z_hi, pr.ElevationMax)

        pv_id = ProfileView.Create(
            al_id, Point3d(at[0], at[1], 0.0), name, st["band_set"], st["profile_view"]
        )
        pv = tx.GetObject(pv_id, OpenMode.ForWrite)
        pv.Layer = _VIEW

        # ditch bottom (ditch_04 main + connector) as (station, z)
        sz = []
        max_off = 0.0
        for x, y, z in bottom:
            s, off = station_of(line, x, y)
            max_off = max(max_off, off)
            sz.append((s, z))
        apron_note = "no apron"
        poly = []
        apron_entry = 0.0
        if apron is not None:
            # same section as the ditch_09 solid: natural ground past the connector exit, front face
            # continuing the connector bottom

            def elev_ground(x: float, y: float) -> Optional[float]:
                try:
                    return float(ground.FindElevationAtXY(x, y))
                except _ANY_ERROR:
                    return None

            g = (
                apron_geometry(apron, elev_ground, conn)
                if CONFIG.connector_to_ground
                else apron_geometry(apron, elev)
            )
            if g is not None:
                ox_, oy_, z_toe = g["origin"]
                s0, _ = station_of(line, ox_, oy_)
                poly = apron_polygon(
                    s0,
                    z_toe,
                    g["s_bl"],
                    g["s_br"],
                    g["depth"],
                    g["s_q"],
                    g["z_q"],
                    g.get("d0", 0.0),
                )
                # where the water enters the apron: the ditch bottom at its start (d0 under the ground)
                apron_entry = z_toe - g.get("d0", 0.0)
                apron_note = (
                    f"apron at sta {s0:.2f} L={g['s_q']:.2f} d0={g.get('d0', 0.0):.2f}"
                )
        # new slope (user 2026-11-16): the top cut over the last chamfer_len m along the slope -- from the
        # slope surface at the chamfer start B straight down to the connector exit X (same B as ditch_09)
        cut: list[tuple[float, float]] = []
        if CONFIG.connector_to_ground and conn is not None and apron is not None:
            b = chamfer_start(conn, CONFIG.chamfer_len)
            if b is not None:
                zb_top = elev(b[0], b[1])
                # past a clipped trasse surface: the extended откос (as ditch_09)
                if zb_top is None:
                    run = sum(
                        math.hypot(q[0] - p[0], q[1] - p[1])
                        for p, q in zip(conn, conn[1:])
                    )
                    g_c = (conn[0][2] - conn[-1][2]) / run if run > 0 else 0.0
                    zb_top = b[2] + CONFIG.connector_depth_toe * math.hypot(1.0, g_c)
                if zb_top is not None:
                    s_b, _ = station_of(line, b[0], b[1])
                    s_x, _ = station_of(line, conn[-1][0], conn[-1][1])
                    # down to the подошва on the ground (the apron's top start), not the dug-in bottom
                    cut = [(s_b, zb_top), (s_x, poly[0][1] if poly else conn[-1][2])]
        zs = [z for _, z in sz] + [z for _, z in poly] + [z for _, z in cut]
        z_lo, z_hi = min([z_lo] + zs), max([z_hi] + zs)
        pv.ElevationRangeMode = ElevationRangeType.UserSpecified
        pv.ElevationMin = math.floor(z_lo - PROFILE.elev_margin)
        pv.ElevationMax = math.ceil(z_hi + PROFILE.elev_margin)

        drawn = [self._draw_in_view(pv, sz, _BOTTOM, False, ms, tx)]
        if poly:
            drawn.append(self._draw_in_view(pv, poly, _APRON, True, ms, tx))
        if cut:
            drawn.append(self._draw_in_view(pv, cut, _SLOPE, False, ms, tx))

        # problems -> the plan label goes red / bold with the reasons appended
        # (a clipped corridor is not a problem: ditch_04 extends the откос to the ground, user 2026-11-16)
        issues = ditch_issues(
            bottom[-1][2],
            apron_entry if poly else None,
            poly[-2][1] if poly else None,
            PROFILE.issue_tol,
            expect_apron=conn is not None,
        )
        self._label(
            line,
            label
            + (
                "  " + ", ".join(PROFILE.issue_text.get(c, c) for c in issues)
                if issues
                else ""
            ),
            _LABEL_BAD if issues else _LABEL,
            ms,
            tx,
        )

        self._log(
            f"  {name}: line L={line_length(line):.2f} ({len(line)} pts), bottom {len(sz)} pts "
            f"(max off-line {max_off:.3f}), {apron_note}, elev {pv.ElevationMin:.0f}..{pv.ElevationMax:.0f}"
            + (
                f"; PROBLEM {issues} (bottom end z={bottom[-1][2]:.2f}"
                + (
                    f", apron entry z={apron_entry:.2f}, far top z={poly[-2][1]:.2f}"
                    if poly
                    else ""
                )
                + ")"
                if issues
                else ""
            ),
            "WARN" if issues else "INFO",
        )
        if issues:
            self._n_bad += 1
        return pv_id, [d for d in drawn if d is not None]

    def _label(
        self, line: list[tuple[float, float]], text: str, layer: str, ms: Any, tx: Any
    ) -> None:
        """Plan label at the line start (outside the ditch), along the first segment, kept readable
        (never upside down), a little off the line. Colour / weight come from the layer."""
        (x0, y0), (x1, y1) = line[0], line[1]
        x, y, rot = label_place(x0, y0, x1, y1, PROFILE.label_offset)
        txt = DBText()
        txt.SetDatabaseDefaults()
        txt.TextString = text
        txt.Height = PROFILE.label_height
        txt.Rotation = rot
        txt.Position = Point3d(x, y, 0.0)
        txt.Layer = layer
        ms.AppendEntity(txt)
        tx.AddNewlyCreatedDBObject(txt, True)

    def _layout(
        self,
        tx: Any,
        placed: list[tuple[str, Any, list[Any]]],
        ox: float,
        oy: float,
    ) -> None:
        """Grid the views with a FIXED pitch between their insertion points (graph origin, Location):
        grid_dx across, grid_dy down, grid_cols per row (user 2026-11-16: ~250 apart). Not by extents --
        ProfileView.GeometricExtents stays the bare 1:1 grid even after commit + regen (no vertical
        scale, no bands), so extent-based packing overlapped. Each view's bottom / apron polylines move
        with it."""
        for k, (name, pv_id, ids) in enumerate(placed):
            row, col = divmod(k, PROFILE.grid_cols)
            pv = tx.GetObject(pv_id, OpenMode.ForWrite)
            loc = pv.Location
            tx_, ty_ = ox + col * PROFILE.grid_dx, oy - row * PROFILE.grid_dy
            disp = Vector3d(tx_ - loc.X, ty_ - loc.Y, 0.0)
            move = Matrix3d.Displacement(disp)
            try:
                pv.TransformBy(move)
            except _ANY_ERROR:
                pv.Location = Point3d(tx_, ty_, loc.Z)  # Graph.Location {get; set;}
            for oid in ids:
                tx.GetObject(oid, OpenMode.ForWrite).TransformBy(move)
            self._log(
                f"  {name}: view origin at ({tx_:.1f}, {ty_:.1f}) row {row} col {col}"
            )

    # ── helpers ──────────────────────────────────────────────────────────────
    def _draw_in_view(
        self,
        pv: Any,
        sz: list[tuple[float, float]],
        layer: str,
        closed: bool,
        ms: Any,
        tx: Any,
    ) -> Optional[Any]:
        pl = Polyline()
        k = 0
        for s, z in sz[:-1] if closed else sz:
            xy = self._find_xy(pv, s, z)
            if xy is None:
                continue
            pl.AddVertexAt(k, Point2d(*xy), 0.0, 0.0, 0.0)
            k += 1
        if k < 2:
            self._log(
                f"    {layer}: fewer than 2 points inside the view -- not drawn", "WARN"
            )
            pl.Dispose()
            return None
        pl.Closed = closed
        pl.Layer = layer
        ms.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)
        return pl.ObjectId

    def _find_xy(
        self, pv: Any, station: float, elevation: float
    ) -> Optional[tuple[float, float]]:
        """`FindXYAtStationAndElevation` ByRef doubles: seed values, results at the tuple end (see
        tube_toolkit draw_canal_profile_cut)."""
        try:
            res = pv.FindXYAtStationAndElevation(
                float(station), float(elevation), 0.0, 0.0
            )
            if isinstance(res, tuple) and len(res) >= 2:
                return float(res[-2]), float(res[-1])
        except _ANY_ERROR:
            pass
        return None

    def _surface(self, civdoc: Any, tx: Any, query: str) -> Any:
        sfs = []
        for oid in civdoc.GetSurfaceIds():
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if isinstance(ent, TinSurface):
                sfs.append(ent)
        names = [s.Name for s in sfs]
        m = find_best_match(query, names)
        if m is None:
            raise Exception(f"No TIN surface matching '{query}'. Available: {names}")
        return sfs[m[0]]

    def _styles(self, civdoc: Any, tx: Any) -> dict[str, Any]:
        s = civdoc.Styles
        lab = s.LabelSetStyles
        out: dict[str, Any] = {}
        for key, coll, hints in (
            ("alignment", s.AlignmentStyles, (PROFILE.style_hint,)),
            ("profile", s.ProfileStyles, (PROFILE.style_hint,)),
            ("profile_view", s.ProfileViewStyles, (PROFILE.style_hint,)),
            ("band_set", s.ProfileViewBandSetStyles, (PROFILE.style_hint,)),
            ("alignment_labels", lab.AlignmentLabelSetStyles, PROFILE.label_hints),
            (
                "profile_labels",
                lab.ProfileLabelSetStyles,
                (PROFILE.style_hint,) + PROFILE.label_hints,
            ),
        ):
            ids = list(coll)
            names = [_style_name(tx.GetObject(i, OpenMode.ForRead), tx) for i in ids]
            pick = None
            for h in hints:
                hit = [k for k, nm in enumerate(names) if h.lower() in nm.lower()]
                if hit:
                    pick = min(hit, key=lambda k: len(names[k]))
                    break
            if pick is None:
                pick = 0
                self._log(
                    f"style {key}: no match for {list(hints)} -- first one used", "WARN"
                )
            out[key] = ids[pick]
            self._log(f"style {key}: '{names[pick]}' (available: {names})")
        return out

    def _layer_id(self, db: Any, tx: Any, name: str) -> Any:
        """LayerTable has no usable indexer in this host ("unindexable object") -> iterate."""
        for lid in tx.GetObject(db.LayerTableId, OpenMode.ForRead):
            if tx.GetObject(lid, OpenMode.ForRead).Name == name:
                return lid
        raise Exception(f"layer '{name}' not found")
