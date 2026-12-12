# -*- coding: utf-8 -*-
"""
MPYY (Spatial Plans Construction Regulation / Mekansal Planlar Yapim Yonetmeligi)
Annex-2 (EK-2) Standards & Dynamic Area-Based Capacity Scaling Engine.
Author / Developer: Baran Adsuna (https://github.com/baranadsuna)
CRS Standard: EPSG:5253 (TUREF / TM30)

Pure Python module (zero QGIS/GUI dependencies) for headless testing and QgsTask safety.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

POPULATION_BRACKETS: Tuple[Tuple[float, float, str], ...] = (
    (0.0, 75000.0, "0–75,000"),
    (75001.0, 150000.0, "75,001–150,000"),
    (150001.0, 500000.0, "150,001–500,000"),
    (500001.0, float("inf"), "501,000+"),
)

# Official MPYY EK-2 facility standards across the 4 population brackets:
# m2_per_person: (0-75k, 75k-150k, 150k-500k, 501k+)
# min_unit_m2: minimum parcel area (m²) across the 4 population brackets
MPYY_PRESETS: Dict[str, Dict[str, object]] = {
    "custom": {
        "m2_per_person": (5.0, 5.0, 5.0, 5.0),
        "min_unit_m2": (500.0, 500.0, 500.0, 500.0),
        "default_radius_m": 500.0,
    },
    # Whole education category (kindergarten + primary + middle + high school), the EK-2
    # "Eğitim tesisleri alanı" total. Use it when the facility layer holds all school types.
    "education_total": {
        "m2_per_person": (6.5, 6.5, 6.6, 6.6),
        "min_unit_m2": (1500.0, 1500.0, 1500.0, 2000.0),
        "default_radius_m": 500.0,
    },
    "primary_school": {
        "m2_per_person": (2.0, 2.0, 2.0, 2.03),
        "min_unit_m2": (5000.0, 5000.0, 5000.0, 5000.0),
        "default_radius_m": 500.0,
    },
    "kindergarten": {
        "m2_per_person": (0.50, 0.50, 0.60, 0.63),
        "min_unit_m2": (1500.0, 1500.0, 1500.0, 2000.0),
        "default_radius_m": 500.0,
    },
    "middle_school": {
        "m2_per_person": (2.0, 2.0, 2.0, 2.0),
        "min_unit_m2": (6000.0, 6000.0, 6000.0, 6000.0),
        "default_radius_m": 1000.0,
    },
    "high_school": {
        "m2_per_person": (2.0, 2.0, 2.0, 2.0),
        "min_unit_m2": (6000.0, 6000.0, 6000.0, 6000.0),
        "default_radius_m": 2500.0,
    },
    "green_space": {
        "m2_per_person": (10.0, 10.0, 10.0, 10.0),
        "min_unit_m2": (1000.0, 1000.0, 1000.0, 1000.0),
        "default_radius_m": 500.0,
    },
    "health_asm": {
        "m2_per_person": (1.50, 1.50, 1.50, 1.60),
        "min_unit_m2": (750.0, 750.0, 750.0, 750.0),
        "default_radius_m": 500.0,
    },
    "worship_small": {
        "m2_per_person": (0.50, 0.50, 0.75, 0.75),
        "min_unit_m2": (1000.0, 1000.0, 1000.0, 1000.0),
        "default_radius_m": 250.0,
    },
    "worship_medium": {
        "m2_per_person": (0.50, 0.50, 0.75, 0.75),
        "min_unit_m2": (2500.0, 2500.0, 2500.0, 2500.0),
        "default_radius_m": 400.0,
    },
    "social_cultural": {
        "m2_per_person": (0.75, 1.00, 1.25, 1.50),
        "min_unit_m2": (1000.0, 1000.0, 1000.0, 1000.0),
        "default_radius_m": 500.0,
    },
}

TRAVEL_MODES: Dict[str, float] = {
    "walk": 4.8,
    "bike": 15.0,
    "drive": 30.0,
    "custom": 4.8,
}


def population_bracket_index(total_pop: float) -> int:
    """Maps total population to MPYY EK-2 bracket index (0..3)."""
    p = max(0.0, float(total_pop or 0.0))
    if p <= 75000.0:
        return 0
    if p <= 150000.0:
        return 1
    if p <= 500000.0:
        return 2
    return 3


def population_bracket_label(total_pop: float) -> str:
    """Returns human-readable MPYY EK-2 population bracket label."""
    return POPULATION_BRACKETS[population_bracket_index(total_pop)][2]


def preset_baseline(
    preset_key: str,
    total_pop: float,
    custom_ref_area: float = 500.0,
    custom_ref_cap: float = 100.0,
) -> Tuple[float, float, float]:
    """
    Computes baseline (ref_area_m2, ref_capacity, m2_per_person) for capacity scaling.
    """
    key = preset_key if preset_key in MPYY_PRESETS else "custom"
    if key == "custom":
        area = max(0.0, float(custom_ref_area or 0.0))
        cap = max(0.0, float(custom_ref_cap or 0.0))
        m2pp = (area / cap) if (area > 0.0 and cap > 0.0) else 0.0
        return area, cap, m2pp

    preset = MPYY_PRESETS[key]
    idx = population_bracket_index(total_pop)
    m2pp = float(preset["m2_per_person"][idx])
    ref_area = float(preset["min_unit_m2"][idx])
    ref_cap = (ref_area / m2pp) if m2pp > 0.0 else 0.0
    return ref_area, ref_cap, m2pp


def distribute_population_equal(
    n_features: int,
    total_population: float,
) -> Tuple[List[float], str]:
    """Splits total_population equally across all destination features (same count per block)."""
    n = int(n_features or 0)
    if n <= 0:
        return [], "none"
    tot = float(total_population or 0.0)
    if tot <= 0.0:
        return [0.0] * n, "none"
    return [tot / float(n)] * n, "equal_per_feature"


def distribute_population_by_field(
    field_values: List[float],
    total_population: float,
) -> Tuple[List[float], str]:
    """Scales per-block population field values so that they sum to total_population.

    Keeps the relative distribution given by the field (e.g. block population or
    residential floor area) instead of overwriting it with an equal split.
    """
    n = len(field_values)
    if n == 0:
        return [], "none"
    tot = float(total_population or 0.0)
    clean = [max(0.0, float(v or 0.0)) for v in field_values]
    s = sum(clean)
    if tot <= 0.0 or s <= 1e-9:
        return clean, "attribute_field"
    return [tot * (v / s) for v in clean], "field_scaled"


def adequacy_status(fca_score: float, tol: float = 1e-6) -> str:
    """Block adequacy from the 2SFCA score (served persons per person).

    score = sum_j (C_j / D_j) * w(d_ij), with C_j = area_j / (m²/person). A score of 1 means the
    facilities reachable from the block supply exactly the EK-2 standard for its population.
    """
    return "adequate" if float(fca_score or 0.0) >= 1.0 - tol else "inadequate"


def distribute_population_area_weighted(
    areas_m2: List[float],
    total_population: float,
) -> Tuple[List[float], str]:
    """
    Disaggregates total_population across residential/destination blocks proportionally
    to polygon area (m²). Falls back to equal distribution for zero-area point layers.
    """
    n = len(areas_m2)
    if n == 0:
        return [], "none"
    tot = float(total_population or 0.0)
    if tot <= 0.0:
        return [0.0] * n, "none"

    clean_areas = [max(0.0, float(a or 0.0)) for a in areas_m2]
    sum_area = sum(clean_areas)
    if sum_area > 1e-9:
        return [tot * (a / sum_area) for a in clean_areas], "area_weighted"

    equal_share = tot / float(n)
    return [equal_share] * n, "equal_points"


def scale_facility_capacity(
    area_m2: float,
    ref_area_m2: float,
    ref_capacity: float,
    explicit_cap: Optional[float] = None,
) -> float:
    """
    Computes dynamic capacity for a facility:
      - If explicit_cap > 0 (from attribute column), uses explicit_cap directly.
      - Else scales ref_capacity proportionally by polygon area (area_m2 / ref_area_m2).
      - Else (point facility with area_m2 == 0), uses ref_capacity directly.
    """
    if explicit_cap is not None and float(explicit_cap) > 0.0:
        return float(explicit_cap)
    cap = float(ref_capacity or 0.0)
    ref_a = float(ref_area_m2 or 0.0)
    if cap <= 0.0 or ref_a <= 0.0:
        return 0.0
    a = max(0.0, float(area_m2 or 0.0))
    if a > 0.0:
        return cap * (a / ref_a)
    return cap


def minutes_to_meters(minutes_list: List[float], speed_kmh: float) -> List[float]:
    """Converts travel-time intervals in minutes into metric network distances."""
    spd_m_per_min = max(0.1, float(speed_kmh or 4.8)) * 1000.0 / 60.0
    vals = []
    for m in minutes_list:
        mv = float(m)
        if mv > 0.0:
            vals.append(round(mv * spd_m_per_min, 3))
    return sorted(set(vals))
