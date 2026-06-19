"""
Pydantic data models and schemas for the EcoSphere Edge AI platform.

Defines all request/response contracts for the API including:
- Raw client log inputs and privacy parsing results
- Anonymous telemetry payloads
- Baseline user profiles
- AI-generated insight responses with carbon equivalents
"""

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.constants import (
    VALID_COMMUTE_METHODS,
    VALID_DIET_TYPES,
    VALID_LOG_TYPES,
    VALID_SPEND_CATEGORIES,
    VALID_TRANSPORT_MODES,
)

__all__ = [
    "RawClientLogInput",
    "LocalParsingResult",
    "TelemetryPayload",
    "BaselineProfile",
    "InsightRequest",
    "MicroChallenge",
    "EdgeInsightResponse",
    "CarbonEquivalents",
    "HealthCheckResponse",
]


# ---------------------------------------------------------------------------
# Raw Simulation Schemas
# ---------------------------------------------------------------------------

class RawClientLogInput(BaseModel):
    """Represents unparsed client-side logs before PII scrubbing.

    Attributes:
        log_type: Type of raw log — ``sms``, ``location``, or ``network``.
        content: Raw text data potentially containing PII and numeric metrics.
    """

    log_type: Literal["sms", "location", "network"] = Field(
        ...,
        description="Type of raw log: 'sms', 'location', or 'network'",
        json_schema_extra={"examples": ["sms"]},
    )
    content: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Raw text data containing potential PII and numeric metrics",
        json_schema_extra={
            "examples": ["BOFA Alert: Spent $42.50 at Chevron on card ending in 4210."]
        },
    )

    @field_validator("log_type")
    @classmethod
    def validate_log_type(cls, value: str) -> str:
        """Normalize and validate log_type."""
        normalized = value.lower().strip()
        if normalized not in VALID_LOG_TYPES:
            raise ValueError(
                f"log_type must be one of {sorted(VALID_LOG_TYPES)}, got '{value}'."
            )
        return normalized

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "log_type": "sms",
                    "content": "BOFA Alert: Spent $42.50 at Chevron Gas Station on card ending in 4210.",
                }
            ]
        }
    }


class LocalParsingResult(BaseModel):
    """Output of the Local On-Device Privacy Parsing Layer.

    Contains the original content, PII-scrubbed version, and the
    extracted anonymous metric with its unit and category.
    """

    original_content: str = Field(
        ..., description="Original raw input text"
    )
    scrubbed_content: str = Field(
        ..., description="PII-scrubbed version of the input"
    )
    extracted_metric: float = Field(
        ..., ge=0.0, description="Extracted numeric metric value"
    )
    metric_unit: str = Field(
        ..., description="Unit of the extracted metric (USD, miles, GB, none)"
    )
    detected_category: str = Field(
        ..., description="Inferred carbon-relevant category"
    )


# ---------------------------------------------------------------------------
# Privacy-Scrubbed Telemetry Schemas (Sent to Backend)
# ---------------------------------------------------------------------------

class TelemetryPayload(BaseModel):
    """Anonymous numeric metrics gathered on-device and transmitted securely.

    All values default to zero, representing an inactive telemetry window.
    Negative values are rejected by ``ge=0.0`` constraints.
    """

    distance_miles: float = Field(
        default=0.0,
        ge=0.0,
        description="Distance travelled in miles",
    )
    transport_mode: Literal[
        "drive_gas", "drive_ev", "bus", "rail", "walk_bike"
    ] = Field(
        default="walk_bike",
        description="Transport mode used for the distance",
    )
    digital_gb: float = Field(
        default=0.0,
        ge=0.0,
        description="Internet data usage in gigabytes",
    )
    electricity_kwh: float = Field(
        default=0.0,
        ge=0.0,
        description="Electricity consumption in kilowatt-hours",
    )
    gas_liters: float = Field(
        default=0.0,
        ge=0.0,
        description="Gasoline combustion in liters",
    )
    spend_dollars: float = Field(
        default=0.0,
        ge=0.0,
        description="Spending amount in USD",
    )
    spend_category: Literal["food", "clothing", "fuel", "general"] = Field(
        default="general",
        description="Spending category for emission factor lookup",
    )

    @field_validator("transport_mode")
    @classmethod
    def validate_transport_mode(cls, value: str) -> str:
        """Normalize and validate transport_mode."""
        normalized = value.lower().strip()
        if normalized not in VALID_TRANSPORT_MODES:
            raise ValueError(
                f"transport_mode must be one of {sorted(VALID_TRANSPORT_MODES)}, "
                f"got '{value}'."
            )
        return normalized

    @field_validator("spend_category")
    @classmethod
    def validate_spend_category(cls, value: str) -> str:
        """Normalize and validate spend_category."""
        normalized = value.lower().strip()
        if normalized not in VALID_SPEND_CATEGORIES:
            raise ValueError(
                f"spend_category must be one of {sorted(VALID_SPEND_CATEGORIES)}, "
                f"got '{value}'."
            )
        return normalized

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "distance_miles": 15.5,
                    "transport_mode": "drive_gas",
                    "digital_gb": 1.2,
                    "electricity_kwh": 8.0,
                    "gas_liters": 0.0,
                    "spend_dollars": 42.50,
                    "spend_category": "fuel",
                }
            ]
        }
    }


class BaselineProfile(BaseModel):
    """Baseline user preferences and regional factors from onboarding.

    These values remain stable across sessions and are used to
    personalize AI-generated insights and regional comparisons.
    """

    region_zip: str = Field(
        default="US-National",
        min_length=1,
        description="Zip code or regional identifier for grid intensity",
    )
    diet_type: Literal[
        "omnivore", "vegetarian", "vegan", "pescatarian"
    ] = Field(
        default="omnivore",
        description="Dietary preference for diet-based emissions",
    )
    home_size_sqft: float = Field(
        default=1500.0,
        ge=0.0,
        description="Size of residence in square feet",
    )
    commute_method: Literal[
        "drive_gas", "drive_ev", "transit", "walk_bike", "wfh"
    ] = Field(
        default="drive_gas",
        description="Primary commute method",
    )

    @field_validator("diet_type")
    @classmethod
    def validate_diet_type(cls, value: str) -> str:
        """Normalize and validate diet_type."""
        normalized = value.lower().strip()
        if normalized not in VALID_DIET_TYPES:
            raise ValueError(
                f"diet_type must be one of {sorted(VALID_DIET_TYPES)}, "
                f"got '{value}'."
            )
        return normalized

    @field_validator("commute_method")
    @classmethod
    def validate_commute_method(cls, value: str) -> str:
        """Normalize and validate commute_method."""
        normalized = value.lower().strip()
        if normalized not in VALID_COMMUTE_METHODS:
            raise ValueError(
                f"commute_method must be one of {sorted(VALID_COMMUTE_METHODS)}, "
                f"got '{value}'."
            )
        return normalized


class InsightRequest(BaseModel):
    """Bundles baseline profile and recent telemetry for the AI engine."""

    baseline: BaselineProfile = Field(
        ..., description="User's stable baseline profile"
    )
    telemetry: TelemetryPayload = Field(
        ..., description="Recent anonymous telemetry window"
    )


# ---------------------------------------------------------------------------
# AI Insights Output Schemas
# ---------------------------------------------------------------------------

class MicroChallenge(BaseModel):
    """A personalized, gamified micro-challenge to reduce carbon emissions.

    Each challenge includes a catchy title, actionable description,
    and quantified potential savings to motivate the user.
    """

    title: str = Field(
        ..., min_length=1, description="Short catchy title of the challenge"
    )
    description: str = Field(
        ..., min_length=1, description="Actionable description of the challenge"
    )
    potential_co2_savings_kg: float = Field(
        ..., ge=0.0, description="Estimated CO2e savings in kilograms"
    )


class CarbonEquivalents(BaseModel):
    """Human-readable equivalents for a carbon score.

    Translates raw kg CO2e into relatable comparisons like
    tree-years absorbed, flight miles, and streaming hours.
    """

    trees_needed_annual: float = Field(
        ...,
        ge=0.0,
        description="Number of trees needed to offset this carbon for a year",
    )
    equivalent_flight_miles: float = Field(
        ...,
        ge=0.0,
        description="Equivalent domestic flight miles",
    )
    equivalent_streaming_hours: float = Field(
        ...,
        ge=0.0,
        description="Equivalent hours of HD video streaming",
    )
    equivalent_smartphone_charges: float = Field(
        ...,
        ge=0.0,
        description="Equivalent full smartphone charge cycles",
    )


class EdgeInsightResponse(BaseModel):
    """Structured carbon footprint analysis from the (simulated) Edge LLM.

    Contains the calculated carbon score, a transparent math audit,
    actionable reduction tips, a gamified micro-challenge, and
    human-readable carbon equivalents.
    """

    carbon_score_kg: float = Field(
        ..., ge=0.0, description="Carbon footprint in kg CO2e for the telemetry window"
    )
    calculation_audit: str = Field(
        ..., description="Step-by-step math breakdown of the carbon score"
    )
    actionable_tips: List[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Up to 5 high-impact, personalized 80/20 tips",
    )
    micro_challenge: MicroChallenge = Field(
        ..., description="A gamified micro-challenge for the user"
    )
    carbon_equivalents: Optional[CarbonEquivalents] = Field(
        default=None,
        description="Human-readable carbon equivalents (trees, flights, etc.)",
    )
    diet_impact_note: Optional[str] = Field(
        default=None,
        description="Contextual note about the user's diet-based emissions",
    )


# ---------------------------------------------------------------------------
# System Health Schemas
# ---------------------------------------------------------------------------

class HealthCheckResponse(BaseModel):
    """Response schema for the ``/health`` endpoint."""

    status: str = Field(default="healthy", description="Service health status")
    version: str = Field(..., description="Application version")
    llm_provider: str = Field(..., description="Configured LLM provider")
    llm_key_configured: bool = Field(
        ..., description="Whether an LLM API key is set"
    )
