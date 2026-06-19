"""
LLM orchestrator for simulating Edge AI carbon coaching.

Manages communication with cloud LLM providers (Google Gemini, OpenAI)
as a simulation of the production on-device Edge LLM. Includes:

- Connection pooling (single client instance per provider)
- Async semaphore for concurrency control
- SHA-256 cache key generation with TTL expiration
- Retry with exponential backoff for transient failures
- Automatic fallback to rule-based mock engine
"""

import asyncio
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.constants import (
    DEFAULT_CACHE_TTL_SECONDS,
    MAX_CACHE_SIZE,
    MAX_CONCURRENT_LLM_CALLS,
    LLM_REQUEST_TIMEOUT_SECONDS,
)
from app.core.exceptions import LLMProviderError
from app.core.security import generate_cache_key
from app.models.schemas import (
    CarbonEquivalents,
    EdgeInsightResponse,
    InsightRequest,
    MicroChallenge,
)
from app.services.carbon_calculator import (
    calculate_carbon_footprint,
    compute_carbon_equivalents,
    compute_diet_impact,
    get_regional_deviation,
)

__all__ = ["generate_edge_insights", "generate_mock_insight"]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Async Concurrency Control
# ---------------------------------------------------------------------------
_llm_semaphore = asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)


# ---------------------------------------------------------------------------
# TTL LRU Cache (thread-safe, bounded, efficient)
# ---------------------------------------------------------------------------

class TTLCache:
    """Bounded LRU cache with time-to-live eviction.

    Uses ``OrderedDict`` for O(1) access and LRU eviction.
    Entries expire after ``ttl`` seconds.

    Args:
        maxsize: Maximum number of entries in the cache.
        ttl: Time-to-live in seconds for each entry.

    Example:
        >>> cache = TTLCache(maxsize=128, ttl=600)
        >>> cache.set("key", {"score": 42.0})
        >>> cache.get("key")
        {'score': 42.0}
    """

    __slots__ = ("_maxsize", "_ttl", "_store", "_timestamps")

    def __init__(
        self,
        maxsize: int = MAX_CACHE_SIZE,
        ttl: float = DEFAULT_CACHE_TTL_SECONDS,
    ) -> None:
        self._maxsize = maxsize
        self._ttl = ttl
        self._store: OrderedDict[str, EdgeInsightResponse] = OrderedDict()
        self._timestamps: Dict[str, float] = {}

    def get(self, key: str) -> Optional[EdgeInsightResponse]:
        """Retrieve a cached entry if it exists and has not expired.

        Args:
            key: Cache key (SHA-256 hex digest).

        Returns:
            Cached ``EdgeInsightResponse`` or ``None`` if miss/expired.
        """
        if key not in self._store:
            return None

        # Check TTL
        if time.time() - self._timestamps[key] > self._ttl:
            self._evict(key)
            return None

        # Move to end (most recently used)
        self._store.move_to_end(key)
        return self._store[key]

    def set(self, key: str, value: EdgeInsightResponse) -> None:
        """Insert or update a cache entry.

        Evicts the least-recently-used entry if the cache is full.

        Args:
            key: Cache key (SHA-256 hex digest).
            value: ``EdgeInsightResponse`` to cache.
        """
        if key in self._store:
            self._store.move_to_end(key)
        else:
            if len(self._store) >= self._maxsize:
                oldest_key = next(iter(self._store))
                self._evict(oldest_key)

        self._store[key] = value
        self._timestamps[key] = time.time()

    def _evict(self, key: str) -> None:
        """Remove an entry from the cache."""
        self._store.pop(key, None)
        self._timestamps.pop(key, None)

    def __len__(self) -> int:
        return len(self._store)

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None


# Module-level cache singleton
_insights_cache = TTLCache()


# ---------------------------------------------------------------------------
# Connection Pool (singleton clients initialized once)
# ---------------------------------------------------------------------------

_gemini_client: Optional[Any] = None
_openai_client: Optional[Any] = None


def _get_gemini_client() -> Any:
    """Return a singleton Gemini client (connection pooling).

    Returns:
        A ``google.genai.Client`` instance configured with the API key.

    Raises:
        LLMProviderError: If the ``google-genai`` SDK is not installed.
    """
    global _gemini_client
    if _gemini_client is None:
        try:
            from google import genai
            _gemini_client = genai.Client(
                api_key=settings.GEMINI_API_KEY.get_secret_value()
            )
            logger.info("Gemini client initialized (connection pooled).")
        except ImportError as exc:
            raise LLMProviderError(
                provider="gemini",
                message="google-genai SDK not installed.",
            ) from exc
    return _gemini_client


def _get_openai_client() -> Any:
    """Return a singleton async OpenAI client (connection pooling).

    Returns:
        An ``openai.AsyncOpenAI`` instance configured with the API key.

    Raises:
        LLMProviderError: If the ``openai`` SDK is not installed.
    """
    global _openai_client
    if _openai_client is None:
        try:
            from openai import AsyncOpenAI
            _openai_client = AsyncOpenAI(
                api_key=settings.OPENAI_API_KEY.get_secret_value()
            )
            logger.info("OpenAI async client initialized (connection pooled).")
        except ImportError as exc:
            raise LLMProviderError(
                provider="openai",
                message="openai SDK not installed.",
            ) from exc
    return _openai_client


# ---------------------------------------------------------------------------
# System Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT: str = (
    "You are an energy-efficient, local Edge-AI Carbon Coach running directly "
    "on the user's mobile device (simulated).\n"
    "Your objective is to help the user track, understand, and reduce their "
    "carbon footprint through simple actions using the 80/20 Pareto principle.\n\n"
    "Input Data Provided:\n"
    "1. Baseline Profile (diet, housing, commute, region)\n"
    "2. Recent Telemetry Payload (miles driven, kWh electricity, liters of "
    "gasoline, digital GBs, and category spend)\n\n"
    "You MUST generate a response that strictly fits the requested JSON schema.\n"
    "Ensure your response satisfies these constraints:\n"
    "1. 'carbon_score_kg': Compute or verify the carbon emissions for the "
    "telemetry period in kilograms of CO2e.\n"
    "2. 'calculation_audit': Provide a clear, detailed breakdown showing the "
    "math behind your calculations (e.g., '15.5 miles via gasoline vehicle "
    "* 0.36 kg/mile = 5.58 kg CO2e').\n"
    "3. 'actionable_tips': Provide up to 3 extremely specific, highly practical, "
    "and context-aware tips (80/20 rule) to reduce their footprint based "
    "*only* on their highest-emitting telemetry areas. Avoid generic advice.\n"
    "4. 'micro_challenge': Define exactly 1 realistic, fun, gamified "
    "micro-challenge (with a title, description, and projected CO2e savings) "
    "that the user can commit to this week.\n\n"
    "Keep the tone direct, encouraging, and highly technical. Focus on efficiency."
)


# ---------------------------------------------------------------------------
# Retry with Exponential Backoff
# ---------------------------------------------------------------------------

async def _retry_with_backoff(
    coro_factory,
    max_retries: int = 3,
    base_delay: float = 1.0,
    provider: str = "unknown",
) -> Any:
    """Execute an async coroutine with exponential backoff retry.

    Args:
        coro_factory: A callable that returns a new coroutine on each call.
        max_retries: Maximum number of retry attempts.
        base_delay: Base delay in seconds (doubles on each retry).
        provider: Provider name for logging.

    Returns:
        The result of the successful coroutine execution.

    Raises:
        LLMProviderError: If all retries are exhausted.
    """
    last_error: Optional[Exception] = None

    for attempt in range(max_retries):
        try:
            return await coro_factory()
        except Exception as exc:
            last_error = exc
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "[%s] Attempt %d/%d failed: %s. Retrying in %.1fs...",
                    provider,
                    attempt + 1,
                    max_retries,
                    str(exc),
                    delay,
                )
                await asyncio.sleep(delay)

    raise LLMProviderError(
        provider=provider,
        message=f"All {max_retries} retries exhausted. Last error: {last_error}",
    )


# ---------------------------------------------------------------------------
# Mock Insight Generator (Rule-Based Fallback)
# ---------------------------------------------------------------------------

def generate_mock_insight(request: InsightRequest) -> EdgeInsightResponse:
    """Generate a high-quality mock response without an LLM API.

    Simulates the Edge LLM logic locally using rule-based carbon
    calculations, contextual tip generation, and gamified challenges.

    Args:
        request: Insight request containing baseline and telemetry data.

    Returns:
        A fully populated ``EdgeInsightResponse`` with carbon score,
        audit trail, tips, challenge, and carbon equivalents.
    """
    telemetry = request.telemetry
    baseline = request.baseline

    # Calculate static carbon footprint
    carbon_score, audit_trail = calculate_carbon_footprint(telemetry)
    calculation_audit = " | ".join(audit_trail)

    # Generate contextual tips based on highest telemetry area
    tips: List[str] = _generate_contextual_tips(telemetry, baseline)

    # Pick a micro challenge
    challenge = _select_micro_challenge(telemetry)

    # Compute equivalents and diet impact
    equivalents = compute_carbon_equivalents(carbon_score)
    diet_note = compute_diet_impact(baseline.diet_type)

    return EdgeInsightResponse(
        carbon_score_kg=carbon_score,
        calculation_audit=calculation_audit,
        actionable_tips=tips[:3],
        micro_challenge=challenge,
        carbon_equivalents=equivalents,
        diet_impact_note=diet_note,
    )


def _generate_contextual_tips(
    telemetry,
    baseline,
) -> List[str]:
    """Generate context-aware 80/20 reduction tips.

    Args:
        telemetry: Current telemetry payload.
        baseline: User's baseline profile.

    Returns:
        List of actionable tip strings (max 3).
    """
    tips: List[str] = []

    # Transport tips
    if telemetry.distance_miles > 0 and telemetry.transport_mode == "drive_gas":
        tips.append(
            f"Combine trips to reduce short cold-start drives. Your recent "
            f"{telemetry.distance_miles:.1f} mi gas drive created significant emissions."
        )
        if baseline.commute_method == "drive_gas":
            tips.append(
                "Consider carpooling or scheduling remote-work days to "
                "reduce weekly commuting emissions."
            )

    # Energy tips
    if telemetry.electricity_kwh > 20:
        tips.append(
            "Lower your thermostat by 2°F (or raise it by 2°F during summer). "
            "It reduces cooling/heating load by up to 10%."
        )
    elif telemetry.electricity_kwh > 0:
        tips.append(
            "Unplug phantom loads (gaming consoles, microwave displays). "
            "They draw continuous standby power."
        )

    # Digital tips
    if telemetry.digital_gb > 15:
        tips.append(
            f"Streaming on cellular network emits 3x more carbon than Wi-Fi. "
            f"Switch to Wi-Fi for your {telemetry.digital_gb:.1f} GB of data transfer."
        )

    # Spend tips
    if telemetry.spend_dollars > 0:
        if telemetry.spend_category == "clothing":
            tips.append(
                "Opt for thrifted or high-quality durable garments. "
                "Fast fashion is carbon-intensive."
            )
        elif telemetry.spend_category == "food":
            tips.append(
                "Try substituting beef with chicken, fish, or plant proteins "
                "for 2 meals. Beef emits 8x more carbon than poultry."
            )

    # Default tips if list is empty
    if not tips:
        tips.append(
            "Review your home appliances and ensure smart power strips are active."
        )
        tips.append(
            "Check tires weekly; maintaining correct pressure improves "
            "vehicle fuel efficiency by 3%."
        )

    return tips


def _select_micro_challenge(telemetry) -> MicroChallenge:
    """Select a contextually appropriate micro-challenge.

    Args:
        telemetry: Current telemetry payload.

    Returns:
        A ``MicroChallenge`` tailored to the user's highest emission area.
    """
    if telemetry.distance_miles > 0:
        return MicroChallenge(
            title="Active Commuter Day",
            description=(
                "Replace your next short drive (under 2 miles) with walking, "
                "cycling, or public transit."
            ),
            potential_co2_savings_kg=round(2.0 * settings.CO2E_DRIVE_GAS, 2),
        )
    elif telemetry.digital_gb > 10:
        return MicroChallenge(
            title="Digital Carbon Cleanse",
            description=(
                "Download media on Wi-Fi instead of cellular streaming, "
                "and delete unused cloud backups."
            ),
            potential_co2_savings_kg=0.5,
        )
    else:
        return MicroChallenge(
            title="Meatless Monday",
            description=(
                "Replace meat-based protein with plant-based protein "
                "(beans, lentils, tofu) for one full day."
            ),
            potential_co2_savings_kg=1.8,
        )


# ---------------------------------------------------------------------------
# Main Edge Insights Generator (Cloud LLM with Fallback)
# ---------------------------------------------------------------------------

async def generate_edge_insights(request: InsightRequest) -> EdgeInsightResponse:
    """Generate AI-powered carbon insights via cloud LLM simulation.

    Attempts to use the configured cloud LLM provider (Gemini or OpenAI)
    with structured schema validation. Includes:

    1. SHA-256 cache lookup for efficiency.
    2. Async semaphore for concurrency control.
    3. Retry with exponential backoff for transient failures.
    4. Automatic fallback to rule-based mock engine.

    Args:
        request: Insight request containing baseline and telemetry data.

    Returns:
        ``EdgeInsightResponse`` from the LLM or mock fallback, enriched
        with carbon equivalents and diet impact notes.
    """
    # 1. Check cache with SHA-256 key
    cache_key = generate_cache_key(
        request.baseline.model_dump_json(),
        request.telemetry.model_dump_json(),
    )

    cached = _insights_cache.get(cache_key)
    if cached is not None:
        logger.info("Cache HIT — serving insights from TTL cache.")
        return cached

    logger.info("Cache MISS — generating fresh insights.")

    provider = settings.LLM_PROVIDER.lower()

    # Pre-compute regional deviation context for the LLM prompt
    deviation = get_regional_deviation(
        request.baseline.region_zip, request.telemetry
    )
    user_content = (
        f"Baseline Profile: {request.baseline.model_dump_json()}\n"
        f"Telemetry Payload: {request.telemetry.model_dump_json()}\n"
        f"Regional Averages & Deviation Comparison: {json.dumps(deviation)}"
    )

    # 2. Try Gemini (with semaphore + retry)
    if provider == "gemini" and settings.has_gemini_key():
        try:
            insights = await _call_gemini(user_content, request)
            _insights_cache.set(cache_key, insights)
            return insights
        except (LLMProviderError, Exception) as exc:
            logger.error(
                "Gemini API failed: %s. Falling back to mock.", exc, exc_info=True
            )

    # 3. Try OpenAI (with semaphore + retry)
    elif provider == "openai" and settings.has_openai_key():
        try:
            insights = await _call_openai(user_content, request)
            _insights_cache.set(cache_key, insights)
            return insights
        except (LLMProviderError, Exception) as exc:
            logger.error(
                "OpenAI API failed: %s. Falling back to mock.", exc, exc_info=True
            )

    # 4. Fallback to mock
    logger.info("Using mock edge insights generator.")
    mock_insights = generate_mock_insight(request)
    _insights_cache.set(cache_key, mock_insights)
    return mock_insights


async def _call_gemini(
    user_content: str,
    request: InsightRequest,
) -> EdgeInsightResponse:
    """Call Gemini API with semaphore, retry, and structured output.

    Args:
        user_content: Formatted prompt string for the LLM.
        request: Original insight request for enrichment.

    Returns:
        Parsed and enriched ``EdgeInsightResponse``.
    """
    from google.genai import types

    client = _get_gemini_client()

    async def _execute():
        async with _llm_semaphore:
            response = await client.aio.models.generate_content(
                model=settings.LLM_MODEL or "gemini-3.5-flash",
                contents=[user_content],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=EdgeInsightResponse,
                    temperature=0.2,
                ),
            )
            return response

    response = await _retry_with_backoff(
        coro_factory=_execute,
        max_retries=3,
        base_delay=1.0,
        provider="gemini",
    )

    data = json.loads(response.text)
    insights = EdgeInsightResponse(**data)

    # Enrich with equivalents and diet impact
    insights = _enrich_response(insights, request)

    return insights


async def _call_openai(
    user_content: str,
    request: InsightRequest,
) -> EdgeInsightResponse:
    """Call OpenAI API with semaphore, retry, and structured output.

    Args:
        user_content: Formatted prompt string for the LLM.
        request: Original insight request for enrichment.

    Returns:
        Parsed and enriched ``EdgeInsightResponse``.
    """
    client = _get_openai_client()

    async def _execute():
        async with _llm_semaphore:
            completion = await client.beta.chat.completions.parse(
                model=settings.LLM_MODEL or "gpt-4o-mini",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format=EdgeInsightResponse,
                temperature=0.2,
            )
            return completion

    completion = await _retry_with_backoff(
        coro_factory=_execute,
        max_retries=3,
        base_delay=1.0,
        provider="openai",
    )

    insights = completion.choices[0].message.parsed

    # Enrich with equivalents and diet impact
    insights = _enrich_response(insights, request)

    return insights


def _enrich_response(
    insights: EdgeInsightResponse,
    request: InsightRequest,
) -> EdgeInsightResponse:
    """Enrich an LLM response with carbon equivalents and diet impact.

    Args:
        insights: Raw LLM-generated response.
        request: Original request for baseline data.

    Returns:
        Enriched ``EdgeInsightResponse`` with equivalents and diet note.
    """
    if insights.carbon_equivalents is None:
        insights.carbon_equivalents = compute_carbon_equivalents(
            insights.carbon_score_kg
        )
    if insights.diet_impact_note is None:
        insights.diet_impact_note = compute_diet_impact(
            request.baseline.diet_type
        )
    return insights
