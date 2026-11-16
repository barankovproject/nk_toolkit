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
    Polyline3d,
    PolylineVertex3d,
    SymbolUtilityServices,
)

from ditch_09_draw_cross_trench.config import TRENCH
from ditch_09_draw_cross_trench.trench_math import lining_type
from ditch_core.config import CROSS_DITCH_LAYER, trasse_for_layer

from .report_math import P3, csv_text, poly_lengths, rows_with_totals

_ANY_ERROR = (Exception, System.Exception)
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
_LOG_PREFIX = "report_connectors"
_CONNECTOR = "inf_md_connector"
_PS_DEF = "Arhyz_CrossDitch"
_JOIN_TOL = 0.05  # m, a connector belongs to the ditch whose end its first vertex is at
_HEADER = [
    "trasse",
    "ditch_index",
    "station_m",
    "length_2d_m",
    "length_3d_m",
    "drop_m",
    "lining_type",  # 1 Энкамат / 2 ГСИ-М by length_3d_m vs ditch_09 TRENCH.type_split_len
]


def _trim_logs(keep: int = 10) -> None:
    for pattern in (f"{_LOG_PREFIX}_*.log", "connector_lengths_*.csv"):
        for f in sorted(glob.glob(os.path.join(_LOG_DIR, pattern)))[:-keep]:
            try:
                os.remove(f)
            except OSError:
                pass


def _psd_id(db: Any) -> Any:
    """ObjectId of the Arhyz_CrossDitch PSD, or None (no PS module / no ditches with PS)."""
    try:
        import Autodesk.Aec.PropertyData.DatabaseServices as pd

        dpsd = pd.DictionaryPropertySetDefinitions(db)
        if _PS_DEF in list(dpsd.NamesInUse):
            return dpsd.GetAt(_PS_DEF)
    except _ANY_ERROR:
        pass
    return None


def _index_station(
    ent: Any, psd_id: Any, tx: Any
) -> tuple[Optional[int], Optional[float]]:
    if psd_id is None:
        return None, None
    try:
        import Autodesk.Aec.PropertyData.DatabaseServices as pd

        ps = tx.GetObject(
            pd.PropertyDataServices.GetPropertySet(ent, psd_id), OpenMode.ForRead
        )
        return (
            int(float(ps.GetAt(ps.PropertyNameToId("Index")))),
            float(ps.GetAt(ps.PropertyNameToId("Station"))),
        )
    except _ANY_ERROR:
        return None, None


class ConnectorReport:
    """Plan + 3D length of every cross-ditch connector (ditch_04 inf_md_connector_<trasse>), with the
    index / station of its ditch, per-trasse totals -> CSV. Read-only."""

    def __init__(self) -> None:
        os.makedirs(_LOG_DIR, exist_ok=True)
        _trim_logs()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_path = os.path.join(_LOG_DIR, f"{_LOG_PREFIX}_{ts}.log")
        self._csv_path = os.path.join(_LOG_DIR, f"connector_lengths_{ts}.csv")

    def _log(self, msg: str, level: str = "INFO") -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [{level}] {msg}\n")

    def run(self) -> Any:
        log = self._log
        log("=== SCRIPT STARTED ===")
        errors: list[str] = []
        rows: list[dict[str, Any]] = []
        try:
            doc = Application.DocumentManager.MdiActiveDocument
            db = doc.Database
            lock = doc.LockDocument()
            try:
                tx = db.TransactionManager.StartTransaction()
                try:
                    rows = self._collect(db, tx)
                    tx.Commit()
                finally:
                    tx.Dispose()
            finally:
                lock.Dispose()
            body = rows_with_totals(rows)
            # Dynamo's CPython3 has no `csv` module -> plain text
            with open(self._csv_path, "w", newline="", encoding="utf-8-sig") as f:
                f.write(csv_text([_HEADER] + body))
            for r in body:
                if str(r[0]).startswith("TOTAL"):
                    log(f"  {r[0]}: n={r[1]} plan={r[3]} 3d={r[4]}")
            log(f"csv -> {self._csv_path}")
        except _ANY_ERROR as ex:
            errors.append(f"ERROR: {ex}")
            log(f"ERROR: {ex}", "CRITICAL")
            log(traceback.format_exc(), "CRITICAL")
        log(f"=== DONE: connectors={len(rows)}, errors={len(errors)} ===")
        return self._csv_path if not errors else errors

    def _collect(self, db: Any, tx: Any) -> list[dict[str, Any]]:
        log = self._log
        psd_id = _psd_id(db)
        log(f"property set '{_PS_DEF}': {'found' if psd_id is not None else 'absent'}")
        ms = tx.GetObject(
            SymbolUtilityServices.GetBlockModelSpaceId(db), OpenMode.ForRead
        )
        ditches: list[tuple[P3, Optional[int], Optional[float]]] = []
        conns: list[tuple[str, list[P3]]] = []
        for oid in ms:
            ent = tx.GetObject(oid, OpenMode.ForRead)
            if not isinstance(ent, Polyline3d):
                continue
            layer = ent.Layer
            t_conn = trasse_for_layer(layer, _CONNECTOR)
            t_ditch = trasse_for_layer(layer, CROSS_DITCH_LAYER)
            if t_conn is None and t_ditch is None:
                continue
            pts = [
                (v.Position.X, v.Position.Y, v.Position.Z)
                for v in (tx.GetObject(vid, OpenMode.ForRead) for vid in ent)
                if isinstance(v, PolylineVertex3d)
            ]
            if len(pts) < 2:
                continue
            if t_conn is not None:
                conns.append((t_conn, pts))
            else:
                ditches.append((pts[-1], *_index_station(ent, psd_id, tx)))
        log(f"{len(ditches)} ditch line(s), {len(conns)} connector(s)")
        rows: list[dict[str, Any]] = []
        unmatched = 0
        for trasse, pts in conns:
            index = station = None
            for end, idx, sta in ditches:
                if math.hypot(end[0] - pts[0][0], end[1] - pts[0][1]) <= _JOIN_TOL:
                    index, station = idx, sta
                    break
            else:
                unmatched += 1
                log(
                    f"  connector at ({pts[0][0]:.2f}, {pts[0][1]:.2f}) [{trasse}]: no ditch ends there",
                    "WARN",
                )
            l2, l3, drop = poly_lengths(pts)
            rows.append(
                {
                    "trasse": trasse,
                    "index": index,
                    "station": station,
                    "l2": l2,
                    "l3": l3,
                    "drop": drop,
                    "type": lining_type(l3, TRENCH.type_split_len),
                }
            )
        if unmatched:
            log(
                f"{unmatched} connector(s) without a ditch (no index / station)", "WARN"
            )
        return rows
