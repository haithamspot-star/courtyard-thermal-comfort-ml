# -*- coding: utf-8 -*-
"""Single source of truth for every physical parameter of the Teaching Staff Housing comfort simulation.

Used by ALL parts of the project, so the same values apply everywhere:
  * Grasshopper definition (simulation/gh/staff_designer.py, staff_prep.py)
  * headless batch simulator (simulation/sim_staff.py)
  * documents (tutorial/build_parameters_pdf.py, paper/build_paper.py)
Pure Python: runs in CPython 3 and Rhino/Grasshopper IronPython 2.7.

Sources (S = standard, L = literature, A = modelling assumption of this study):
  UTCI                 Broede et al. 2012, Int J Biometeorol 56:481-494 (operational procedure)          S
  SolarCal             ANSI/ASHRAE Standard 55, Normative Appendix C; Arens et al. 2015                  S
  wind profile         ASHRAE Handbook - Fundamentals, ch. 24 (Airflow around buildings)                 S
  albedo               LBNL Heat Island Group (asphalt), Oke 1987 (grass, water)                         L
  tree crowns          Konarska et al. 2014 (1.3-5.3 % direct transmissivity when in leaf) -> opaque     L
  surface temperature  simplified energy balance (ground), fixed excess (walls, water)                   A
"""
from __future__ import division

# ---------------------------------------------------------------- time
MONTH, DAY = 7, 15                   # design day: 15 July (hottest month of the TMYx file)
HOURS = list(range(8, 19))           # 08:00-18:00 inclusive (11 hours of outdoor use, sun up)
PEAK_HOUR = 14
EPW_NAME = "EGY_IK_Alexandria-Nozha.Intl.AP.623180_TMYx.2009-2023.epw"

# ---------------------------------------------------------------- person (ASHRAE 55 App. C / Ladybug defaults)
HUMAN_HEIGHT = 1.8                   # m, standing adult; with one sample point Ladybug tests the body mid-height
POSTURE = "standing"                 # effective radiation area fraction feff = 0.725
SHARP = 135                          # deg, solar horizontal angle relative to the front of the person
BODY_ABSORPTIVITY = 0.7              # short-wave, average skin + medium clothing (ASHRAE 55 Table C-2)
BODY_EMISSIVITY = 0.95               # long-wave


def sample_height(height=HUMAN_HEIGHT):
    """Height of the ray-test point above the ground (Ladybug Human to Sky Relation, one point)."""
    return height / 100.0 + height / 2.0


# ---------------------------------------------------------------- UTCI heat-stress classes (Broede et al. 2012)
UTCI_CLASSES = [(-1e9, 9.0, "cold stress"), (9.0, 26.0, "no thermal stress"), (26.0, 32.0, "moderate heat stress"),
                (32.0, 38.0, "strong heat stress"), (38.0, 46.0, "very strong heat stress"),
                (46.0, 1e9, "extreme heat stress")]

# ---------------------------------------------------------------- wind
MET_EXPONENT, MET_BL = 0.14, 270.0   # weather station: open terrain (airport)        ASHRAE Fundamentals ch. 24
SITE_EXPONENT, SITE_BL = 0.33, 460.0 # site: large city centre                        ASHRAE Fundamentals ch. 24
MET_HEIGHT = 10.0                    # m, anemometer height of the EPW wind
PERSON_WIND_HEIGHT = 1.5             # m, height at which the person feels the wind
PERSON_WIND_SCALE = 1.0              # sensitivity runs only (0.5 = sheltered person)
EVAP_AIR_DT = 0.0                    # K, evaporative air cooling over grass and ponds (sensitivity runs only)
UTCI_WIND_FACTOR = 1.5               # UTCI '10 m' wind = 1.5 x wind at the person (UTCI definition)
UTCI_WIND_MIN = 0.5                  # m/s, lower validity limit of the UTCI polynomial


def site_wind_factor():
    """Wind at the person / EPW 10 m wind (ASHRAE power-law profile, airport -> city centre)."""
    return (MET_BL / MET_HEIGHT) ** MET_EXPONENT * (PERSON_WIND_HEIGHT / SITE_BL) ** SITE_EXPONENT


def person_wind(v10):
    return v10 * site_wind_factor() * PERSON_WIND_SCALE


def utci_wind(v10):
    """Wind speed to feed UTCI (10 m equivalent of the wind at the person, clipped to the UTCI range)."""
    return max(UTCI_WIND_MIN, UTCI_WIND_FACTOR * person_wind(v10))


# ---------------------------------------------------------------- ground
ALB_ASPHALT = 0.12                   # aged asphalt (0.10-0.18, LBNL): parking bays and aisles, existing site
ALB_GRASS = 0.25                     # irrigated lawn (Oke 1987: 0.16-0.26; Ladybug ground default 0.25)
ALB_WATER = 0.07                     # open water, high sun (Oke 1987: 0.03-0.10)
GROUND_H = 42.0                      # W/m2K, loss coefficient of sunlit hard ground (fit to Athens field data, Eq. 1a)
GROUND_SHADE_DT = -0.5               # K, shaded hard ground relative to air (Eq. 1a)
GRASS_FACTOR = 0.15                  # grass surface warms 15 % as much as dry ground (Eq. 1b)
WATER_DT = -2.2                      # K, water surface relative to air (Eq. 1c)
FACADE_ALB = 0.27                    # concrete facade albedo (Eq. 1d)
FACADE_GROUND_REFL = 0.2             # ground reflectance seen by facades
FACADE_FIXED_DT = -999.0             # if > -900, facade temperature = air + this value (sensitivity runs only)
WALL_DT = 4.0                        # K, fallback facade excess when no irradiance is given

HARD_KINDS = ("paving", "apron", "parking")


def cell_albedo(kind, paving_albedo):
    """Short-wave reflectance of one ground cell (generator kinds: apron, paving, parking, grass, water)."""
    if kind == "grass":
        return ALB_GRASS
    if kind == "water":
        return ALB_WATER
    if kind == "parking":
        return ALB_ASPHALT
    return paving_albedo


def thermal_kind(kind):
    """Ground behaviour class used by the surface-temperature model."""
    return kind if kind in ("grass", "water") else "paving"


def ground_temp(kind, ta, ghi, albedo, sun):
    """Ground surface temperature (C), Eqs. 1a-1c. kind: grass / water / anything else = hard ground."""
    if kind == "water":
        return ta + WATER_DT
    if kind == "grass":
        return ta + sun * GRASS_FACTOR * (1.0 - ALB_GRASS) * ghi / GROUND_H
    sunlit = (1.0 - albedo) * ghi / GROUND_H
    return ta + GROUND_SHADE_DT + sun * (sunlit - GROUND_SHADE_DT)


FACADE_NORMALS = ((0.0, 1.0), (1.0, 0.0), (0.0, -1.0), (-1.0, 0.0))   # N, E, S, W (y = north)


def facade_temp(ta, dni, dhi, ghi, vec):
    """Mean facade temperature (C), Eq. 1d: quarter of the four orientations, each with direct + isotropic diffuse
    + ground-reflected irradiance on a vertical surface; shading by neighbouring buildings is not modelled."""
    if FACADE_FIXED_DT > -900.0:
        return ta + FACADE_FIXED_DT
    tot = 0.0
    for nx, ny in FACADE_NORMALS:
        cos_i = max(0.0, vec[0] * nx + vec[1] * ny)
        tot += dni * cos_i + 0.5 * dhi + 0.5 * FACADE_GROUND_REFL * ghi
    return ta + 0.25 * (1.0 - FACADE_ALB) * tot / GROUND_H


def surrounding_temp(kind, ta, ghi, albedo, sun, svf, tw=None):
    """Temperature of the surfaces around the person (C): ground 0.5, facades 0.5 x (1 - sky view)."""
    tg = ground_temp(kind, ta, ghi, albedo, sun)
    if tw is None:
        tw = ta + WALL_DT
    wg, ww = 0.5, 0.5 * (1.0 - svf)
    return (wg * tg + ww * tw) / (wg + ww)


# ---------------------------------------------------------------- vegetation and shade structures
TREE_BASE = 3.0                      # m, crown base above ground
TRUNK_RADIUS = 0.25                  # m
TREE_TRANSMISSIVITY = 0.0            # crowns opaque (leafy crowns pass 1.3-5.3 % of direct sun, Konarska et al. 2014)
CANOPY_TRANSMISSIVITY = 0.0          # pergolas and parking canopies opaque

# ---------------------------------------------------------------- test points
GRID_STEP_GH = 2                     # m, default spacing in the Grasshopper definition
GRID_STEP_BATCH = 1                  # m, spacing of the batch simulation (area-weighted results)

# ---------------------------------------------------------------- obstacle geometry for the sun / sky ray test
TRUNKS_IN_RAY_TEST = False           # trunks hide < 0.1 % of the sky; left out so that a test point that falls on a
                                     # trunk position is not artificially enclosed
CROWN_MESH = (24, 12)                # facets around / vertical of the crown mesh used in Grasshopper
CROWN_MESH_SCALE = 1.006             # radius factor that gives the faceted crown the silhouette of the true sphere
