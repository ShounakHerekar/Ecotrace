import re
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.models.schemas import RawClientLogInput, LocalParsingResult
import os

router = APIRouter()

# Setup Jinja2 templates (pointing to app/templates)
templates_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "templates")
templates = Jinja2Templates(directory=templates_dir)

@router.get("/", response_class=HTMLResponse)
async def get_simulator_page(request: Request):
    """
    Serves the developer simulator and control panel UI.
    """
    return templates.TemplateResponse(request=request, name="index.html")


@router.post("/simulator/parse-raw-log", response_model=LocalParsingResult)
async def parse_raw_log(payload: RawClientLogInput):
    """
    Simulates the On-Device Privacy Parsing Layer.
    Scrubs PII (names, card numbers, account numbers) and extracts raw numeric data.
    """
    content = payload.content
    log_type = payload.log_type.lower()
    
    scrubbed = content
    extracted_val = 0.0
    unit = "none"
    category = "general"
    
    # 1. Scrub Card Numbers / Account Numbers
    # Standard 16-digit cards or ending numbers
    scrubbed = re.sub(r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b', '[CARD-SCRUBBED]', scrubbed)
    scrubbed = re.sub(r'\b(?:ending in|card|acct)\s*#?\d{4}\b', 'ending in [SCRUBBED]', scrubbed, flags=re.IGNORECASE)
    
    # Scrub names (basic pattern for Demo - e.g. "Dear John", "Hi Sarah")
    scrubbed = re.sub(r'\b(?:dear|hi|hello|member)\s+[A-Z][a-z]+\b', '[SALUTATION-SCRUBBED]', scrubbed, flags=re.IGNORECASE)

    # 2. Extract metrics based on log type
    if log_type == "sms":
        # Look for currency matches: e.g. $45.21 or 45.20 USD
        currency_match = re.search(r'(?:\$|USD)\s*(\d+(?:\.\d{2})?)', content, re.IGNORECASE)
        if not currency_match:
            currency_match = re.search(r'(\d+(?:\.\d{2})?)\s*(?:dollars|usd|\$)', content, re.IGNORECASE)
            
        if currency_match:
            extracted_val = float(currency_match.group(1))
            unit = "USD"
            
        # Categorize merchant
        content_lower = content.lower()
        if any(term in content_lower for term in ["shell", "chevron", "gas", "petrol", "bp", "exxon", "fuel"]):
            category = "fuel"
        elif any(term in content_lower for term in ["food", "dining", "starbucks", "grocery", "whole foods", "mcdonalds", "uber eats", "restaurant"]):
            category = "food"
        elif any(term in content_lower for term in ["zara", "h&m", "nike", "clothing", "apparel", "nordstrom", "asos"]):
            category = "clothing"
        else:
            category = "general"
            
    elif log_type == "location":
        # Look for distance: e.g. "12.5 miles", "5 mi", "8.2 miles travelled"
        distance_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:mi|mile|miles)', content, re.IGNORECASE)
        if distance_match:
            extracted_val = float(distance_match.group(1))
            unit = "miles"
            
        # Detect mode based on speed/GPS hints
        speed_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:mph|km/h|speed)', content, re.IGNORECASE)
        speed = 0.0
        if speed_match:
            speed = float(speed_match.group(1))
            
        content_lower = content.lower()
        if "train" in content_lower or "subway" in content_lower or "metro" in content_lower or "rail" in content_lower:
            category = "rail"
        elif "bus" in content_lower:
            category = "bus"
        elif "ev" in content_lower or "tesla" in content_lower or "electric vehicle" in content_lower:
            category = "drive_ev"
        elif speed > 25 or "drive" in content_lower or "car" in content_lower or "highway" in content_lower:
            category = "drive_gas"
        elif speed > 0 and speed <= 15 or "walk" in content_lower or "bike" in content_lower or "run" in content_lower:
            category = "walk_bike"
        else:
            # Default fallback mode based on speed
            if speed > 25:
                category = "drive_gas"
            elif speed > 8:
                category = "bus"
            else:
                category = "walk_bike"
                
    elif log_type == "network":
        # Look for data GB/MB: e.g. "1.2 GB data used", "450 MB"
        data_match = re.search(r'(\d+(?:\.\d+)?)\s*(gb|gigabyte|gigabytes)', content, re.IGNORECASE)
        if data_match:
            extracted_val = float(data_match.group(1))
            unit = "GB"
        else:
            mb_match = re.search(r'(\d+(?:\.\d+)?)\s*(mb|megabyte|megabytes)', content, re.IGNORECASE)
            if mb_match:
                extracted_val = float(mb_match.group(1)) / 1024.0  # Normalize to GB
                unit = "GB"
        category = "digital_gb"
        
    return LocalParsingResult(
        original_content=content,
        scrubbed_content=scrubbed,
        extracted_metric=round(extracted_val, 2),
        metric_unit=unit,
        detected_category=category
    )
