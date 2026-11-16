from __future__ import annotations

from typing import Optional


class CrossDitchParams:
    """Tunable parameters for cross-ditch placement.

    alignment_name — name (or unique fragment) of the target Alignment. Fuzzy-
                     matched against the drawing's alignments.
    surface_name   — name (or unique fragment) of the target TIN Surface.
    step           — spacing between ditches along the alignment (metres), as
                     plan distance. No slope correction (2D plan feature).
    sample_step    — spacing of the transverse surface samples used to build each
                     ditch's own cross-profile (metres). Smaller = finer break
                     detection, more FindElevationAtXY calls.
    slope_break    — slope-change threshold that marks a бровка: the first node
                     (walking out from the axis) where the cross-profile slope
                     jumps by more than this is the ditch end on that side.
                     Dimensionless (Δ rise/run); 0.15 ≈ a 15 % grade kink.
    max_reach      — half-length cap of a ditch on each side of the axis (metres);
                     also the limit of the transverse sampling.
    ditch_depth    — how far each end is dropped below the surface at its бровка
                     (metres). Both ends drop equally, so the longitudinal grade
                     comes from the бровка height difference, not the depth.
    slope_min/max  — target longitudinal grade band along the ditch. The skew
                     angle is grown until the grade lands in [slope_min, slope_max]
                     (water must drain toward the low-side откос).
    theta_step_deg — skew-angle search increment (degrees).
    theta_max_deg  — skew-angle ceiling (degrees); also bounded so the ditch's
                     along-alignment projection stays within one `step`
                     (neighbouring ditches must not overlap in plan).
    """

    # plain class instead of a frozen @dataclass: Dynamo's CPython3 has no `dataclasses` module;
    # keyword overrides (CrossDitchParams(step=10.0)) keep working
    def __init__(self, **overrides: object) -> None:
        for _k, _v in overrides.items():
            if not hasattr(type(self), _k):
                raise TypeError(f"unknown parameter '{_k}'")
            setattr(self, _k, _v)

    alignment_name: str = ""
    surface_name: str = ""
    step: float = 20.0
    sample_step: float = 0.5
    slope_break: float = 0.15
    max_reach: float = 50.0
    ditch_depth: float = 0.55
    slope_min: float = 0.02
    # Target ceiling 0.04, not the hard physical 0.05: pick_theta selects the
    # smallest skew that lands in band, i.e. the steep edge, so a 0.04 target keeps
    # ~0.01 margin under 0.05 and survives small re-sampling jitter on a rebuild.
    slope_max: float = 0.04
    theta_step_deg: float = 1.0
    theta_max_deg: float = 75.0
    # When True, the skew search stops as soon as a ditch's along-alignment
    # projection exceeds step/2 on either side, so neighbouring ditches can never
    # overlap in plan. Set False to let θ grow up to theta_max_deg regardless of
    # spacing (safe when `step` is large enough that overlap is impossible) — this
    # lets steep stretches reach a flatter grade instead of going out_of_band.
    forbid_neighbour_overlap: bool = True
    start_marker_d: float = 3.0  # diameter of the circle marking the ditch start
    # Min slope (rise/run) that counts as an откос face when reading cut-vs-fill
    # just past the бровка: walk along the face while segments stay this steep,
    # its sign = cut (climbs) or fill (drops). Откосы are ~45° (slope ~1); 0.3
    # (~17°) is a safe floor above бровка-floor noise. Following the face this
    # way works for short steep and long shallow откосы without a fixed window.
    scarp_min_slope: float = 0.3
    # Probe arm (m) along the alignment for the terrain-fall direction (sets the
    # skew sign). Long enough that a local bump doesn't flip one ditch against
    # its neighbours.
    grade_probe: float = 10.0
    # Max along-alignment distance (m) for a ditch to count as a "neighbour" in
    # the start-side consistency pass. Ditches farther than this sit on a
    # different stretch of terrain, so their orientation must not force this one.
    neighbour_max_dist: float = 50.0
    # Half-length of the гаситель (stilling apron) along the ditch at the foot of
    # the откос насыпи: full width = 2 * killer_half (1.4 m → 0.7 + 0.7).
    killer_half: float = 0.7
    # Ditch start at the trasse cut slope (ditch_core/cut_start.py, user 2026-11-11): the start moves to
    # where the cut slope, extended down, meets the ditch bottom (about ditch_depth * m into the trasse
    # from the toe). The slope is read from the surface behind the solved start: up to cut_probe m every
    # cut_step m, steeper than scarp_min_slope, fitted over cut_fit_len m. The shift is capped at
    # cut_max_shift m either way. False = start at the solved бровка as before.
    start_on_cut_extension: bool = True
    # Connector + apron straight down the fill slope (killer.build_killer_fall, user 2026-11-11, Arhyz
    # scheme): the axis bends at the бровка насыпи and goes along the trasse normal toward the fill side.
    # False = the old connector on the extended skewed ditch line (build_killer).
    connector_along_fall_line: bool = True
    # build_killer_fall apron: starts at the подошва, apron_len m long past it (scheme 2026-11-16: ~1.19;
    # ditch_09 builds the solid from the start point + direction, its length comes from the section)
    apron_len: float = 1.2
    # Connector bottom down to the natural ground (user scheme 2026-11-16, profile along the ditch): one
    # straight line from the main ditch end, connector_depth_toe (0.3) PERPENDICULAR to the slope under its
    # surface at the chamfer start, ending where it meets ground_surface_name under the fill
    # (killer.exit_line); the apron starts there; ditch_09 cuts the top over the last chamfer_len m (along
    # the slope) from the slope surface down to that exit. On thin fill the exit lands well above the
    # подошва (geometry). False / ground not found -> the connector ends on the подошва on the surface.
    connector_to_ground: bool = True
    # trasse surface edge more than this above the natural ground = the corridor model is clipped: the
    # откос is extended past the edge (its last-metre slope) to find the exit; logged + marked by ditch_11
    surface_gap_tol: float = 0.1
    # a connector + apron only on a real откос насыпи: the surface must drop at least this much (m) from
    # the main ditch end (бровка) to the подошва; less (terrain rising or level, cut on both sides) -> the
    # ditch just ends at the бровка (user 2026-11-16)
    min_fill_drop: float = 0.5
    # Connector bottom per the scheme (user 2026-11-16, section 1-1, the slope surface as the reference):
    # from the main ditch end (ditch_depth under the surface) down to a bend chamfer_len m along the slope
    # before the подошва, connector_depth_toe (0.3) under the surface (vertical on the axis); from there it
    # rises to the подошва on the surface, where the apron starts. False = straight to the подошва.
    # OFF (user 2026-11-16: "не излом" -- the bottom stays straight, the TOP is cut instead, see above)
    connector_bend_before_toe: bool = False
    ground_surface_name: str = "Земля (новая)"
    connector_depth_toe: float = 0.3
    chamfer_len: float = 1.0
    cut_probe: float = 6.0
    cut_step: float = 0.25
    cut_fit_len: float = 2.0
    cut_max_shift: float = 2.0


# ─────────────────────────────────────────────────────────────────────────────
# SINGLE CONFIG for the whole ditch script set (ditch_01/03/04/05/06 + legacy
# ditch_core builder). Edit the alignment / surface names here ONCE before running
# any ditch script — they all read from this module.
# ─────────────────────────────────────────────────────────────────────────────
CONFIG = CrossDitchParams(
    alignment_name="Трасса 1С",
    surface_name="1С коридор 5",
    # Arhyz trench scheme (type 1): depth 0.4 -> top 1.2 with bottom 0.4 and 1:1 slopes (ditch_09)
    ditch_depth=0.4,
    # ~20 ‰ target (user 2026-11-11): narrow band around 0.02 instead of the 0.02-0.04 default
    slope_min=0.018,
    slope_max=0.022,
)

# Human canal label (e.g. "1а") written into every ditch property set so each
# ditch records which canal it belongs to. Used as the DEFAULT trasse for ditches
# drawn on a base ditch layer (no suffix); see trasse_for_layer below.
CANAL = "1С"

# Cross-ditch base layer (the main run; the refresh derives the trasse from its
# suffix the same way it does for the longitudinal SOURCE_LAYER).
CROSS_DITCH_LAYER = "inf_md_ditch"


def trasse_for_layer(layer: str, base: str, default: str = CANAL) -> Optional[str]:
    """Trasse (canal) label encoded as a suffix on a ditch layer name.

    One drawing holds ditches for many canals. Instead of a single global CANAL,
    each canal's ditches are moved onto their own layer named `<base>_<trasse>`
    (e.g. inf_ct_toe_1в → "1в"); ditches left on the bare `base` layer take the
    `default` (CANAL). The volume refresh reads this per ditch so the ведомость
    groups quantities by canal without any code edit when a new trasse appears.

    Returns the trasse string, or None if `layer` is neither `base` nor a
    `base_<...>` layer (i.e. not a ditch layer of this type).
    """
    if layer == base:
        return default
    prefix = base + "_"
    if layer.startswith(prefix):
        suffix = layer[len(prefix) :].strip()
        return suffix or default
    return None


def layer_for_trasse(base: str, canal: str) -> str:
    """Inverse of trasse_for_layer: the layer a canal's ditches are drawn on.

    The build step routes each run's geometry onto `<base>_<canal>` so the refresh's
    suffix isolation can tell canals apart; a blank canal falls back to the bare base
    layer (the default bucket). Must stay an exact inverse of trasse_for_layer — both
    use the single `_` separator — or the refresh would mis-group quantities.
    """
    canal = (canal or "").strip()
    return f"{base}_{canal}" if canal else base


# Cut-toe line (ditch_01_draw_cut_toe): min scarp rise (m) that counts a bank as
# a cut side (откос выемки).
CUT_EPS = 0.3

# Longitudinal ditch (ditch_03_build_long): user's 2D polylines live on this layer;
# the 3D ditch bottom is draped DROP metres below the trasse surface.
SOURCE_LAYER = "inf_ct_toe"
DROP = 0.46

# Elevation band split for the ведомости (ditch_06_report_*): quantities are reported
# separately below and at/above this surface elevation (m). A ditch is classified by
# its нагорный (highest) end, so a ditch that crosses the boundary counts entirely in
# the at/above band. Edit here once — both cross + long reports read it.
ELEV_SPLIT = 2500.0
