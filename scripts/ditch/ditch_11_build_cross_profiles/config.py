from __future__ import annotations

from typing import Optional


class ProfileParams:
    """Cross-ditch profiles (user 2026-11-16): per ditch_04 cross ditch an alignment along the ditch (main
    + connector + apron, extended), surface profiles of the ground and of the trasse, a profile view with
    the ditch bottom and the apron section drawn in it. The trasse surface is ditch_core CONFIG.surface_name."""

    ground_surface = "Земля (новая)"  # existing ground (fuzzy match)
    extend = 5.0  # m past both ends of the ditch
    # style / band set / label set names are matched by this fragment first, then the fallbacks below
    style_hint = "ГОСТ Р 21.1701-97"
    # label sets: prefer an empty one so the plan is not cluttered with station labels
    label_hints = ("без", "no label", "_no", "none")
    # plan label next to each ditch (= its profile view name, user 2026-11-16): text height and offset
    # off the line, drawing units
    label_height = 1.5
    label_offset = 0.5
    # the label also carries the ditch station on the main trasse (Arhyz_CrossDitch Station): "<name>  ПК3+80.00"
    pk_prefix = "ПК"
    # problem ditches (profile_math.ditch_issues): label on inf_mdp_label_bad (red, thick) + these reasons;
    # issue_tol m of slack for "apron above the ditch end" / "apron rises"
    issue_tol = 0.05
    issue_text = {
        "no_apron": "нет гасителя",
        "no_fill": "нет откоса насыпи, нет гасителя",
        "apron_above": "гаситель выше дна канавы",
        "apron_rises": "рельеф за гасителем выше",
        "surface_short": "коридор не доходит до земли",
    }
    name_prefix = "CD_"  # alignment / profile / profile view names; rerun erases everything with it
    # profile view grid origin: picked in the drawing at run time (user 2026-11-16; Esc = nothing changed);
    # pick_origin False -> grid_origin, None = right of the drawing extents (db.Extmax.X + grid_gap)
    pick_origin = True
    grid_origin: Optional[tuple[float, float]] = None
    grid_cols = 4
    # fixed pitch between the views' insertion points (graph origin), drawing units (user: ~250 apart);
    # rows go down from the picked point
    grid_dx = 250.0
    grid_dy = 250.0
    grid_gap = 20.0  # only for the fallback origin right of the drawing extents
    # m above / below the lowest / highest drawn point (user-specified elevation range)
    elev_margin = 1.0


PROFILE = ProfileParams()
