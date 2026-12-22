"""Draw the gabion placement scheme (схема расположения габионов) for one canal as blocks.

GABION_LAYOUT_<canal>: the gabion outer outline (P7/P4 in plan) with a HONEY hatch inside the block — the НК
footprint that tube_toolkit's slope-protection sheet subtracts. GABION_LAYOUT_<canal>_3d: the outer shell
P7-P6-P5-P4 as four 3D rails plus the two end cross-sections. A re-run replaces both blocks by name and erases the
loose inf_gl_* entities earlier versions drew (XData ARHYZ_GL = canal).

Loads section_points from the canal data JSON (by query).
"""

from __future__ import annotations

import datetime
import glob
import json
import os
from typing import Any

import System
from Autodesk.AutoCAD.ApplicationServices import Application
from Autodesk.AutoCAD.DatabaseServices import (
    BlockReference,
    BlockTableRecord,
    DoubleCollection,
    Hatch,
    HatchLoopTypes,
    HatchPatternType,
    OpenMode,
    Poly3dType,
    Polyline,
    Polyline3d,
    SymbolUtilityServices,
)
from Autodesk.AutoCAD.Geometry import (
    Point2d,
    Point2dCollection,
    Point3d,
    Point3dCollection,
    Vector3d,
)
from civil.utils import normalize
from paths import CANALS_DATA_DIR

from .layers import ensure_gl_filter, ensure_gl_layers
from .layout_geometry import block_name, end_sections, outline_ring, shell_rails

_ANY_ERROR = (Exception, System.Exception)
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
_LOG_PREFIX = "draw_gabion_layout"

_LEGACY_REGAPP = "ARHYZ_GL"  # XData of the loose entities older versions drew
OUTLINE_LAYER = "inf_gl_outline"
HATCH_LAYER = "inf_gl_hatch"
SHELL_LAYER = "inf_gl_gabion_3d"
HATCH_PATTERN = "HONEY"
HATCH_SCALE = 0.1


def _trim_logs(log_dir: str, prefix: str, keep: int = 10) -> None:
    for f in sorted(glob.glob(os.path.join(log_dir, f"{prefix}_*.log")))[:-keep]:
        try:
            os.remove(f)
        except OSError:
            pass


class GabionLayoutBuilder:
    def __init__(self, query: str) -> None:
        self.query = (query or "").strip()
        os.makedirs(_LOG_DIR, exist_ok=True)
        _trim_logs(_LOG_DIR, _LOG_PREFIX)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_path = os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_{ts}.log")

    def _log(self, msg: str = "") -> None:
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    def run(self) -> Any:
        log = self._log
        log("=== draw_gabion_layout ===")
        log(f"query={self.query!r}")

        section_pts = self._load_section_pts()
        ring = outline_ring(section_pts)
        if not ring:
            log(
                f"ERROR: no section_points for '{self.query}' — run build_canal_model first"
            )
            return f"no section_points for '{self.query}'"
        log(f"loaded {len(section_pts)} stations")
        plan_name = block_name(self.query)
        shell_name = f"{plan_name}_3d"

        doc = Application.DocumentManager.MdiActiveDocument
        db = doc.Database
        lock = doc.LockDocument()
        try:
            tx = db.TransactionManager.StartTransaction()
            try:
                ensure_gl_layers(db, tx)
                ms = tx.GetObject(
                    SymbolUtilityServices.GetBlockModelSpaceId(db), OpenMode.ForWrite
                )
                bt = tx.GetObject(db.BlockTableId, OpenMode.ForWrite)

                log(
                    f"erased {self._purge_legacy(ms, tx)} loose entities of earlier versions"
                )
                for name in (plan_name, shell_name):
                    log(
                        f"replaced {self._purge_block(ms, tx, bt, name)} reference(s) of block '{name}'"
                    )

                plan = self._new_block(bt, tx, plan_name, ring[0])
                self._add_outline(plan, tx, ring)
                hatched = self._add_hatch(plan, tx, ring)
                self._insert(ms, tx, plan, OUTLINE_LAYER)
                log(
                    f"block '{plan_name}': outline {len(ring)} vertices, hatch {'OK' if hatched else 'FAILED'}"
                )

                rails = shell_rails(section_pts)
                shell = self._new_block(bt, tx, shell_name, ring[0])
                for pts in rails:
                    self._add_poly3d(shell, tx, pts, False)
                for pts in end_sections(section_pts):
                    self._add_poly3d(shell, tx, pts, False)
                self._insert(ms, tx, shell, SHELL_LAYER)
                log(f"block '{shell_name}': {len(rails)} rails + 2 end sections")

                tx.Commit()
                log("transaction committed")
            except Exception:
                tx.Abort()
                raise
            finally:
                tx.Dispose()

            # filter must be set inside the document lock but outside any transaction
            try:
                log(f"layer filter '{ensure_gl_filter(db)}' ensured")
            except _ANY_ERROR as e:
                log(f"layer filter warning: {e}")
        finally:
            lock.Dispose()

        log("=== DONE ===")
        return "OK"

    def _load_section_pts(self) -> dict[str, list[list[Any]]]:
        norm = normalize(self.query)
        if os.path.isdir(CANALS_DATA_DIR):
            for fname in os.listdir(CANALS_DATA_DIR):
                if fname.endswith(".json") and normalize(fname[:-5]) == norm:
                    with open(
                        os.path.join(CANALS_DATA_DIR, fname), encoding="utf-8"
                    ) as f:
                        return json.load(f).get("section_points", {})
        return {}

    def _purge_legacy(self, ms: Any, tx: Any) -> int:
        """Erase loose inf_gl_* entities tagged with this canal by earlier versions."""
        to_erase: list[Any] = []
        for oid in ms:
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if not ent.Layer.startswith("inf_gl_") or isinstance(ent, BlockReference):
                continue
            rb = ent.GetXDataForApplication(_LEGACY_REGAPP)
            if rb is None:
                continue
            if (
                next((str(tv.Value) for tv in rb if tv.TypeCode == 1000), None)
                == self.query
            ):
                to_erase.append(oid)
        for oid in to_erase:
            tx.GetObject(oid, OpenMode.ForWrite).Erase()
        return len(to_erase)

    def _purge_block(self, ms: Any, tx: Any, bt: Any, name: str) -> int:
        """Erase the references of block `name` and its definition (compare by .Name: bt[name] is unreliable here)."""
        if not bt.Has(name):
            return 0
        erased = 0
        for oid in list(ms):
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if (
                isinstance(ent, BlockReference)
                and str(tx.GetObject(ent.BlockTableRecord, OpenMode.ForRead).Name)
                == name
            ):
                ent.UpgradeOpen()
                ent.Erase()
                erased += 1
        for bid in bt:
            btr = tx.GetObject(bid, OpenMode.ForRead)
            if str(btr.Name) == name:
                btr.UpgradeOpen()
                btr.Erase()
                break
        return erased

    def _new_block(
        self, bt: Any, tx: Any, name: str, origin: tuple[float, float]
    ) -> Any:
        btr = BlockTableRecord()
        btr.Name = name
        btr.Origin = Point3d(origin[0], origin[1], 0.0)
        bt.Add(btr)
        tx.AddNewlyCreatedDBObject(btr, True)
        return btr

    def _insert(self, ms: Any, tx: Any, btr: Any, layer: str) -> None:
        br = BlockReference(btr.Origin, btr.ObjectId)
        br.Layer = layer
        ms.AppendEntity(br)
        tx.AddNewlyCreatedDBObject(br, True)

    def _add_outline(self, btr: Any, tx: Any, ring: list[tuple[float, float]]) -> None:
        pl = Polyline()
        pl.SetDatabaseDefaults()
        for i, (x, y) in enumerate(ring):
            pl.AddVertexAt(i, Point2d(x, y), 0.0, 0.0, 0.0)
        pl.Closed = True
        pl.Layer = OUTLINE_LAYER
        btr.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)

    def _add_hatch(self, btr: Any, tx: Any, ring: list[tuple[float, float]]) -> bool:
        """Non-associative HONEY hatch over the outline (associative loops do not work inside a block)."""
        h = Hatch()
        h.Layer = HATCH_LAYER
        h.Normal = Vector3d(0.0, 0.0, 1.0)
        btr.AppendEntity(h)
        tx.AddNewlyCreatedDBObject(h, True)
        h.Associative = False
        h.PatternScale = HATCH_SCALE  # before SetHatchPattern, else ignored
        h.SetHatchPattern(HatchPatternType.PreDefined, HATCH_PATTERN)
        vc, bc = Point2dCollection(), DoubleCollection()
        for x, y in ring + [ring[0]]:
            vc.Add(Point2d(x, y))
            bc.Add(0.0)
        try:
            h.AppendLoop(HatchLoopTypes.Polyline, vc, bc)
            h.EvaluateHatch(True)
            return True
        except _ANY_ERROR as e:
            self._log(f"WARN hatch failed: {e}")
            h.Erase()
            return False

    def _add_poly3d(
        self, btr: Any, tx: Any, pts: list[tuple[float, float, float]], closed: bool
    ) -> None:
        col = Point3dCollection()
        for x, y, z in pts:
            col.Add(Point3d(x, y, z))
        pl = Polyline3d(Poly3dType.SimplePoly, col, closed)
        pl.Layer = SHELL_LAYER
        btr.AppendEntity(pl)
        tx.AddNewlyCreatedDBObject(pl, True)
