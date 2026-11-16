from __future__ import annotations


class TrenchParams:
    """Arhyz cross-ditch trench (scheme "водоотводные канавки, тип 1"): top 1.2, bottom 0.4,
    depth 0.4, slopes 1:1. The depth is NOT set here: the ditch_04 line is the bottom, its depth is
    ditch_core CONFIG.ditch_depth (0.4 for the scheme)."""

    bottom_w = 0.4  # m, trench bottom width
    m = 1.0  # side and end slope 1:m
    sample_step = 0.5  # m along the axis between бровка samples
    w_max = 5.0  # m, max half-width searched for the daylight
    scan = 0.05  # m, outward scan step before bisection
    # Down the fill slope (connector, ditch_04 inf_md_connector_*): the bottom IS the ditch_04 line (user
    # 2026-11-16: the ditch itself, not its excavation), bottom width bottom_w -> bottom_w_end linearly
    # (scheme 400 -> 600). ГСИ under it is not drawn.
    bottom_w_end = 0.6
    # End apron (ditch_04 inf_md_killer_*) = Solid3d (user scheme 2026-11-16): top outline a trapezoid in
    # plan apron_w_near at the подошва -> apron_w_far at the far end; along the fall the front face
    # continues the fill slope down to a flat bottom apron_solid_depth under the подошва, the bottom runs
    # apron_bottom_len, the back face rises 1:apron_back_m to the ground (length ~1.19 comes out of these);
    # sides slope inward 1:apron_side_m; top = plane through the подошва line and the far top line
    apron_w_near = 1.2
    apron_w_far = 2.07
    apron_solid_depth = 0.41
    apron_bottom_len = 0.385
    apron_back_m = 0.5
    apron_side_m = 0.5
    # fallback fill slope 1:m when no slope is read behind the подошва
    apron_fill_m = 1.5
    # last m of the connector before the подошва (scheme dimension 1000): the bottom widens to
    # apron_w_near and ends on the ground at the apron solid's near top edge
    apron_transition = 1.0
    # Slope lining type (user 2026-11-16): connector length along the slope (3D) >= type_split_len -> type 1
    # ГСИ-М t=0.17, gsi_side past the бровки each side; < -> type 2 Энкамат А20 on the ditch surface
    # (trench_math.TYPE_GSI / TYPE_ENKAMAT). Both start lining_back m before the бровка насыпи (scheme
    # dimension 1000) and end at the подошва.
    type_split_len = 11.0
    lining_back = 1.0
    gsi_side = 0.25
    gsi_thickness = 0.17
    # plan hatch per type: (predefined pattern, scale); 1 ГСИ-М honeycomb, 2 Энкамат net
    lining_hatch = {1: ("HONEY", 0.1), 2: ("ANSI37", 0.1)}
    # Quantity ведомость (user 2026-11-16, quantities.py): totals per trasse -> logs/cross_volumes_<ts>.csv
    exc_mech_share = 0.85  # mechanised share of the total excavation, the rest by hand
    reserve_enkamat = 1.2
    reserve_geo = 1.2  # геотекстиль Дорнит + бентомат, both under all ГСИ
    reserve_stone = 1.05  # камень 110 in ГСИ and щебень 40-70 in the apron
    gsi_mat_area = 6.0  # ГСИ-М 3x2 m -> pieces = ceil(area / 6) per ditch
    anchor_area = 1.0  # анкер А-1 every 1 x 1 m of lining
    apron_gsi_tail = (
        0.3  # ГСИ goes down the apron front face to its bottom + this far along it
    )
    quant_items = [
        ("exc_mech", "Механизированная разработка грунта", "м3"),
        (
            "exc_manual",
            "Выемка грунта вручную глубиной до 2 м без креплений с откосами",
            "м3",
        ),
        ("planning", "Планировка дна и откосов траншеи вручную", "м2"),
        (
            "backfill_anchor",
            "Обратная засыпка анкерных канавок (сечение не задано)",
            "м3",
        ),
        ("geotextile", "Укладка геотекстиля (Дорнит) плотностью 200 г/м2", "м2"),
        (
            "bentomat",
            "Укладка мата бентонитового гидроизоляционного ламинированного (трехслойного, на основе "
            "натриевого бентонита между слоями тканого и нетканого геотекстиля, дублированного "
            "полиэтиленовой пленкой), с поверхностной плотностью не менее 4,0 кг/м², прочностью при "
            "растяжении не менее 12 кН/м",
            "м2",
        ),
        ("gsi_pcs", "Монтаж ГСИ-М-3×2×0,17-С80-2,7 ЦАММ", "шт"),
        ("anchors", "Установка анкера забивного А-1 (Ø12 А240 L=950 мм)", "шт"),
        (
            "stone",
            "Укладка камня ср. разм. 110 мм М800 F150 (коэф. размягчаемости не ниже 0,9)",
            "м3",
        ),
        ("gravel", "Укладка щебня фр. 40-70", "м3"),
        ("enkamat", "Укладка геомата Энкамат А20", "м2"),
        ("anchor_trench_len", "Анкерная канавка верхняя (справочно, длина)", "м"),
    ]
    # бергштрихи on the side slopes: every hatch_step m along the бровка, long / short (hatch_short of the slope)
    hatch_step = 0.25
    hatch_short = 0.5
    # the start end (cut slope extension) params live in ditch_core CONFIG.cut_* (shared with ditch_04)


TRENCH = TrenchParams()
