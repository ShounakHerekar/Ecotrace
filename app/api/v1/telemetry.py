"""
Telemetry API routes for the EcoSphere Edge AI platform.

Provides endpoints for:
- Ingesting anonymous telemetry payloads (POST)
- Batch telemetry ingestion (POST)
- Generating AI-powered carbon insights (POST)
- Retrieving telemetry history (GET)
- Computing carbon equivalents (POST)
"""

import logging
from collections import deque
from typing import Dict, List

from fastapi import APIRouter, HTTPException, status

from app.core.constants import MAX_TELEMETRY_HISTORY
from app.models.schemas import (
    CarbonEquivalents,
    EdgeInsightResponse,
    InsightRequest,
    TelemetryPayload,
)
from app.services.carbon_calculator import (
    calculate_carbon_footprint,
    compute_carbon_equivalents,
)
from app.services.llm_orchestrator import generate_edge_insights

__all__ = ["router"]

logger = logging.getLogger(__name__)

router = APIRouter()

# Efficient O(1) append/pop bounded buffer (replaces list + manual pop(0))
telemetry_db: deque = deque(maxlen=MAX_TELEMETRY_HISTORY)


@router.post(
    "/telemetry",
    response_model=Dict,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest anonymous telemetry",
    description=(
        "Accepts an anonymous telemetry payload, computes the static "
        "carbon footprint, and stores it in the rolling history buffer."
    ),
)
async def ingest_telemetry(payload: TelemetryPayload) -> Dict:
    """Ingest an anonymous telemetry payload.

    Calculates the static carbon footprint and appends the record
    to the bounded ``deque`` history buffer. Uses O(1) append with
    automatic eviction of the oldest entry when full.

    Args:
        payload: Anonymous telemetry payload with activity metrics.

    Returns:
        Dictionary with status, carbon score, and audit trail.

    Raises:
        HTTPException: 400 if calculation fails unexpectedly.
    """
    try:
        co2_score, audit = calculate_carbon_footprint(payload)
        record = {
            "payload": payload.model_dump(),
            "co2_score_kg": co2_score,
            "audit": audit,
        }
        telemetry_db.append(record)

        logger.info(
            "Telemetry ingested: %.2f kg CO2e (buffer size: %d/%d)",
            co2_score,
            len(telemetry_db),
            MAX_TELEMETRY_HISTORY,
        )

        return {
            "status": "success",
            "message": "Telemetry received and processed securely.",
            "carbon_score_kg": co2_score,
            "audit": audit,
        }
    except Exception as exc:
        logger.error("Telemetry ingestion failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.post(
    "/telemetry/batch",
    response_model=Dict,
    status_code=status.HTTP_201_CREATED,
    summary="Batch ingest multiple telemetry payloads",
    description="Accepts a list of telemetry payloads for efficient bulk processing.",
)
async def ingest_telemetry_batch(payloads: List[TelemetryPayload]) -> Dict:
    """Ingest multiple telemetry payloads in a single request.

    Processes each payload sequentially, aggregating the total
    carbon footprint across the batch.

    Args:
        payloads: List of telemetry payloads to process.

    Returns:
        Dictionary with batch count, total carbon score, and individual results.
    """
    results: List[Dict] = []
    total_co2 = 0.0

    for payload in payloads:
        co2_score, audit = calculate_carbon_footprint(payload)
        record = {
            "payload": payload.model_dump(),
            "co2_score_kg": co2_score,
            "audit": audit,
        }
        telemetry_db.append(record)
        results.append(record)
        total_co2 += co2_score

    logger.info(
        "Batch ingested: %d payloads, total %.2f kg CO2e",
        len(payloads),
        total_co2,
    )

    return {
        "status": "success",
        "batch_count": len(payloads),
        "total_co2_kg": round(total_co2, 2),
        "results": results,
    }


@router.post(
    "/insights/generate",
    response_model=EdgeInsightResponse,
    summary="Generate AI carbon insights",
    description=(
        "Invokes the simulated Edge LLM engine with the user's "
        "baseline and telemetry data to produce actionable insights."
    ),
)
async def generate_insights(request: InsightRequest) -> EdgeInsightResponse:
    """Generate AI-powered carbon footprint insights.

    Args:
        request: Insight request containing baseline profile and telemetry.

    Returns:
        Structured ``EdgeInsightResponse`` with carbon score, audit,
        tips, challenge, equivalents, and diet impact.

    Raises:
        HTTPException: 500 if insight generation fails completely.
    """
    try:
        insights = await generate_edge_insights(request)
        return insights
    except Exception as exc:
        logger.error("Insight generation failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate AI insights: {str(exc)}",
        )


@router.get(
    "/telemetry/history",
    response_model=Dict,
    summary="Retrieve telemetry history",
    description="Returns the rolling history of telemetry records.",
)
async def get_telemetry_history() -> Dict:
    """Retrieve the rolling telemetry history buffer.

    Returns:
        Dictionary with the count and list of historical records.
    """
    records = list(telemetry_db)
    return {
        "status": "success",
        "count": len(records),
        "history": records,
    }


@router.post(
    "/carbon/equivalents",
    response_model=CarbonEquivalents,
    summary="Compute carbon equivalents",
    description=(
        "Converts a raw carbon score into human-readable equivalents "
        "(trees, flights, streaming hours, smartphone charges)."
    ),
)
async def get_carbon_equivalents(payload: TelemetryPayload) -> CarbonEquivalents:
    """Compute human-readable carbon equivalents for a telemetry payload.

    Args:
        payload: Telemetry payload to calculate equivalents for.

    Returns:
        ``CarbonEquivalents`` model with relatable comparisons.
    """
    co2_score, _ = calculate_carbon_footprint(payload)
    return compute_carbon_equivalents(co2_score)
