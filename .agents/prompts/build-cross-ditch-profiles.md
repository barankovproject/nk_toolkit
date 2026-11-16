<description>
ditch_11_build_cross_profiles (nk_toolkit): per ditch_04 cross ditch an alignment along it (main + connector +
apron, extended 5 m both ends), surface profiles of the ground ("Земля (новая)") and the trasse surface, a
profile view in a grid, with the ditch bottom and the apron section drawn into the view. Replaces the
temporary quick profile (no API).
</description>

<context>
- API (AeccDbMgd dump): Alignment.Create(CivilDocument, PolylineOptions, name, siteId, layerId, styleId,
  labelSetId); Profile.CreateFromSurface(name, alignId, surfaceId, layerId, styleId, labelSetId);
  ProfileView.Create(alignId, Point3d, name, bandSetId, styleId); ElevationRangeType.UserSpecified;
  CivilDocument.GetSitelessAlignmentIds.
- Drawing into a view: tube_toolkit draw_canal_profile_cut._find_xy (ByRef seed convention).
- Apron section: ditch_09_draw_cross_trench/apron.apron_geometry (shared with the solid).
- Invariants: rerun erases CD_* alignments (profiles first) + views + inf_mdp_* entities; stations computed
  as plan distance along our own tangent-only polyline (no StationOffset needed).
</context>

<task>
Input: ditch_04 layers inf_md_ditch_* / connector_* / killer_*. Output: inf_mdp_line, CD_* alignments +
profiles + views, inf_mdp_bottom / inf_mdp_apron polylines in the views; log per ditch.
</task>

<restrictions>
- Styles by the fragment "ГОСТ Р 21.1701-97", log the available names; label set prefers an empty one.
- No csv / dataclasses in Dynamo; launcher reloads ditch_09 / ditch_10 / ditch_core too.
</restrictions>

<expected_output>
Done when two ditches of one trasse get a view each with both surface profiles, the bottom line from the
start to the подошва and the closed apron section at the подошва station.
</expected_output>
