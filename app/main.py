"""
FastAPI application entry point for the EcoSphere Edge AI platform.

Configures the ASGI application with:
- Modern ``lifespan`` context manager (replaces deprecated on_event)
- GZip compression middleware for response efficiency
- CORS, security headers, and request ID middleware
- Custom exception handlers for structured error responses
- Health check and version endpoints
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.simulator import router as simulator_router
from app.api.v1.telemetry import router as telemetry_router
from app.core.config import settings
from app.core.constants import APP_CONTACT, APP_DESCRIPTION, APP_TITLE, APP_VERSION
from app.core.exceptions import EcoSphereError, RateLimitExceededError
from app.core.security import (
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    rate_limiter,
)
from app.models.schemas import HealthCheckResponse

__all__ = ["app"]

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("app.main")


# ---------------------------------------------------------------------------
# Lifespan (modern replacement for deprecated on_event)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager.

    Handles startup initialization and shutdown cleanup using the
    modern async context manager pattern (FastAPI 0.95+).

    Yields:
        Control to the running application.
    """
    # --- Startup ---
    logger.info("=" * 60)
    logger.info("%s v%s initializing...", APP_TITLE, APP_VERSION)
    logger.info("Server target: http://%s:%d", settings.HOST, settings.PORT)
    logger.info("LLM provider: %s", settings.LLM_PROVIDER.upper())
    logger.info("LLM model: %s", settings.LLM_MODEL)

    if not settings.has_gemini_key() and not settings.has_openai_key():
        logger.warning(
            "No LLM API keys detected. Running in mock/fallback mode."
        )

    logger.info("Startup complete.")
    logger.info("=" * 60)

    yield  # Application is running

    # --- Shutdown ---
    logger.info("Shutting down %s...", APP_TITLE)
    logger.info("Cleanup complete. Goodbye.")


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
    contact=APP_CONTACT,
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    },
    openapi_tags=[
        {
            "name": "telemetry",
            "description": "Anonymous telemetry ingestion and carbon calculation endpoints.",
        },
        {
            "name": "simulator",
            "description": "Developer sandbox and privacy parsing simulation.",
        },
        {
            "name": "system",
            "description": "Health checks and system status endpoints.",
        },
    ],
)


# ---------------------------------------------------------------------------
# Middleware Stack (order matters: outermost → innermost)
# ---------------------------------------------------------------------------

# 1. GZip compression for response bodies > 500 bytes
app.add_middleware(GZipMiddleware, minimum_size=500)

# 2. Security headers (OWASP best practices)
app.add_middleware(SecurityHeadersMiddleware)

# 3. Request ID for distributed tracing
app.add_middleware(RequestIDMiddleware)

# 4. CORS for client-side access
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://ecosphere-carbon-backend.onrender.com",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)


# ---------------------------------------------------------------------------
# Exception Handlers
# ---------------------------------------------------------------------------

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle Pydantic validation errors with structured JSON responses.

    Args:
        request: The incoming request that failed validation.
        exc: The validation exception with error details.

    Returns:
        JSON response with 422 status, structured error info.
    """
    logger.error("Validation failure on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=422,
        content={
            "status": "validation_error",
            "message": "Input validation failed. Telemetry values cannot be negative.",
            "details": exc.errors(),
        },
    )


@app.exception_handler(EcoSphereError)
async def ecosphere_exception_handler(
    request: Request,
    exc: EcoSphereError,
) -> JSONResponse:
    """Handle custom EcoSphere application exceptions.

    Args:
        request: The incoming request.
        exc: The custom application exception.

    Returns:
        JSON response with appropriate status code and error details.
    """
    status_code = 429 if isinstance(exc, RateLimitExceededError) else 500
    logger.error("[%s] %s", exc.error_code, exc.message)
    return JSONResponse(
        status_code=status_code,
        content=exc.to_dict(),
    )


# ---------------------------------------------------------------------------
# Router Registration
# ---------------------------------------------------------------------------

# Telemetry endpoints under /api/v1 prefix
app.include_router(telemetry_router, prefix="/api/v1", tags=["telemetry"])

# Simulator / Root endpoints
app.include_router(simulator_router, tags=["simulator"])


# ---------------------------------------------------------------------------
# System Endpoints
# ---------------------------------------------------------------------------

@app.get(
    "/health",
    response_model=HealthCheckResponse,
    tags=["system"],
    summary="Health check",
    description="Returns the service health status and configuration summary.",
)
async def health_check() -> HealthCheckResponse:
    """Return service health status and configuration summary.

    Returns:
        ``HealthCheckResponse`` with version, provider, and key status.
    """
    return HealthCheckResponse(
        status="healthy",
        version=APP_VERSION,
        llm_provider=settings.LLM_PROVIDER,
        llm_key_configured=settings.has_gemini_key() or settings.has_openai_key(),
    )
