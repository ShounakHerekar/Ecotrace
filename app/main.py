import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.telemetry import router as telemetry_router
from app.api.v1.simulator import router as simulator_router
from app.core.config import settings

# Configure basic logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("app.main")

# Initialize FastAPI application
app = FastAPI(
    title="EcoSphere Edge AI Backend",
    description="Privacy-focused carbon tracking backend & simulated edge LLM analytics engine.",
    version="1.0.0",
    debug=settings.DEBUG
)

# Configure CORS Middleware (for local testing & mobile clients)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Endpoints and Routers
# Telemetry endpoints registered under /api/v1 prefix
app.include_router(telemetry_router, prefix="/api/v1", tags=["telemetry"])

# Simulator / Root endpoints registered at baseline root
app.include_router(simulator_router, tags=["simulator"])

@app.on_event("startup")
def on_startup():
    logger.info("==========================================================")
    logger.info("EcoSphere Edge AI Backend initialized successfully!")
    logger.info(f"Local Server Target: http://{settings.HOST}:{settings.PORT}")
    logger.info(f"LLM Provider Configured: {settings.LLM_PROVIDER.upper()}")
    logger.info(f"LLM Model Configured: {settings.LLM_MODEL}")
    if not settings.GEMINI_API_KEY and not settings.OPENAI_API_KEY:
        logger.warning("No LLM API keys detected. Simulation will run in Mock Mode.")
    logger.info("==========================================================")
