<description>
draw_gabion_layout (nk_toolkit): build the canal's gabion plan footprint as one block instead of loose entities, so
tube_toolkit's slope-protection script (sheet "Усиление откоса") can subtract the НК footprint from the anti-erosion zone.
</description>

<context>
- Now: one 2D outline (P7 fwd + P4 rev) + HONEY hatch + 381 single LINEs of the 3D outer shell (4 rails split per
  station and a P7-P6-P5-P4 cross line at EVERY station), all loose in model space, XData ARHYZ_GL = canal for purge.
  In plan the P7/P4 rails repeat the outline and the per-station cross lines make a ladder over the hatch.
- Analogue: tube_toolkit draw_gsi_kv_trapezoid_bottom write_canal_blocks / _purge_block_by_name / style.add_hatch
  (block per canal, replaced by name, non-associative hatch inside the block).
- Data: section_points of arhyz_s2_data/data/canals/<canal>.json (9 points per station, idx 5..8 = P4..P7).
</context>

<task>
- Input unchanged: IN[0] = canal name.
- Output: block GABION_LAYOUT_<canal> (closed outline on inf_gl_outline + HONEY hatch on inf_gl_hatch inside it),
  block GABION_LAYOUT_<canal>_3d (4 Polyline3d rails P7, P6, P5, P4 + the two end cross-sections, on inf_gl_gabion_3d),
  one reference of each. Re-run replaces both by name; loose inf_gl_* entities tagged with the canal (old runs) are erased.
</task>

<instructions>
1. layout_geometry.py (pure): outline_ring, shell_rails, end_sections, block_name.
2. builder.py: purge legacy loose entities + both blocks by name, write the blocks, insert references; log counts.
3. Offline check scripts/debug/gabion_layout_check (geometry on two canals' section_points).
4. README.md (Russian) in the script folder.
</instructions>

<restrictions>
- English code/logs, Russian README; launcher unchanged (no re-inject needed); layers stay in layers.json.
</restrictions>

<expected_output>
Done when, on two canals (НК-5А-3 and one more), a run leaves exactly two block references and no loose inf_gl_*
entities for the canal, a second run gives the same result, and the outline matches the previous P7/P4 outline.
</expected_output>
