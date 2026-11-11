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
    # the start end (cut slope extension) params live in ditch_core CONFIG.cut_* (shared with ditch_04)


TRENCH = TrenchParams()
