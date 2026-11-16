<description>
Report script ditch_10_report_connectors (nk_toolkit, scripts/ditch): one row per cross-ditch connector
(соединитель, ditch_04 inf_md_connector_<trasse>) with plan and 3D length, per-trasse totals; CSV + log.
</description>

<context>
- Analogue: ditch_06_report_cross (CSV utf-8-sig ';', PS Arhyz_CrossDitch fields Index/Station),
  ditch_09_draw_cross_trench (package + launcher + logs, Polyline3d vertex reading, connector matched to
  its ditch by first vertex within 0.05 m of the ditch end).
- Invariants: read-only (no drawing changes); trasse from the layer suffix (trasse_for_layer).
</context>

<task>
- Input: Polyline3d on inf_md_ditch[_<t>] (with PS Index/Station when present) and inf_md_connector[_<t>].
- Output: logs/connector_lengths_<ts>.csv: trasse; ditch_index; station_m; length_2d_m; length_3d_m; drop_m
  sorted by trasse, station; a TOTAL row per trasse and a grand TOTAL. Log: counts, unmatched connectors.
</task>

<instructions>
1. report_math.py: poly_lengths(pts) -> (2d, 3d, drop); rows_with_totals(rows).
2. builder.py ConnectorReport.run(): scan model space, match, write CSV, log, OUT = csv path.
3. launcher.py + .dyn (copy of ditch_09's, new Uuid) + inject; README.md (Russian); 08_ditch_pipeline row.
4. Offline check in scripts/debug/trench_math_check (lengths + totals).
</instructions>

<restrictions>
- English code/logs, Russian README; _ANY_ERROR; no dataclasses; launcher thin, re-inject after edits.
</restrictions>

<expected_output>
Done when the CSV lists every connector of two trasses with 2D <= 3D lengths and totals equal the row sums.
</expected_output>
