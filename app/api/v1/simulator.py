"""
Simulator API routes for the EcoSphere Edge AI platform.

Provides:
- The interactive HTML/CSS/JS developer sandbox (GET /)
- The simulated on-device privacy parsing endpoint (POST)

The privacy parsing endpoint demonstrates the Local On-Device Privacy
Parsing Layer that scrubs PII from raw notification streams before
any data leaves the user's device.
"""

import logging
import os

from fastapi import APIRouter, HTTPException, status
from fastapi.requests import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.constants import VALID_LOG_TYPES
from app.core.exceptions import PrivacyParsingError
from app.core.security import sanitize_input
from app.models.schemas import LocalParsingResult, RawClientLogInput
from app.services.privacy_engine import privacy_engine

__all__ = ["router"]

logger = logging.getLogger(__name__)

router = APIRouter()

# Setup Jinja2 templates (pointing to app/templates)
_templates_dir = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "templates",
)
templates = Jinja2Templates(directory=_templates_dir)


@router.get(
    "/",
    response_class=HTMLResponse,
    summary="Developer simulator control panel",
    description=(
        "Serves the interactive glassmorphic developer sandbox UI "
        "for testing privacy parsing and AI insight generation."
    ),
)
async def get_simulator_page(request: Request) -> HTMLResponse:
    """Serve the developer simulator and control panel UI.

    Args:
        request: Incoming HTTP request (required by Jinja2).

    Returns:
        Rendered HTML template response.
    """
    return templates.TemplateResponse(request=request, name="index.html")


@router.post(
    "/simulator/parse-raw-log",
    response_model=LocalParsingResult,
    summary="Simulate on-device privacy parsing",
    description=(
        "Scrubs PII (names, card numbers, emails, phone numbers, SSNs) "
        "from raw client logs and extracts anonymous numeric metrics."
    ),
)
async def parse_raw_log(payload: RawClientLogInput) -> LocalParsingResult:
    """Simulate the On-Device Privacy Parsing Layer.

    Processes a raw client-side log through the ``PrivacyEngine``:
    1. Sanitizes the input to prevent XSS/injection.
    2. Scrubs all PII patterns (credit cards, names, emails, phones, SSNs).
    3. Extracts anonymous numeric metrics (dollars, miles, GB).
    4. Classifies the data into a carbon-relevant category.

    Args:
        payload: Raw log input with ``log_type`` and ``content``.

    Returns:
        ``LocalParsingResult`` with scrubbed content and extracted metrics.

    Raises:
        HTTPException: 400 if the log type is not supported.
        HTTPException: 422 if input validation fails.
    """
    try:
        # Sanitize input to prevent XSS
        sanitized_content = sanitize_input(payload.content)
        sanitized_payload = RawClientLogInput(
            log_type=payload.log_type,
            content=sanitized_content,
        )

        result, audit_entries = privacy_engine.parse(sanitized_payload)

        logger.info(
            "Privacy parse: type=%s, metric=%.2f %s, scrubbed_pii=%d",
            payload.log_type,
            result.extracted_metric,
            result.metric_unit,
            len(audit_entries),
        )

        return result

    except PrivacyParsingError as exc:
        logger.warning("Privacy parsing error: %s", exc.message)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.to_dict(),
        )
    except Exception as exc:
        logger.error("Unexpected parsing error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Privacy parsing failed: {str(exc)}",
        )
