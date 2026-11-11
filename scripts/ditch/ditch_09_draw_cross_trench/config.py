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
    # Start end = the trasse cut slope extended down to the trench bottom (user 2026-11-11). The cut slope
    # is read from the surface along the ditch direction behind its start:
    cut_probe = 6.0  # m searched back from the ditch_04 start for the cut slope
    cut_step = 0.25  # m between profile samples
    cut_steep = (
        0.3  # min rise/run that counts as the cut slope (ditch_core scarp_min_slope)
    )
    cut_fit_len = 2.0  # m of the slope used for the plane fit


TRENCH = TrenchParams()
