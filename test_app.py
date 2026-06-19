"""
Comprehensive test suite for the EcoSphere Edge AI platform.

Tests cover:
- Carbon calculator (gas, EV, rail, bus, walk, digital, electricity, spend, edge cases)
- Privacy engine (SMS, GPS, network, PII scrubbing, edge cases)
- Regional deviation calculator
- Carbon equivalents and diet impact
- FastAPI endpoints (telemetry, batch, insights, history, health, simulator)
- Input validation and error handling
- Security features (sanitization, rate limiter)
- Cache and mock systems
"""

import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.constants import (
    KG_CO2_PER_FLIGHT_MILE,
    KG_CO2_PER_SMARTPHONE_CHARGE,
    KG_CO2_PER_STREAMING_HOUR,
    KG_CO2_PER_TREE_YEAR,
    VALID_LOG_TYPES,
    VALID_SPEND_CATEGORIES,
    VALID_TRANSPORT_MODES,
)
from app.core.exceptions import (
    EcoSphereError,
    LLMProviderError,
    PrivacyParsingError,
    RateLimitExceededError,
    TelemetryValidationError,
)
from app.core.security import RateLimiter, generate_cache_key, sanitize_input
from app.main import app
from app.models.schemas import (
    BaselineProfile,
    CarbonEquivalents,
    InsightRequest,
    RawClientLogInput,
    TelemetryPayload,
)
from app.services.carbon_calculator import (
    calculate_carbon_footprint,
    compute_carbon_equivalents,
    compute_diet_impact,
    get_regional_deviation,
)
from app.services.llm_orchestrator import TTLCache, generate_mock_insight
from app.services.privacy_engine import PrivacyEngine


# ===========================================================================
# Carbon Calculator Tests
# ===========================================================================


class TestCarbonCalculator(unittest.TestCase):
    """Tests for the carbon footprint calculation engine."""

    def test_gas_driving_emissions(self):
        """Verify carbon calculation for gasoline vehicle driving."""
        telemetry = TelemetryPayload(
            distance_miles=10.0, transport_mode="drive_gas"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 3.60)  # 10.0 * 0.36
        self.assertTrue(any("gasoline vehicle" in line for line in audit))

    def test_ev_driving_emissions(self):
        """Verify carbon calculation for electric vehicle driving."""
        telemetry = TelemetryPayload(
            distance_miles=100.0, transport_mode="drive_ev"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 8.00)  # 100.0 * 0.08
        self.assertTrue(any("electric vehicle" in line for line in audit))

    def test_bus_emissions(self):
        """Verify carbon calculation for public bus travel."""
        telemetry = TelemetryPayload(
            distance_miles=20.0, transport_mode="bus"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 3.00)  # 20.0 * 0.15
        self.assertTrue(any("public bus" in line for line in audit))

    def test_rail_emissions(self):
        """Verify carbon calculation for train/metro travel."""
        telemetry = TelemetryPayload(
            distance_miles=50.0, transport_mode="rail"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 4.00)  # 50.0 * 0.08
        self.assertTrue(any("train/metro" in line for line in audit))

    def test_walk_bike_zero_emissions(self):
        """Walking/cycling should produce zero emissions."""
        telemetry = TelemetryPayload(
            distance_miles=5.0, transport_mode="walk_bike"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 0.00)
        self.assertTrue(any("walking/cycling" in line for line in audit))

    def test_digital_gb_emissions(self):
        """Verify digital data transfer emissions."""
        telemetry = TelemetryPayload(digital_gb=50.0)
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 1.00)  # 50.0 * 0.02
        self.assertTrue(any("Digital carbon:" in line for line in audit))

    def test_electricity_emissions(self):
        """Verify electricity consumption emissions."""
        telemetry = TelemetryPayload(electricity_kwh=100.0)
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 39.00)  # 100.0 * 0.39
        self.assertTrue(any("Electricity:" in line for line in audit))

    def test_gasoline_combustion_emissions(self):
        """Verify gasoline combustion emissions."""
        telemetry = TelemetryPayload(gas_liters=10.0)
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 23.10)  # 10.0 * 2.31
        self.assertTrue(any("Gasoline combustion:" in line for line in audit))

    def test_spend_food_emissions(self):
        """Verify food spending emissions."""
        telemetry = TelemetryPayload(
            spend_dollars=100.0, spend_category="food"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 22.00)  # 100.0 * 0.22
        self.assertTrue(any("food & dining" in line for line in audit))

    def test_spend_clothing_emissions(self):
        """Verify clothing spending emissions."""
        telemetry = TelemetryPayload(
            spend_dollars=50.0, spend_category="clothing"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 7.50)  # 50.0 * 0.15
        self.assertTrue(any("apparel" in line for line in audit))

    def test_spend_fuel_emissions(self):
        """Verify fuel spending emissions."""
        telemetry = TelemetryPayload(
            spend_dollars=80.0, spend_category="fuel"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 96.00)  # 80.0 * 1.20
        self.assertTrue(any("direct fuel" in line for line in audit))

    def test_zero_telemetry_payload(self):
        """A payload with all zeros should report 0.0 kg CO2e."""
        telemetry = TelemetryPayload()
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 0.0)
        self.assertTrue(any("No active telemetry" in line for line in audit))

    def test_combined_emissions(self):
        """Verify combined multi-category emission calculation."""
        telemetry = TelemetryPayload(
            distance_miles=10.0,
            transport_mode="drive_gas",
            electricity_kwh=10.0,
            digital_gb=5.0,
            spend_dollars=20.0,
            spend_category="general",
        )
        total, audit = calculate_carbon_footprint(telemetry)
        expected = (10 * 0.36) + (10 * 0.39) + (5 * 0.02) + (20 * 0.10)
        self.assertEqual(total, round(expected, 2))
        self.assertEqual(len(audit), 4)  # 4 non-zero categories

    def test_boundary_value_small_distance(self):
        """Verify calculation with very small but measurable distance."""
        telemetry = TelemetryPayload(
            distance_miles=0.1, transport_mode="drive_gas"
        )
        total, _ = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 0.04)  # 0.1 * 0.36 = 0.036 → rounds to 0.04

    def test_large_telemetry_values(self):
        """Verify calculation with large but valid telemetry values."""
        telemetry = TelemetryPayload(
            distance_miles=5000.0,
            transport_mode="drive_gas",
            digital_gb=1000.0,
            electricity_kwh=5000.0,
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertGreater(total, 0.0)
        self.assertTrue(len(audit) >= 3)


# ===========================================================================
# Carbon Equivalents Tests
# ===========================================================================


class TestCarbonEquivalents(unittest.TestCase):
    """Tests for carbon equivalents computation."""

    def test_equivalents_computation(self):
        """Verify equivalents for a known carbon score."""
        eq = compute_carbon_equivalents(21.77)
        self.assertAlmostEqual(eq.trees_needed_annual, 1.0, places=1)
        self.assertGreater(eq.equivalent_flight_miles, 0)
        self.assertGreater(eq.equivalent_streaming_hours, 0)
        self.assertGreater(eq.equivalent_smartphone_charges, 0)

    def test_zero_score_equivalents(self):
        """Zero carbon score should produce zero equivalents."""
        eq = compute_carbon_equivalents(0.0)
        self.assertEqual(eq.trees_needed_annual, 0.0)
        self.assertEqual(eq.equivalent_flight_miles, 0.0)

    def test_large_score_equivalents(self):
        """Large carbon score should produce proportionally large equivalents."""
        eq = compute_carbon_equivalents(1000.0)
        self.assertGreater(eq.trees_needed_annual, 40.0)


# ===========================================================================
# Diet Impact Tests
# ===========================================================================


class TestDietImpact(unittest.TestCase):
    """Tests for diet-based emission impact computation."""

    def test_omnivore_impact(self):
        """Omnivore diet should mention switching to vegetarian."""
        result = compute_diet_impact("omnivore")
        self.assertIn("omnivore", result)
        self.assertIn("vegetarian", result)

    def test_vegan_impact(self):
        """Vegan diet should praise the low-emission choice."""
        result = compute_diet_impact("vegan")
        self.assertIn("vegan", result)
        self.assertIn("lower", result)

    def test_vegetarian_impact(self):
        """Vegetarian diet should mention vegan as an option."""
        result = compute_diet_impact("vegetarian")
        self.assertIn("vegetarian", result)

    def test_pescatarian_impact(self):
        """Pescatarian diet should return a valid impact note."""
        result = compute_diet_impact("pescatarian")
        self.assertIn("pescatarian", result)


# ===========================================================================
# Regional Deviation Tests
# ===========================================================================


class TestRegionalDeviation(unittest.TestCase):
    """Tests for regional baseline deviation comparison."""

    def test_known_region_deviation(self):
        """US-East-eGRID should match and return valid deviations."""
        telemetry = TelemetryPayload(
            distance_miles=10.0,
            electricity_kwh=15.0,
            digital_gb=2.0,
        )
        result = get_regional_deviation("US-East-eGRID", telemetry)
        self.assertEqual(result["region_matched"], "US-East-eGRID")
        self.assertIn("weekly_baseline_averages", result)
        self.assertIn("scaled_weekly_deviations_pct", result)

    def test_unknown_region_defaults_to_national(self):
        """Unknown region should fall back to US-National."""
        telemetry = TelemetryPayload(distance_miles=5.0)
        result = get_regional_deviation("UNKNOWN-ZIP", telemetry)
        self.assertEqual(result["region_matched"], "US-National")

    def test_zero_telemetry_deviation(self):
        """Zero telemetry should produce negative deviation percentages."""
        telemetry = TelemetryPayload()
        result = get_regional_deviation("US-National", telemetry)
        devs = result["scaled_weekly_deviations_pct"]
        self.assertEqual(devs["transport_pct"], -100.0)


# ===========================================================================
# Privacy Engine Tests
# ===========================================================================


class TestPrivacyEngine(unittest.IsolatedAsyncioTestCase):
    """Tests for the on-device privacy parsing engine."""

    def setUp(self):
        self.engine = PrivacyEngine()

    def test_sms_card_scrubbing(self):
        """Credit card numbers in SMS should be scrubbed."""
        payload = RawClientLogInput(
            log_type="sms",
            content="BOFA Alert: Spent $42.50 at Chevron Gas Station on card ending in 4210.",
        )
        result, audit = self.engine.parse(payload)
        self.assertNotIn("4210", result.scrubbed_content)
        self.assertIn("[SCRUBBED]", result.scrubbed_content)
        self.assertEqual(result.extracted_metric, 42.50)
        self.assertEqual(result.metric_unit, "USD")
        self.assertEqual(result.detected_category, "fuel")
        self.assertTrue(len(audit) > 0)

    def test_sms_food_categorization(self):
        """Food-related merchants should be categorized as food."""
        payload = RawClientLogInput(
            log_type="sms",
            content="Chase Card: Spent $18.42 at Whole Foods on card #9822",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.extracted_metric, 18.42)
        self.assertEqual(result.detected_category, "food")
        self.assertNotIn("9822", result.scrubbed_content)

    def test_location_bus_detection(self):
        """GPS log with bus keyword should detect bus transport."""
        payload = RawClientLogInput(
            log_type="location",
            content="GPS Speed: 12 mph, Distance: 8.5 miles on public bus #23.",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.extracted_metric, 8.5)
        self.assertEqual(result.metric_unit, "miles")
        self.assertEqual(result.detected_category, "bus")

    def test_location_rail_detection(self):
        """GPS log with metro keyword should detect rail transport."""
        payload = RawClientLogInput(
            log_type="location",
            content="Metro ride: 15 miles at 35 mph via subway line.",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.extracted_metric, 15.0)
        self.assertEqual(result.detected_category, "rail")

    def test_network_gb_extraction(self):
        """Network log should extract GB data usage."""
        payload = RawClientLogInput(
            log_type="network",
            content="Cellular monitor update: downloaded 1.5 GB data.",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.extracted_metric, 1.5)
        self.assertEqual(result.metric_unit, "GB")
        self.assertEqual(result.detected_category, "digital_gb")

    def test_network_mb_to_gb_conversion(self):
        """MB values should be normalized to GB."""
        payload = RawClientLogInput(
            log_type="network",
            content="Data usage: 512 MB transferred today.",
        )
        result, _ = self.engine.parse(payload)
        self.assertAlmostEqual(result.extracted_metric, 0.5, places=1)
        self.assertEqual(result.metric_unit, "GB")

    def test_email_scrubbing(self):
        """Email addresses should be scrubbed from content."""
        payload = RawClientLogInput(
            log_type="sms",
            content="Receipt from john.doe@example.com for $25.00 at Shell.",
        )
        result, audit = self.engine.parse(payload)
        self.assertNotIn("john.doe@example.com", result.scrubbed_content)
        self.assertIn("[EMAIL-SCRUBBED]", result.scrubbed_content)

    def test_full_card_number_scrubbing(self):
        """Full 16-digit card numbers should be scrubbed."""
        payload = RawClientLogInput(
            log_type="sms",
            content="Transaction on card 4111-2222-3333-4444 for $50.00",
        )
        result, audit = self.engine.parse(payload)
        self.assertNotIn("4111", result.scrubbed_content)
        self.assertIn("[CARD-SCRUBBED]", result.scrubbed_content)

    def test_empty_content_extraction(self):
        """Content without extractable metrics should return 0.0."""
        payload = RawClientLogInput(
            log_type="sms",
            content="Thank you for your purchase!",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.extracted_metric, 0.0)

    def test_high_speed_implies_driving(self):
        """High speed (>25 mph) without keywords should imply driving."""
        payload = RawClientLogInput(
            log_type="location",
            content="Speed: 45 mph, Distance: 10 miles.",
        )
        result, _ = self.engine.parse(payload)
        self.assertEqual(result.detected_category, "drive_gas")


# ===========================================================================
# Security Utility Tests
# ===========================================================================


class TestSecurityUtilities(unittest.TestCase):
    """Tests for security middleware and utilities."""

    def test_cache_key_deterministic(self):
        """Same inputs should produce identical cache keys."""
        key1 = generate_cache_key("hello", "world")
        key2 = generate_cache_key("hello", "world")
        self.assertEqual(key1, key2)
        self.assertEqual(len(key1), 64)  # SHA-256 hex digest

    def test_cache_key_different_inputs(self):
        """Different inputs should produce different cache keys."""
        key1 = generate_cache_key("hello", "world")
        key2 = generate_cache_key("world", "hello")
        self.assertNotEqual(key1, key2)

    def test_sanitize_input_strips_html(self):
        """HTML tags should be stripped from user input."""
        result = sanitize_input("<script>alert('xss')</script>Hello")
        self.assertNotIn("<script>", result)
        self.assertIn("Hello", result)

    def test_sanitize_input_strips_null_bytes(self):
        """Null bytes should be removed from user input."""
        result = sanitize_input("Hello\x00World")
        self.assertNotIn("\x00", result)
        self.assertEqual(result, "HelloWorld")

    def test_sanitize_input_strips_javascript_protocol(self):
        """JavaScript protocol should be removed."""
        result = sanitize_input("javascript:alert(1)")
        self.assertNotIn("javascript:", result)

    def test_rate_limiter_allows_initial_requests(self):
        """Rate limiter should allow requests within limits."""
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        allowed, remaining = limiter.is_allowed("test_client")
        self.assertTrue(allowed)
        self.assertEqual(remaining, 4)

    def test_rate_limiter_blocks_excess_requests(self):
        """Rate limiter should block requests exceeding the limit."""
        limiter = RateLimiter(max_requests=3, window_seconds=60)
        for _ in range(3):
            limiter.is_allowed("test_client")

        allowed, remaining = limiter.is_allowed("test_client")
        self.assertFalse(allowed)
        self.assertEqual(remaining, 0)

    def test_rate_limiter_different_clients_independent(self):
        """Different clients should have independent rate limits."""
        limiter = RateLimiter(max_requests=2, window_seconds=60)
        for _ in range(2):
            limiter.is_allowed("client_a")

        allowed, _ = limiter.is_allowed("client_b")
        self.assertTrue(allowed)


# ===========================================================================
# Custom Exception Tests
# ===========================================================================


class TestCustomExceptions(unittest.TestCase):
    """Tests for the custom exception hierarchy."""

    def test_base_exception_to_dict(self):
        """EcoSphereError should serialize to dictionary."""
        exc = EcoSphereError("Test error", "TEST_CODE")
        result = exc.to_dict()
        self.assertEqual(result["error_code"], "TEST_CODE")
        self.assertEqual(result["message"], "Test error")

    def test_telemetry_validation_error(self):
        """TelemetryValidationError should have correct error code."""
        exc = TelemetryValidationError("negative value")
        self.assertEqual(exc.error_code, "TELEMETRY_VALIDATION_ERROR")

    def test_llm_provider_error(self):
        """LLMProviderError should include provider name."""
        exc = LLMProviderError("gemini", "API timeout")
        self.assertIn("GEMINI", exc.message)
        self.assertEqual(exc.provider, "gemini")

    def test_privacy_parsing_error(self):
        """PrivacyParsingError should include log type."""
        exc = PrivacyParsingError("sms", "Parse failed")
        self.assertIn("sms", exc.message)
        self.assertEqual(exc.log_type, "sms")

    def test_rate_limit_error(self):
        """RateLimitExceededError should have correct code."""
        exc = RateLimitExceededError()
        self.assertEqual(exc.error_code, "RATE_LIMIT_EXCEEDED")


# ===========================================================================
# TTL Cache Tests
# ===========================================================================


class TestTTLCache(unittest.TestCase):
    """Tests for the TTL LRU cache implementation."""

    def test_cache_set_and_get(self):
        """Cache should store and retrieve values."""
        cache = TTLCache(maxsize=10, ttl=600)
        mock_response = MagicMock()
        cache.set("key1", mock_response)
        self.assertEqual(cache.get("key1"), mock_response)

    def test_cache_miss(self):
        """Cache should return None for missing keys."""
        cache = TTLCache(maxsize=10, ttl=600)
        self.assertIsNone(cache.get("nonexistent"))

    def test_cache_eviction_on_full(self):
        """Cache should evict LRU entry when full."""
        cache = TTLCache(maxsize=2, ttl=600)
        mock1, mock2, mock3 = MagicMock(), MagicMock(), MagicMock()
        cache.set("key1", mock1)
        cache.set("key2", mock2)
        cache.set("key3", mock3)  # Should evict key1
        self.assertIsNone(cache.get("key1"))
        self.assertEqual(cache.get("key2"), mock2)
        self.assertEqual(cache.get("key3"), mock3)

    def test_cache_ttl_expiration(self):
        """Expired entries should return None."""
        cache = TTLCache(maxsize=10, ttl=0.001)  # 1ms TTL
        mock_response = MagicMock()
        cache.set("key1", mock_response)
        import time
        time.sleep(0.01)
        self.assertIsNone(cache.get("key1"))

    def test_cache_contains(self):
        """Contains check should work correctly."""
        cache = TTLCache(maxsize=10, ttl=600)
        mock_response = MagicMock()
        cache.set("key1", mock_response)
        self.assertIn("key1", cache)
        self.assertNotIn("key2", cache)


# ===========================================================================
# Mock Insight Generator Tests
# ===========================================================================


class TestMockInsightGenerator(unittest.TestCase):
    """Tests for the rule-based mock insight generator."""

    def test_mock_with_driving_telemetry(self):
        """Mock should produce insights for driving telemetry."""
        request = InsightRequest(
            baseline=BaselineProfile(),
            telemetry=TelemetryPayload(
                distance_miles=10.0, transport_mode="drive_gas"
            ),
        )
        result = generate_mock_insight(request)
        self.assertGreater(result.carbon_score_kg, 0)
        self.assertTrue(len(result.actionable_tips) > 0)
        self.assertIsNotNone(result.micro_challenge)
        self.assertEqual(result.micro_challenge.title, "Active Commuter Day")
        self.assertIsNotNone(result.carbon_equivalents)
        self.assertIsNotNone(result.diet_impact_note)

    def test_mock_with_digital_telemetry(self):
        """Mock should produce digital-relevant challenge for high GB usage."""
        request = InsightRequest(
            baseline=BaselineProfile(),
            telemetry=TelemetryPayload(digital_gb=20.0),
        )
        result = generate_mock_insight(request)
        self.assertEqual(result.micro_challenge.title, "Digital Carbon Cleanse")

    def test_mock_with_zero_telemetry(self):
        """Mock should produce valid insights even for zero telemetry."""
        request = InsightRequest(
            baseline=BaselineProfile(),
            telemetry=TelemetryPayload(),
        )
        result = generate_mock_insight(request)
        self.assertEqual(result.carbon_score_kg, 0.0)
        self.assertEqual(result.micro_challenge.title, "Meatless Monday")


# ===========================================================================
# FastAPI Endpoint Integration Tests
# ===========================================================================


class TestFastAPIEndpoints(unittest.IsolatedAsyncioTestCase):
    """Integration tests for FastAPI endpoints."""

    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint(self):
        """GET /health should return service health status."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertIn("version", data)
        self.assertIn("llm_provider", data)

    def test_simulator_root_page(self):
        """GET / should return the HTML simulator page."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("EcoSphere Edge AI", response.text)

    def test_telemetry_ingestion_valid(self):
        """POST /api/v1/telemetry should accept valid payloads."""
        payload = {
            "distance_miles": 15.0,
            "transport_mode": "drive_gas",
            "digital_gb": 1.2,
        }
        response = self.client.post("/api/v1/telemetry", json=payload)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertGreater(data["carbon_score_kg"], 0)

    def test_telemetry_ingestion_negative_rejected(self):
        """POST /api/v1/telemetry should reject negative values (422)."""
        payload = {
            "distance_miles": -15.0,
            "transport_mode": "drive_gas",
        }
        response = self.client.post("/api/v1/telemetry", json=payload)
        self.assertEqual(response.status_code, 422)
        data = response.json()
        self.assertEqual(data["status"], "validation_error")
        self.assertIn("cannot be negative", data["message"])

    def test_telemetry_batch_ingestion(self):
        """POST /api/v1/telemetry/batch should process multiple payloads."""
        payloads = [
            {"distance_miles": 5.0, "transport_mode": "drive_gas"},
            {"distance_miles": 10.0, "transport_mode": "drive_ev"},
        ]
        response = self.client.post("/api/v1/telemetry/batch", json=payloads)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["batch_count"], 2)
        self.assertGreater(data["total_co2_kg"], 0)

    def test_telemetry_history(self):
        """GET /api/v1/telemetry/history should return records."""
        # First ingest a record
        self.client.post(
            "/api/v1/telemetry",
            json={"distance_miles": 5.0, "transport_mode": "bus"},
        )
        response = self.client.get("/api/v1/telemetry/history")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertGreater(data["count"], 0)

    def test_carbon_equivalents_endpoint(self):
        """POST /api/v1/carbon/equivalents should return equivalents."""
        payload = {
            "distance_miles": 20.0,
            "transport_mode": "drive_gas",
        }
        response = self.client.post(
            "/api/v1/carbon/equivalents", json=payload
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("trees_needed_annual", data)
        self.assertIn("equivalent_flight_miles", data)

    def test_simulator_parse_sms_log(self):
        """POST /simulator/parse-raw-log should parse and scrub SMS."""
        payload = {
            "log_type": "sms",
            "content": "Chase Card: Spent $18.42 at Whole Foods on card #9822",
        }
        response = self.client.post(
            "/simulator/parse-raw-log", json=payload
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["extracted_metric"], 18.42)
        self.assertEqual(data["detected_category"], "food")
        self.assertNotIn("9822", data["scrubbed_content"])

    def test_simulator_parse_location_log(self):
        """POST /simulator/parse-raw-log should parse GPS logs."""
        payload = {
            "log_type": "location",
            "content": "Drove 25 miles at 55 mph on highway.",
        }
        response = self.client.post(
            "/simulator/parse-raw-log", json=payload
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["extracted_metric"], 25.0)

    def test_simulator_parse_network_log(self):
        """POST /simulator/parse-raw-log should parse network logs."""
        payload = {
            "log_type": "network",
            "content": "Wi-Fi: Consumed 3.2 GB of data today.",
        }
        response = self.client.post(
            "/simulator/parse-raw-log", json=payload
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["extracted_metric"], 3.2)
        self.assertEqual(data["metric_unit"], "GB")

    @patch("google.genai.Client")
    def test_insights_generation_gemini_mocked(self, mock_genai_client):
        """POST /api/v1/insights/generate should work with mocked Gemini."""
        mock_instance = MagicMock()
        mock_genai_client.return_value = mock_instance

        mock_response = MagicMock()
        mock_response.text = json.dumps(
            {
                "carbon_score_kg": 12.5,
                "calculation_audit": "10 miles by SUV = 8.2 kg + 5 kWh = 4.3 kg",
                "actionable_tips": [
                    "Unplug your gaming console when not in use.",
                    "Combine grocery trips to reduce short drives.",
                ],
                "micro_challenge": {
                    "title": "Digital Carbon Cleanse",
                    "description": "Stream on Wi-Fi instead of cellular data.",
                    "potential_co2_savings_kg": 0.4,
                },
            }
        )

        mock_instance.aio.models.generate_content = AsyncMock(
            return_value=mock_response
        )

        with (
            patch(
                "app.services.llm_orchestrator.settings"
            ) as mock_settings,
        ):
            mock_settings.LLM_PROVIDER = "gemini"
            mock_settings.LLM_MODEL = "gemini-3.5-flash"
            # Create a proper SecretStr mock
            mock_secret = MagicMock()
            mock_secret.get_secret_value.return_value = "test_mock_api_key"
            mock_settings.GEMINI_API_KEY = mock_secret
            mock_settings.OPENAI_API_KEY = MagicMock()
            mock_settings.OPENAI_API_KEY.get_secret_value.return_value = ""
            mock_settings.has_gemini_key.return_value = True
            mock_settings.has_openai_key.return_value = False
            # Copy over CO2 factors
            mock_settings.CO2E_DRIVE_GAS = 0.36
            mock_settings.CO2E_DRIVE_EV = 0.08
            mock_settings.CO2E_BUS = 0.15
            mock_settings.CO2E_RAIL = 0.08
            mock_settings.CO2E_WALK_BIKE = 0.00
            mock_settings.CO2E_ELECTRICITY_KWH = 0.39
            mock_settings.CO2E_GAS_LITER = 2.31
            mock_settings.CO2E_DIGITAL_GB = 0.02
            mock_settings.CO2E_SPEND_FOOD = 0.22
            mock_settings.CO2E_SPEND_CLOTHING = 0.15
            mock_settings.CO2E_SPEND_FUEL = 1.20
            mock_settings.CO2E_SPEND_GENERAL = 0.10

            payload = {
                "baseline": {
                    "region_zip": "US-East-eGRID",
                    "diet_type": "omnivore",
                    "home_size_sqft": 1500.0,
                    "commute_method": "drive_gas",
                },
                "telemetry": {
                    "distance_miles": 10.0,
                    "transport_mode": "drive_gas",
                    "digital_gb": 2.0,
                },
            }

            response = self.client.post(
                "/api/v1/insights/generate", json=payload
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["carbon_score_kg"], 12.5)

    def test_security_headers_present(self):
        """All responses should include OWASP security headers."""
        response = self.client.get("/health")
        self.assertEqual(
            response.headers.get("X-Content-Type-Options"), "nosniff"
        )
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(
            response.headers.get("X-XSS-Protection"), "1; mode=block"
        )
        self.assertIn("X-Request-ID", response.headers)

    def test_request_id_tracking(self):
        """Each response should have a unique X-Request-ID."""
        resp1 = self.client.get("/health")
        resp2 = self.client.get("/health")
        id1 = resp1.headers.get("X-Request-ID")
        id2 = resp2.headers.get("X-Request-ID")
        self.assertIsNotNone(id1)
        self.assertIsNotNone(id2)
        self.assertNotEqual(id1, id2)


# ===========================================================================
# Schema Validation Tests
# ===========================================================================


class TestSchemaValidation(unittest.TestCase):
    """Tests for Pydantic schema validation."""

    def test_invalid_transport_mode_rejected(self):
        """Invalid transport mode should raise ValueError."""
        with self.assertRaises(Exception):
            TelemetryPayload(transport_mode="helicopter")

    def test_invalid_spend_category_rejected(self):
        """Invalid spend category should raise ValueError."""
        with self.assertRaises(Exception):
            TelemetryPayload(spend_category="luxury")

    def test_invalid_diet_type_rejected(self):
        """Invalid diet type should raise ValueError."""
        with self.assertRaises(Exception):
            BaselineProfile(diet_type="carnivore")

    def test_negative_distance_rejected(self):
        """Negative distance should fail Pydantic validation."""
        with self.assertRaises(Exception):
            TelemetryPayload(distance_miles=-10.0)

    def test_valid_payload_accepted(self):
        """All valid values should be accepted."""
        payload = TelemetryPayload(
            distance_miles=10.0,
            transport_mode="drive_gas",
            digital_gb=2.0,
            electricity_kwh=5.0,
            gas_liters=3.0,
            spend_dollars=25.0,
            spend_category="food",
        )
        self.assertEqual(payload.distance_miles, 10.0)
        self.assertEqual(payload.transport_mode, "drive_gas")


# ===========================================================================
# Constants Integrity Tests
# ===========================================================================


class TestConstants(unittest.TestCase):
    """Tests to verify constants integrity."""

    def test_transport_modes_frozen(self):
        """Transport modes should be a frozenset."""
        self.assertIsInstance(VALID_TRANSPORT_MODES, frozenset)
        self.assertEqual(len(VALID_TRANSPORT_MODES), 5)

    def test_spend_categories_frozen(self):
        """Spend categories should be a frozenset."""
        self.assertIsInstance(VALID_SPEND_CATEGORIES, frozenset)
        self.assertEqual(len(VALID_SPEND_CATEGORIES), 4)

    def test_log_types_frozen(self):
        """Log types should be a frozenset."""
        self.assertIsInstance(VALID_LOG_TYPES, frozenset)
        self.assertEqual(len(VALID_LOG_TYPES), 3)

    def test_carbon_equivalents_positive(self):
        """All carbon equivalent constants should be positive."""
        self.assertGreater(KG_CO2_PER_TREE_YEAR, 0)
        self.assertGreater(KG_CO2_PER_FLIGHT_MILE, 0)
        self.assertGreater(KG_CO2_PER_STREAMING_HOUR, 0)
        self.assertGreater(KG_CO2_PER_SMARTPHONE_CHARGE, 0)


if __name__ == "__main__":
    suite = unittest.TestLoader().loadTestsFromModule(__import__(__name__))
    unittest.TextTestRunner(verbosity=2).run(suite)
