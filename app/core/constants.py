"""
Named constants for the EcoSphere Edge AI platform.

Centralizes all domain-specific constants, valid enumeration values,
and application metadata to eliminate magic strings and numbers
throughout the codebase.
"""

from typing import Final, Dict

__all__ = [
    "VALID_TRANSPORT_MODES",
    "VALID_SPEND_CATEGORIES",
    "VALID_DIET_TYPES",
    "VALID_COMMUTE_METHODS",
    "VALID_LOG_TYPES",
    "VALID_LLM_PROVIDERS",
    "TRANSPORT_MODE_LABELS",
    "SPEND_CATEGORY_LABELS",
    "DEFAULT_CACHE_TTL_SECONDS",
    "MAX_CACHE_SIZE",
    "MAX_TELEMETRY_HISTORY",
    "MAX_REQUESTS_PER_MINUTE",
    "MAX_CONCURRENT_LLM_CALLS",
    "KG_CO2_PER_TREE_YEAR",
    "KG_CO2_PER_FLIGHT_MILE",
    "KG_CO2_PER_STREAMING_HOUR",
    "KG_CO2_PER_SMARTPHONE_CHARGE",
    "APP_TITLE",
    "APP_DESCRIPTION",
    "APP_VERSION",
]

# ---------------------------------------------------------------------------
# Transport Modes
# ---------------------------------------------------------------------------
TRANSPORT_DRIVE_GAS: Final[str] = "drive_gas"
TRANSPORT_DRIVE_EV: Final[str] = "drive_ev"
TRANSPORT_BUS: Final[str] = "bus"
TRANSPORT_RAIL: Final[str] = "rail"
TRANSPORT_WALK_BIKE: Final[str] = "walk_bike"

VALID_TRANSPORT_MODES: Final[frozenset] = frozenset({
    TRANSPORT_DRIVE_GAS,
    TRANSPORT_DRIVE_EV,
    TRANSPORT_BUS,
    TRANSPORT_RAIL,
    TRANSPORT_WALK_BIKE,
})

TRANSPORT_MODE_LABELS: Final[Dict[str, str]] = {
    TRANSPORT_DRIVE_GAS: "gasoline vehicle",
    TRANSPORT_DRIVE_EV: "electric vehicle",
    TRANSPORT_BUS: "public bus",
    TRANSPORT_RAIL: "train/metro",
    TRANSPORT_WALK_BIKE: "walking/cycling",
}

# ---------------------------------------------------------------------------
# Spend Categories
# ---------------------------------------------------------------------------
SPEND_FOOD: Final[str] = "food"
SPEND_CLOTHING: Final[str] = "clothing"
SPEND_FUEL: Final[str] = "fuel"
SPEND_GENERAL: Final[str] = "general"

VALID_SPEND_CATEGORIES: Final[frozenset] = frozenset({
    SPEND_FOOD,
    SPEND_CLOTHING,
    SPEND_FUEL,
    SPEND_GENERAL,
})

SPEND_CATEGORY_LABELS: Final[Dict[str, str]] = {
    SPEND_FOOD: "food & dining",
    SPEND_CLOTHING: "apparel & fast fashion",
    SPEND_FUEL: "direct fuel purchase",
    SPEND_GENERAL: "general shopping",
}

# ---------------------------------------------------------------------------
# Diet Types
# ---------------------------------------------------------------------------
DIET_OMNIVORE: Final[str] = "omnivore"
DIET_VEGETARIAN: Final[str] = "vegetarian"
DIET_VEGAN: Final[str] = "vegan"
DIET_PESCATARIAN: Final[str] = "pescatarian"

VALID_DIET_TYPES: Final[frozenset] = frozenset({
    DIET_OMNIVORE,
    DIET_VEGETARIAN,
    DIET_VEGAN,
    DIET_PESCATARIAN,
})

# Daily diet emissions in kg CO2e (average per-person per-day)
DIET_DAILY_CO2E: Final[Dict[str, float]] = {
    DIET_OMNIVORE: 7.19,
    DIET_VEGETARIAN: 3.81,
    DIET_VEGAN: 2.89,
    DIET_PESCATARIAN: 3.91,
}

# ---------------------------------------------------------------------------
# Commute Methods
# ---------------------------------------------------------------------------
COMMUTE_DRIVE_GAS: Final[str] = "drive_gas"
COMMUTE_DRIVE_EV: Final[str] = "drive_ev"
COMMUTE_TRANSIT: Final[str] = "transit"
COMMUTE_WALK_BIKE: Final[str] = "walk_bike"
COMMUTE_WFH: Final[str] = "wfh"

VALID_COMMUTE_METHODS: Final[frozenset] = frozenset({
    COMMUTE_DRIVE_GAS,
    COMMUTE_DRIVE_EV,
    COMMUTE_TRANSIT,
    COMMUTE_WALK_BIKE,
    COMMUTE_WFH,
})

# ---------------------------------------------------------------------------
# Log Types for Privacy Parsing
# ---------------------------------------------------------------------------
LOG_TYPE_SMS: Final[str] = "sms"
LOG_TYPE_LOCATION: Final[str] = "location"
LOG_TYPE_NETWORK: Final[str] = "network"

VALID_LOG_TYPES: Final[frozenset] = frozenset({
    LOG_TYPE_SMS,
    LOG_TYPE_LOCATION,
    LOG_TYPE_NETWORK,
})

# ---------------------------------------------------------------------------
# LLM Provider Configuration
# ---------------------------------------------------------------------------
LLM_PROVIDER_GEMINI: Final[str] = "gemini"
LLM_PROVIDER_OPENAI: Final[str] = "openai"

VALID_LLM_PROVIDERS: Final[frozenset] = frozenset({
    LLM_PROVIDER_GEMINI,
    LLM_PROVIDER_OPENAI,
})

# ---------------------------------------------------------------------------
# Performance & Resource Limits
# ---------------------------------------------------------------------------
DEFAULT_CACHE_TTL_SECONDS: Final[float] = 600.0
MAX_CACHE_SIZE: Final[int] = 128
MAX_TELEMETRY_HISTORY: Final[int] = 50
MAX_REQUESTS_PER_MINUTE: Final[int] = 60
MAX_CONCURRENT_LLM_CALLS: Final[int] = 5
LLM_REQUEST_TIMEOUT_SECONDS: Final[float] = 30.0

# ---------------------------------------------------------------------------
# Carbon Equivalents (for human-readable comparisons)
# ---------------------------------------------------------------------------
KG_CO2_PER_TREE_YEAR: Final[float] = 21.77
"""Kilograms of CO2 absorbed by one mature tree per year (EPA estimate)."""

KG_CO2_PER_FLIGHT_MILE: Final[float] = 0.255
"""Kilograms of CO2 per passenger mile on a domestic flight."""

KG_CO2_PER_STREAMING_HOUR: Final[float] = 0.036
"""Kilograms of CO2 per hour of HD video streaming."""

KG_CO2_PER_SMARTPHONE_CHARGE: Final[float] = 0.008
"""Kilograms of CO2 per full smartphone charge cycle."""

# ---------------------------------------------------------------------------
# Application Metadata
# ---------------------------------------------------------------------------
APP_TITLE: Final[str] = "EcoSphere Edge AI Backend"
APP_DESCRIPTION: Final[str] = (
    "Privacy-focused carbon tracking backend & simulated edge LLM "
    "analytics engine. Helps individuals understand, track, and reduce "
    "their carbon footprint through simple actions and personalized insights."
)
APP_VERSION: Final[str] = "2.0.0"
APP_CONTACT: Final[Dict[str, str]] = {
    "name": "EcoSphere Development Team",
    "url": "https://github.com/ecosphere-edge-ai",
}
