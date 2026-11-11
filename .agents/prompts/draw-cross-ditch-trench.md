<description>
Implement `scripts/ditch/ditch_09_draw_cross_trench/` in nk_toolkit: for every cross-ditch built by
`ditch_04_build_cross`, draw the Arhyz-scheme trench (Принципиальная схема водоотводных канавок, тип 1)
as 3D polylines -- bottom edges and бровки (top edges where the 1:1 slopes daylight on the trasse
surface), plus the pointed start end at the cut slope. Stage 1 = the выемка (trench in the trasse
surface) only; the ГСИ-M lining down the fill slope, щебень apron, anchors and type 2 (mat lining)
come later.
</description>

<context>
## Reference files to read first
- scripts/ditch/ditch_04_build_cross/builder.py -- ditch line = 2-point Polyline3d top(start, cut side, high) -> end (connector top / бровка насыпи), layer inf_md_ditch_<canal>
- scripts/ditch/ditch_core/config.py -- CONFIG (surface_name, ditch_depth), CANAL, trasse_for_layer / layer_for_trasse, CROSS_DITCH_LAYER
- scripts/ditch/ditch_core/selection.py::find_alignment_and_surface
- scripts/ditch/ditch_04_build_cross/layers.py -- layers.json loader pattern (copy, own JSON)
- common/docs/process/07_drawing_scripts.md, 08_script_structure.md (log format)
- docs/process/08_ditch_pipeline.md -- add the step

## Scheme numbers (user drawing, 2026-11-11)
- section: top 1.2, bottom 0.4, depth 0.4, side slopes 1:1 -> bottom_w 0.4, m 1.0
- grade along bottom 0.020..0.050
- start end at the откос выемки: pointed / chamfered (end slope 1:1 too)
- later: 1.0 m ГСИ-M t=170 transition at the бровка насыпи, bottom 0.4 -> 0.6 down the slope, щебень apron 2.0 wide

## Key invariants
- The ditch_04 polyline IS the trench bottom axis (its Z = surface - CONFIG.ditch_depth at the ends). The
  trench depth therefore comes from CONFIG.ditch_depth (0.55 legacy; Arhyz scheme 0.4 -> user sets it).
  Log the actual depth at both ends.
- Output layers must NOT start with `inf_md_ditch_`: trasse_for_layer() would read them as cross-ditch
  layers of a trasse named "trench..." and the volume refresh / reports would pick them up. Use `inf_mdt_*`.
- Idempotent rerun: purge everything on inf_mdt_* layers, redraw for all ditches. ditch_04 data untouched.
- Read-only on ditch_04 entities.
</context>

<task>
- Input: all Polyline3d on layers where trasse_for_layer(layer, CROSS_DITCH_LAYER) is not None; surface CONFIG.surface_name
- Output per ditch: 2 bottom-edge 3D lines (axis +-bottom_w/2, ends' Z), 2 бровка 3D polylines sampled
  every `sample_step` along the axis (offset where the 1:1 slope from the bottom edge meets the surface),
  start cap (bottom edge ends joined; бровки joined around the front via the 1:1 end slope daylight),
  axis line copy. Layers inf_mdt_bottom_<trasse>, inf_mdt_top_<trasse>, inf_mdt_axis_<trasse>, filter "Cross Ditch Trench".
- Log: per ditch index/length/depth at ends/min-max top half-width, totals, === DONE ===.
- Pattern: ditch_04_build_cross (launcher, layers, log).
</task>

<instructions>
1. trench_math.py (pure python): daylight_offset(z_bot, half_b, m, elev_at(w)->z|None, w_max, tol) by bisection; sample stations.
2. scripts/debug/trench_math_check/check_trench_math.py: flat ground -> half width 0.6 at depth 0.4; sloping ground.
3. builder.py + layers.json/layers.py + launcher.py + .dyn (copy of ditch_04's .dyn, new Uuid/name, inject).
4. README.md (Russian), docs/process/08_ditch_pipeline.md step row.
</instructions>

<restrictions>
- No logic in .dyn; inject launcher. English in code/logs, README Russian.
- from __future__ import annotations; no dataclasses; Civil objects Any.
- surface.FindElevationAtXY throws off-surface -> treat as None, cap at w_max and log.
</restrictions>

<expected_output>
Done when: on two trasses (or two ditch rows) every ditch_04 ditch gets bottom edges + бровки in 3D; on
flat ground top half-width = bottom_w/2 + m*depth (0.6 at depth 0.4) per log; rerun leaves one set; ditch_05
refresh / ditch_06 reports unchanged (no inf_mdt_* picked up).
</expected_output>
