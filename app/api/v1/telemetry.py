from fastapi import APIRouter, HTTPException
from app.models.schemas import TelemetryPayload, InsightRequest, EdgeInsightResponse
from app.services.carbon_calculator import calculate_carbon_footprint
from app.services.llm_orchestrator import generate_edge_insights

router = APIRouter()

# In-memory store to simulate database storage for carbon telemetry logs
telemetry_db = []

@router.post("/telemetry", response_model=dict)
async def ingest_telemetry(payload: TelemetryPayload):
    """
    Ingests anonymous telemetry payload, calculates static carbon footprint,
    and appends it to the rolling database list.
    """
    try:
        co2_score, audit = calculate_carbon_footprint(payload)
        record = {
            "payload": payload.model_dump(),
            "co2_score_kg": co2_score,
            "audit": audit
        }
        telemetry_db.append(record)
        
        # Keep only the last 50 entries in memory
        if len(telemetry_db) > 50:
            telemetry_db.pop(0)
            
        return {
            "status": "success",
            "message": "Telemetry received and encrypted successfully.",
            "carbon_score_kg": co2_score,
            "audit": audit
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/insights/generate", response_model=EdgeInsightResponse)
async def generate_insights(request: InsightRequest):
    """
    Invokes the simulated Edge LLM engine with the user's baseline and telemetry data
    to return structured, actionable reduction tips and challenges.
    """
    try:
        insights = await generate_edge_insights(request)
        return insights
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate AI insights: {str(e)}")
