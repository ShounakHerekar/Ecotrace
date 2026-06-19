"""
Carbon footprint calculation engine for the EcoSphere Edge AI platform.

Computes static carbon emissions from anonymous telemetry data using
EPA-sourced emission factors, generates transparent math audits, and
provides regional deviation comparisons and human-readable equivalents.

All emission factors are sourced from:
- US EPA GHG Equivalencies Calculator
- IEA Global Energy & CO2 Status Report
- DEFRA Greenhouse Gas Conversion Factors
"""

import logging
from typing import Dict, Final, List, Tuple

from app.core.config import settings
from app.core.constants import (
    DIET_DAILY_CO2E,
    KG_CO2_PER_FLIGHT_MILE,
    KG_CO2_PER_SMARTPHONE_CHARGE,
    KG_CO2_PER_STREAMING_HOUR,
    KG_CO2_PER_TREE_YEAR,
    SPEND_CATEGORY_LABELS,
    TRANSPORT_MODE_LABELS,
)
from app.models.schemas import CarbonEquivalents, TelemetryPayload

__all__ = [
    "calculate_carbon_footprint",
    "get_regional_deviation",
    "compute_carbon_equivalents",
    "compute_diet_impact",
]

logger = logging.getLogger(__name__)

# Type alias for calculator return
CarbonResult = Tuple[float, List[str]]


# ---------------------------------------------------------------------------
# O(1) Emission Factor Lookup Tables (dict vs if/elif chains)
# ---------------------------------------------------------------------------

def _build_transport_factors() -> Dict[str, float]:
    """Build the transport emission factor lookup table.

    Returns:
        Dictionary mapping transport mode to kg CO2e per mile.
    """
    return {
        "drive_gas": settings.CO2E_DRIVE_GAS,
        "drive_ev": settings.CO2E_DRIVE_EV,
        "bus": settings.CO2E_BUS,
        "rail": settings.CO2E_RAIL,
        "walk_bike": settings.CO2E_WALK_BIKE,
    }


def _build_spend_factors() -> Dict[str, float]:
    """Build the spend emission factor lookup table.

    Returns:
        Dictionary mapping spend category to kg CO2e per USD.
    """
    return {
        "food": settings.CO2E_SPEND_FOOD,
        "clothing": settings.CO2E_SPEND_CLOTHING,
        "fuel": settings.CO2E_SPEND_FUEL,
        "general": settings.CO2E_SPEND_GENERAL,
    }


# Pre-compute at module load for efficiency
_TRANSPORT_FACTORS: Final[Dict[str, float]] = _build_transport_factors()
_SPEND_FACTORS: Final[Dict[str, float]] = _build_spend_factors()


# ---------------------------------------------------------------------------
# Core Calculator
# ---------------------------------------------------------------------------

def calculate_carbon_footprint(telemetry: TelemetryPayload) -> CarbonResult:
    """Compute the carbon footprint from a telemetry payload.

    Uses emission factor constants and O(1) dictionary lookups to
    calculate CO2e for transport, energy, digital, and spend categories.
    Each emission source is documented in the returned audit trail.

    Args:
        telemetry: Anonymous telemetry payload with activity metrics.

    Returns:
        A tuple of ``(total_co2_kg, audit_trail_list)`` where
        ``total_co2_kg`` is rounded to 2 decimal places and
        ``audit_trail_list`` contains human-readable calculation steps.

    Example:
        >>> payload = TelemetryPayload(distance_miles=10.0, transport_mode="drive_gas")
        >>> total, audit = calculate_carbon_footprint(payload)
        >>> total
        3.6
        >>> audit[0]
        'Transport: 10.0 miles via gasoline vehicle (0.36 kg CO2e/mi) = 3.60 kg CO2e'
    """
    audit: List[str] = []
    total = 0.0

    # 1. Transport emissions (O(1) dict lookup)
    total = _add_transport_emissions(telemetry, total, audit)

    # 2. Electricity emissions
    total = _add_electricity_emissions(telemetry, total, audit)

    # 3. Gasoline combustion emissions
    total = _add_gasoline_emissions(telemetry, total, audit)

    # 4. Digital carbon footprint
    total = _add_digital_emissions(telemetry, total, audit)

    # 5. Consumption spend emissions (O(1) dict lookup)
    total = _add_spend_emissions(telemetry, total, audit)

    if not audit:
        audit.append(
            "No active telemetry detected for this period. "
            "Base footprint is 0.00 kg CO2e."
        )

    return round(total, 2), audit


def _add_transport_emissions(
    telemetry: TelemetryPayload,
    total: float,
    audit: List[str],
) -> float:
    """Calculate and append transport emissions to the audit."""
    dist = telemetry.distance_miles
    if dist > 0:
        mode = telemetry.transport_mode.lower()
        factor = _TRANSPORT_FACTORS.get(mode, 0.0)
        label = TRANSPORT_MODE_LABELS.get(mode, "unknown transit")
        co2 = dist * factor
        total += co2
        audit.append(
            f"Transport: {dist:.1f} miles via {label} "
            f"({factor:.2f} kg CO2e/mi) = {co2:.2f} kg CO2e"
        )
    return total


def _add_electricity_emissions(
    telemetry: TelemetryPayload,
    total: float,
    audit: List[str],
) -> float:
    """Calculate and append electricity emissions to the audit."""
    kwh = telemetry.electricity_kwh
    if kwh > 0:
        co2 = kwh * settings.CO2E_ELECTRICITY_KWH
        total += co2
        audit.append(
            f"Electricity: {kwh:.1f} kWh consumed "
            f"({settings.CO2E_ELECTRICITY_KWH:.2f} kg CO2e/kWh) = {co2:.2f} kg CO2e"
        )
    return total


def _add_gasoline_emissions(
    telemetry: TelemetryPayload,
    total: float,
    audit: List[str],
) -> float:
    """Calculate and append gasoline combustion emissions to the audit."""
    liters = telemetry.gas_liters
    if liters > 0:
        co2 = liters * settings.CO2E_GAS_LITER
        total += co2
        audit.append(
            f"Gasoline combustion: {liters:.1f} liters "
            f"({settings.CO2E_GAS_LITER:.2f} kg CO2e/L) = {co2:.2f} kg CO2e"
        )
    return total


def _add_digital_emissions(
    telemetry: TelemetryPayload,
    total: float,
    audit: List[str],
) -> float:
    """Calculate and append digital emissions to the audit."""
    gb = telemetry.digital_gb
    if gb > 0:
        co2 = gb * settings.CO2E_DIGITAL_GB
        total += co2
        audit.append(
            f"Digital carbon: {gb:.1f} GB data transferred "
            f"({settings.CO2E_DIGITAL_GB:.3f} kg CO2e/GB) = {co2:.2f} kg CO2e"
        )
    return total


def _add_spend_emissions(
    telemetry: TelemetryPayload,
    total: float,
    audit: List[str],
) -> float:
    """Calculate and append consumption spend emissions to the audit."""
    spend = telemetry.spend_dollars
    if spend > 0:
        cat = telemetry.spend_category.lower()
        factor = _SPEND_FACTORS.get(cat, settings.CO2E_SPEND_GENERAL)
        label = SPEND_CATEGORY_LABELS.get(cat, "general shopping")
        co2 = spend * factor
        total += co2
        audit.append(
            f"Spend: ${spend:.2f} on {label} "
            f"({factor:.2f} kg CO2e/$) = {co2:.2f} kg CO2e"
        )
    return total


# ---------------------------------------------------------------------------
# Carbon Equivalents
# ---------------------------------------------------------------------------

def compute_carbon_equivalents(carbon_score_kg: float) -> CarbonEquivalents:
    """Convert a raw carbon score into human-readable equivalents.

    Args:
        carbon_score_kg: Total carbon footprint in kg CO2e.

    Returns:
        ``CarbonEquivalents`` model with trees, flights, streaming,
        and smartphone charge comparisons.

    Example:
        >>> eq = compute_carbon_equivalents(21.77)
        >>> eq.trees_needed_annual
        1.0
    """
    return CarbonEquivalents(
        trees_needed_annual=round(carbon_score_kg / KG_CO2_PER_TREE_YEAR, 2),
        equivalent_flight_miles=round(carbon_score_kg / KG_CO2_PER_FLIGHT_MILE, 1),
        equivalent_streaming_hours=round(carbon_score_kg / KG_CO2_PER_STREAMING_HOUR, 1),
        equivalent_smartphone_charges=round(carbon_score_kg / KG_CO2_PER_SMARTPHONE_CHARGE, 1),
    )


# ---------------------------------------------------------------------------
# Diet Impact
# ---------------------------------------------------------------------------

def compute_diet_impact(diet_type: str) -> str:
    """Generate a contextual note about diet-based carbon emissions.

    Args:
        diet_type: User's dietary preference (e.g. ``omnivore``, ``vegan``).

    Returns:
        A human-readable string comparing the user's diet to alternatives.
    """
    daily_co2 = DIET_DAILY_CO2E.get(diet_type, DIET_DAILY_CO2E["omnivore"])
    weekly_co2 = round(daily_co2 * 7, 1)

    if diet_type == "omnivore":
        savings = round((daily_co2 - DIET_DAILY_CO2E["vegetarian"]) * 7, 1)
        return (
            f"Your omnivore diet produces ~{weekly_co2} kg CO2e/week. "
            f"Switching to vegetarian could save ~{savings} kg CO2e/week."
        )
    elif diet_type == "vegetarian":
        savings = round((daily_co2 - DIET_DAILY_CO2E["vegan"]) * 7, 1)
        return (
            f"Your vegetarian diet produces ~{weekly_co2} kg CO2e/week — "
            f"already {round((1 - daily_co2 / DIET_DAILY_CO2E['omnivore']) * 100)}% "
            f"lower than omnivore. Going vegan saves ~{savings} kg CO2e more."
        )
    elif diet_type == "vegan":
        reduction = round((1 - daily_co2 / DIET_DAILY_CO2E["omnivore"]) * 100)
        return (
            f"Your vegan diet produces ~{weekly_co2} kg CO2e/week — "
            f"{reduction}% lower than omnivore. Excellent choice!"
        )
    else:
        return (
            f"Your {diet_type} diet produces ~{weekly_co2} kg CO2e/week."
        )


# ---------------------------------------------------------------------------
# Regional Deviation Comparison
# ---------------------------------------------------------------------------

REGIONAL_AVERAGE_BASELINES: Final[Dict[str, Dict[str, float]]] = {
    "US-East-eGRID": {
        "transport_miles": 210.0,
        "electricity_kwh": 200.0,
        "digital_gb": 35.0,
        "spend_dollars": 250.0,
        "total_co2_kg": 175.0,
    },
    "US-National": {
        "transport_miles": 200.0,
        "electricity_kwh": 180.0,
        "digital_gb": 30.0,
        "spend_dollars": 220.0,
        "total_co2_kg": 160.0,
    },
    "EU-Average": {
        "transport_miles": 120.0,
        "electricity_kwh": 100.0,
        "digital_gb": 25.0,
        "spend_dollars": 180.0,
        "total_co2_kg": 95.0,
    },
}


def get_regional_deviation(
    region_zip: str,
    telemetry: TelemetryPayload,
) -> Dict[str, object]:
    """Compare telemetry footprint against regional weekly averages.

    Scales daily telemetry values by 7 to compare against weekly
    regional baselines, returning percentage deviations.

    Args:
        region_zip: Region identifier to look up baselines.
        telemetry: Daily telemetry payload.

    Returns:
        Dictionary containing the matched region, baseline averages,
        and scaled weekly deviation percentages.

    Example:
        >>> result = get_regional_deviation("US-National", payload)
        >>> result["scaled_weekly_deviations_pct"]["transport_pct"]
        -65.0
    """
    region = region_zip if region_zip in REGIONAL_AVERAGE_BASELINES else "US-National"
    baselines = REGIONAL_AVERAGE_BASELINES[region]

    deviations: Dict[str, float] = {}

    # Transport deviation (daily → weekly via *7)
    avg_miles = baselines["transport_miles"]
    user_miles = telemetry.distance_miles * 7
    deviations["transport_pct"] = _safe_deviation_pct(user_miles, avg_miles)

    # Electricity deviation
    avg_kwh = baselines["electricity_kwh"]
    user_kwh = telemetry.electricity_kwh * 7
    deviations["electricity_pct"] = _safe_deviation_pct(user_kwh, avg_kwh)

    # Digital deviation
    avg_gb = baselines["digital_gb"]
    user_gb = telemetry.digital_gb * 7
    deviations["digital_pct"] = _safe_deviation_pct(user_gb, avg_gb)

    return {
        "region_matched": region,
        "weekly_baseline_averages": baselines,
        "scaled_weekly_deviations_pct": deviations,
    }


def _safe_deviation_pct(user_value: float, avg_value: float) -> float:
    """Compute percentage deviation safely, avoiding division by zero.

    Args:
        user_value: The user's scaled value.
        avg_value: The regional average value.

    Returns:
        Rounded percentage deviation (positive = above average).
    """
    if avg_value <= 0:
        return 0.0
    return round(((user_value - avg_value) / avg_value) * 100, 1)
