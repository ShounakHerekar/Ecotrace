import json
import logging
from typing import Dict, Any, List

from app.core.config import settings
from app.models.schemas import InsightRequest, EdgeInsightResponse, MicroChallenge
from app.services.carbon_calculator import calculate_carbon_footprint

logger = logging.getLogger(__name__)

# System instructions to represent a low-power, privacy-first on-device Edge LLM
SYSTEM_PROMPT = """You are an energy-efficient, local Edge-AI Carbon Coach running directly on the user's mobile device (simulated).
Your objective is to help the user track, understand, and reduce their carbon footprint through simple actions using the 80/20 Pareto principle.

Input Data Provided:
1. Baseline Profile (diet, housing, commute, region)
2. Recent Telemetry Payload (miles driven, kWh electricity, liters of gasoline, digital GBs, and category spend)

You MUST generate a response that strictly fits the requested JSON schema.
Ensure your response satisfies these constraints:
1. 'carbon_score_kg': Compute or verify the carbon emissions for the telemetry period in kilograms of CO2e.
2. 'calculation_audit': Provide a clear, detailed breakdown showing the math behind your calculations (e.g., '15.5 miles via gasoline vehicle * 0.36 kg/mile = 5.58 kg CO2e').
3. 'actionable_tips': Provide up to 3 extremely specific, highly practical, and context-aware tips (80/20 rule) to reduce their footprint based *only* on their highest-emitting telemetry areas. Avoid generic advice.
4. 'micro_challenge': Define exactly 1 realistic, fun, gamified micro-challenge (with a title, description, and projected CO2e savings) that the user can commit to this week.

Keep the tone direct, encouraging, and highly technical. Focus on efficiency.
"""

def generate_mock_insight(request: InsightRequest) -> EdgeInsightResponse:
    """
    Generates a high-quality mock response in case no LLM API keys are provided.
    Simulates the Edge LLM logic locally.
    """
    telemetry = request.telemetry
    baseline = request.baseline
    
    # Calculate static carbon footprint
    carbon_score, audit_trail = calculate_carbon_footprint(telemetry)
    calculation_audit = " | ".join(audit_trail)
    
    # Generate contextual tips based on highest telemetry area
    tips = []
    
    # Check transport
    if telemetry.distance_miles > 0 and telemetry.transport_mode == "drive_gas":
        tips.append(f"Combine trips to reduce short cold-start drives. Your recent {telemetry.distance_miles:.1f} mi gas drive created significant emissions.")
        if baseline.commute_method == "drive_gas":
            tips.append("Consider carpooling or scheduling remote-work days to reduce weekly commuting emissions.")
    
    # Check energy
    if telemetry.electricity_kwh > 20:
        tips.append("Lower your thermostat by 2°F (or raise it by 2°F during summer). It reduces cooling/heating load by up to 10%.")
    elif telemetry.electricity_kwh > 0:
        tips.append("Unplug phantom loads (gaming consoles, microwave displays). They draw continuous standby power.")
        
    # Check digital
    if telemetry.digital_gb > 15:
        tips.append(f"Streaming on cellular network emits 3x more carbon than Wi-Fi. Switch to Wi-Fi for your {telemetry.digital_gb:.1f} GB of data transfer.")
    
    # Check spend
    if telemetry.spend_dollars > 0:
        if telemetry.spend_category == "clothing":
            tips.append("Opt for thrifted or high-quality durable garments. Fast fashion is carbon-intensive.")
        elif telemetry.spend_category == "food":
            tips.append("Try substituting beef with chicken, fish, or plant proteins for 2 meals. Beef emits 8x more carbon than poultry.")
            
    # Default tips if list is short
    if not tips:
        tips.append("Review your home appliances and ensure smart power strips are active.")
        tips.append("Check tires weekly; maintaining correct pressure improves vehicle fuel efficiency by 3%.")
        
    # Pick a micro challenge
    if telemetry.distance_miles > 0:
        challenge = MicroChallenge(
            title="Active Commuter Day",
            description="Replace your next short drive (under 2 miles) with walking, cycling, or public transit.",
            potential_co2_savings_kg=round(2.0 * settings.CO2E_DRIVE_GAS, 2)
        )
    elif telemetry.digital_gb > 10:
        challenge = MicroChallenge(
            title="Digital Carbon Cleanse",
            description="Download media on Wi-Fi instead of cellular streaming, and delete unused cloud backups.",
            potential_co2_savings_kg=0.5
        )
    else:
        challenge = MicroChallenge(
            title="Meatless Monday",
            description="Replace meat-based protein with plant-based protein (beans, lentils, tofu) for one full day.",
            potential_co2_savings_kg=1.8
        )
        
    return EdgeInsightResponse(
        carbon_score_kg=carbon_score,
        calculation_audit=calculation_audit,
        actionable_tips=tips[:3],
        micro_challenge=challenge
    )


async def generate_edge_insights(request: InsightRequest) -> EdgeInsightResponse:
    """
    Simulates the Edge LLM by calling a cloud provider (Gemini or OpenAI) 
    using structured schema validation, falling back to mock logic if keys are missing.
    """
    provider = settings.LLM_PROVIDER.lower()
    
    # 1. Try Gemini (Google GenAI)
    if provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types
            
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            user_content = f"Baseline Profile: {request.baseline.model_dump_json()}\nTelemetry: {request.telemetry.model_dump_json()}"
            
            # Use beta client or standard client depending on SDK setup
            response = client.models.generate_content(
                model=settings.LLM_MODEL or 'gemini-3.5-flash',
                contents=[user_content],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=EdgeInsightResponse,
                    temperature=0.2
                ),
            )
            
            # The SDK parses directly to schema or json
            data = json.loads(response.text)
            return EdgeInsightResponse(**data)
        except Exception as e:
            logger.error(f"Gemini API execution failed: {e}. Falling back to mock generator.", exc_info=True)
            
    # 2. Try OpenAI
    elif provider == "openai" and settings.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            user_content = f"Baseline Profile: {request.baseline.model_dump_json()}\nTelemetry: {request.telemetry.model_dump_json()}"
            
            completion = client.beta.chat.completions.parse(
                model=settings.LLM_MODEL or "gpt-4o-mini",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content}
                ],
                response_format=EdgeInsightResponse,
                temperature=0.2
            )
            return completion.choices[0].message.parsed
        except Exception as e:
            logger.error(f"OpenAI API execution failed: {e}. Falling back to mock generator.", exc_info=True)
            
    # 3. Fallback to Mock
    logger.info("Using mock edge insights generator (API keys not configured or disabled).")
    return generate_mock_insight(request)
