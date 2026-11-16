<description>
Cross-ditch slope lining by type (user 2026-11-16, Arhyz sections 1-1 / 3-3 + plan): connector length along the
slope (3D) >= 11 m -> type 1 ГСИ-М t=0.17, < 11 m -> type 2 Энкамат А20 (user numbering). Phase 1 (done in ditch_09): type,
plan outline + hatch. Phase 2: ГСИ-М 3D solids. Phase 3: quantity ведомость (11 items below).
</description>

<context>
- ditch_09_draw_cross_trench builds the trench sections (бровки left/right, bottom edges, normals per section);
  apron.apron_geometry = apron solid section. ditch_10 reports connector lengths (+ lining_type column).
- Scheme facts: lining starts 1000 back from the бровка насыпи (both types); type 1 (ГСИ) is 250 wider than the
  бровки each side, goes down by its thickness under the ditch, continues down into the apron, side anchor
  trenches; both types have an upper anchor trench (300 deep on 3-3) and an anchor trench at the apron
  (450 / 300 / 105 on the sections). Anchors А-1 step 1 m. Type 2 layers: ГСИ-М 170, геотекстиль, бентомат АСЛ 50.
</context>

<task>
Phase 3 quantities (units as the user listed): мех. разработка грунта м3; выемка вручную до 2 м м3; планировка
дна и откосов вручную м2; обратная засыпка анкерных канавок м3; геотекстиль Дорнит 200 м2; бентомат м2;
ГСИ-М-3×2×0,17 шт; анкер А-1 шт; камень 110 мм м3; щебень 40-70 м3; Энкамат А20 м2.
Anchor trenches: length only for now (user), section later.
</task>

<restrictions>
- Each quantity rule must be confirmed by the user before coding (open questions in the chat 2026-11-16).
- No csv / dataclasses in Dynamo; offline checks for every formula.
</restrictions>

<expected_output>
Phase 1 done when two ditches (one < 11 m, one >= 11 m connector) show the right hatch from 1 m before the
бровка насыпи to the подошва, type 2 0.25 wider each side, and ditch_10 lists their types.
</expected_output>
