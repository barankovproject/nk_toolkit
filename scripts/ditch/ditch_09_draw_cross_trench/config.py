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
    # Down the fill slope (connector, ditch_04 inf_md_connector_*): depth -> depth_end, bottom -> bottom_w_end
    # linearly over the connector (scheme: 400 -> 300 deep, 400 -> 600 bottom, top stays 1.2); bottom
    # = slope surface - depth. ГСИ goes under this surface by its thickness (not drawn).
    depth_end = 0.3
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
    # apron_w_near at apron_depth and meets the apron bottom (red line on section 1-1, user 2026-11-11)
    apron_transition = 1.0
    apron_depth = 0.3  # щебень apron: flat bottom this far under the подошва
    # бергштрихи on the side slopes: every hatch_step m along the бровка, long / short (hatch_short of the slope)
    hatch_step = 0.25
    hatch_short = 0.5
    # the start end (cut slope extension) params live in ditch_core CONFIG.cut_* (shared with ditch_04)


TRENCH = TrenchParams()
