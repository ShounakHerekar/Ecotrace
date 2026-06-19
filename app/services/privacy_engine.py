"""
Privacy engine for on-device PII scrubbing and metric extraction.

Simulates the local on-device privacy parsing layer that intercepts
raw SMS receipts, GPS logs, and network data — scrubbing personally
identifiable information while extracting only anonymous numeric metrics.

In production, this engine runs entirely on the user's mobile device
via an Edge LLM, ensuring raw data never leaves the device.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Pattern

from app.core.constants import (
    LOG_TYPE_LOCATION,
    LOG_TYPE_NETWORK,
    LOG_TYPE_SMS,
    VALID_LOG_TYPES,
)
from app.core.exceptions import PrivacyParsingError
from app.models.schemas import LocalParsingResult, RawClientLogInput

__all__ = ["PrivacyEngine", "PrivacyAuditEntry"]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pre-compiled regex patterns (compiled once at module load for efficiency)
# ---------------------------------------------------------------------------

# PII patterns
_RE_CARD_FULL: Pattern[str] = re.compile(
    r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b"
)
_RE_CARD_ENDING: Pattern[str] = re.compile(
    r"\b(?:ending in|card|acct)\s*#?\d{4}\b", re.IGNORECASE
)
_RE_SALUTATION: Pattern[str] = re.compile(
    r"\b(?:dear|hi|hello|member)\s+[A-Z][a-z]+\b", re.IGNORECASE
)
_RE_EMAIL: Pattern[str] = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
)
_RE_PHONE: Pattern[str] = re.compile(
    r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
)
_RE_SSN: Pattern[str] = re.compile(
    r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b"
)

# Metric extraction patterns
_RE_CURRENCY: Pattern[str] = re.compile(
    r"(?:\$|USD)\s*(\d+(?:\.\d{2})?)", re.IGNORECASE
)
_RE_CURRENCY_ALT: Pattern[str] = re.compile(
    r"(\d+(?:\.\d{2})?)\s*(?:dollars|usd|\$)", re.IGNORECASE
)
_RE_DISTANCE: Pattern[str] = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mi|mile|miles)", re.IGNORECASE
)
_RE_SPEED: Pattern[str] = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mph|km/h|speed)", re.IGNORECASE
)
_RE_DATA_GB: Pattern[str] = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:gb|gigabyte|gigabytes)", re.IGNORECASE
)
_RE_DATA_MB: Pattern[str] = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mb|megabyte|megabytes)", re.IGNORECASE
)

# Merchant category keyword sets (frozen for immutability)
_FUEL_KEYWORDS: frozenset = frozenset({
    "shell", "chevron", "gas", "petrol", "bp", "exxon", "fuel",
})
_FOOD_KEYWORDS: frozenset = frozenset({
    "food", "dining", "starbucks", "grocery", "whole foods",
    "mcdonalds", "uber eats", "restaurant",
})
_CLOTHING_KEYWORDS: frozenset = frozenset({
    "zara", "h&m", "nike", "clothing", "apparel", "nordstrom", "asos",
})

# Transport detection keywords
_RAIL_KEYWORDS: frozenset = frozenset({"train", "subway", "metro", "rail"})
_BUS_KEYWORDS: frozenset = frozenset({"bus"})
_EV_KEYWORDS: frozenset = frozenset({"ev", "tesla", "electric vehicle"})
_DRIVE_KEYWORDS: frozenset = frozenset({"drive", "car", "highway"})
_WALK_BIKE_KEYWORDS: frozenset = frozenset({"walk", "bike", "run"})


# ---------------------------------------------------------------------------
# Privacy Audit Trail
# ---------------------------------------------------------------------------

@dataclass
class PrivacyAuditEntry:
    """Records what PII was detected and scrubbed (without storing actual PII).

    Attributes:
        pii_type: Category of PII detected (e.g. ``credit_card``, ``email``).
        count: Number of instances found and scrubbed.
        replacement: The placeholder text used in place of the PII.
    """
    pii_type: str
    count: int
    replacement: str


# ---------------------------------------------------------------------------
# Privacy Engine
# ---------------------------------------------------------------------------

class PrivacyEngine:
    """On-device privacy parsing engine.

    Processes raw client-side logs (SMS, GPS, network) to:
    1. Scrub all personally identifiable information (PII).
    2. Extract anonymous numeric metrics (dollars, miles, GB).
    3. Classify the data into carbon-relevant categories.
    4. Generate a privacy audit trail showing what was scrubbed.

    Example:
        >>> engine = PrivacyEngine()
        >>> result, audit = engine.parse(RawClientLogInput(
        ...     log_type="sms",
        ...     content="Spent $42.50 at Chevron on card 4210"
        ... ))
        >>> result.extracted_metric
        42.5
        >>> audit[0].pii_type
        'credit_card_ending'
    """

    def parse(
        self,
        payload: RawClientLogInput,
    ) -> tuple[LocalParsingResult, List[PrivacyAuditEntry]]:
        """Parse a raw client log, scrub PII, and extract metrics.

        Args:
            payload: Raw log input containing ``log_type`` and ``content``.

        Returns:
            A tuple of ``(LocalParsingResult, list[PrivacyAuditEntry])``.

        Raises:
            PrivacyParsingError: If the log_type is not recognized.
        """
        log_type = payload.log_type.lower()
        if log_type not in VALID_LOG_TYPES:
            raise PrivacyParsingError(
                log_type=log_type,
                message=f"Unsupported log type: '{log_type}'. "
                f"Valid types: {sorted(VALID_LOG_TYPES)}",
            )

        content = payload.content
        audit_entries: List[PrivacyAuditEntry] = []

        # --- Phase 1: PII Scrubbing ---
        scrubbed = self._scrub_pii(content, audit_entries)

        # --- Phase 2: Metric Extraction ---
        extracted_val = 0.0
        unit = "none"
        category = "general"

        if log_type == LOG_TYPE_SMS:
            extracted_val, unit, category = self._extract_sms_metrics(content)
        elif log_type == LOG_TYPE_LOCATION:
            extracted_val, unit, category = self._extract_location_metrics(content)
        elif log_type == LOG_TYPE_NETWORK:
            extracted_val, unit, category = self._extract_network_metrics(content)

        logger.info(
            "Privacy parse complete: type=%s, metric=%.2f %s, category=%s, "
            "pii_scrubbed=%d",
            log_type,
            extracted_val,
            unit,
            category,
            len(audit_entries),
        )

        result = LocalParsingResult(
            original_content=content,
            scrubbed_content=scrubbed,
            extracted_metric=round(extracted_val, 2),
            metric_unit=unit,
            detected_category=category,
        )
        return result, audit_entries

    # ----- Private helpers -----

    def _scrub_pii(
        self,
        content: str,
        audit: List[PrivacyAuditEntry],
    ) -> str:
        """Apply all PII scrubbing patterns to the content.

        Args:
            content: Raw text to scrub.
            audit: List to append audit entries to (mutated in place).

        Returns:
            Scrubbed text with all PII replaced by placeholders.
        """
        scrubbed = content

        # Full credit card numbers (16 digits)
        matches = _RE_CARD_FULL.findall(scrubbed)
        if matches:
            scrubbed = _RE_CARD_FULL.sub("[CARD-SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("credit_card_full", len(matches), "[CARD-SCRUBBED]"))

        # Partial card numbers (ending in XXXX)
        matches = _RE_CARD_ENDING.findall(scrubbed)
        if matches:
            scrubbed = _RE_CARD_ENDING.sub("ending in [SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("credit_card_ending", len(matches), "[SCRUBBED]"))

        # Names after salutations
        matches = _RE_SALUTATION.findall(scrubbed)
        if matches:
            scrubbed = _RE_SALUTATION.sub("[SALUTATION-SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("personal_name", len(matches), "[SALUTATION-SCRUBBED]"))

        # Email addresses
        matches = _RE_EMAIL.findall(scrubbed)
        if matches:
            scrubbed = _RE_EMAIL.sub("[EMAIL-SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("email_address", len(matches), "[EMAIL-SCRUBBED]"))

        # Phone numbers
        matches = _RE_PHONE.findall(scrubbed)
        if matches:
            scrubbed = _RE_PHONE.sub("[PHONE-SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("phone_number", len(matches), "[PHONE-SCRUBBED]"))

        # Social Security Numbers
        matches = _RE_SSN.findall(scrubbed)
        if matches:
            scrubbed = _RE_SSN.sub("[SSN-SCRUBBED]", scrubbed)
            audit.append(PrivacyAuditEntry("ssn", len(matches), "[SSN-SCRUBBED]"))

        return scrubbed

    @staticmethod
    def _extract_sms_metrics(content: str) -> tuple[float, str, str]:
        """Extract financial metrics and merchant category from SMS logs."""
        extracted_val = 0.0
        unit = "none"
        category = "general"

        currency_match = _RE_CURRENCY.search(content)
        if not currency_match:
            currency_match = _RE_CURRENCY_ALT.search(content)

        if currency_match:
            extracted_val = float(currency_match.group(1))
            unit = "USD"

        # Categorize merchant using keyword lookup
        content_lower = content.lower()
        if any(kw in content_lower for kw in _FUEL_KEYWORDS):
            category = "fuel"
        elif any(kw in content_lower for kw in _FOOD_KEYWORDS):
            category = "food"
        elif any(kw in content_lower for kw in _CLOTHING_KEYWORDS):
            category = "clothing"

        return extracted_val, unit, category

    @staticmethod
    def _extract_location_metrics(content: str) -> tuple[float, str, str]:
        """Extract distance and transport mode from GPS/location logs."""
        extracted_val = 0.0
        unit = "none"
        category = "walk_bike"  # Default to lowest-emission mode

        distance_match = _RE_DISTANCE.search(content)
        if distance_match:
            extracted_val = float(distance_match.group(1))
            unit = "miles"

        speed = 0.0
        speed_match = _RE_SPEED.search(content)
        if speed_match:
            speed = float(speed_match.group(1))

        content_lower = content.lower()

        # Transport mode detection (priority order: specific → general)
        if any(kw in content_lower for kw in _RAIL_KEYWORDS):
            category = "rail"
        elif any(kw in content_lower for kw in _BUS_KEYWORDS):
            category = "bus"
        elif any(kw in content_lower for kw in _EV_KEYWORDS):
            category = "drive_ev"
        elif speed > 25 or any(kw in content_lower for kw in _DRIVE_KEYWORDS):
            category = "drive_gas"
        elif (0 < speed <= 15) or any(kw in content_lower for kw in _WALK_BIKE_KEYWORDS):
            category = "walk_bike"
        else:
            # Speed-based fallback heuristic
            if speed > 25:
                category = "drive_gas"
            elif speed > 8:
                category = "bus"
            else:
                category = "walk_bike"

        return extracted_val, unit, category

    @staticmethod
    def _extract_network_metrics(content: str) -> tuple[float, str, str]:
        """Extract data usage metrics from network logs."""
        extracted_val = 0.0
        unit = "none"

        data_match = _RE_DATA_GB.search(content)
        if data_match:
            extracted_val = float(data_match.group(1))
            unit = "GB"
        else:
            mb_match = _RE_DATA_MB.search(content)
            if mb_match:
                extracted_val = float(mb_match.group(1)) / 1024.0
                unit = "GB"

        return extracted_val, unit, "digital_gb"


# Module-level singleton for reuse across requests
privacy_engine = PrivacyEngine()
