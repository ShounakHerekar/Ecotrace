"""
Custom exception hierarchy for the EcoSphere Edge AI platform.

Provides structured, domain-specific exceptions with error codes
for consistent API error responses and debugging traceability.
"""

__all__ = [
    "EcoSphereError",
    "TelemetryValidationError",
    "LLMProviderError",
    "PrivacyParsingError",
    "RateLimitExceededError",
    "CacheError",
]


class EcoSphereError(Exception):
    """Base exception for all EcoSphere application errors.

    Attributes:
        message: Human-readable error description.
        error_code: Machine-readable error identifier for API responses.
    """

    def __init__(
        self,
        message: str = "An unexpected error occurred.",
        error_code: str = "ECOSPHERE_ERROR",
    ) -> None:
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)

    def to_dict(self) -> dict:
        """Serialize the exception to a dictionary for JSON responses.

        Returns:
            Dictionary with ``error_code`` and ``message`` keys.
        """
        return {
            "error_code": self.error_code,
            "message": self.message,
        }


class TelemetryValidationError(EcoSphereError):
    """Raised when an incoming telemetry payload fails validation.

    Examples:
        >>> raise TelemetryValidationError("distance_miles cannot be negative")
    """

    def __init__(self, message: str = "Telemetry validation failed.") -> None:
        super().__init__(message, error_code="TELEMETRY_VALIDATION_ERROR")


class LLMProviderError(EcoSphereError):
    """Raised when an LLM provider fails to generate a response.

    Attributes:
        provider: Name of the LLM provider that failed (e.g. ``gemini``).
    """

    def __init__(
        self,
        provider: str,
        message: str = "LLM generation failed.",
    ) -> None:
        self.provider = provider
        super().__init__(
            f"[{provider.upper()}] {message}",
            error_code="LLM_PROVIDER_ERROR",
        )


class PrivacyParsingError(EcoSphereError):
    """Raised when the privacy parsing engine encounters an unrecoverable issue.

    Attributes:
        log_type: The type of log that caused the parsing failure.
    """

    def __init__(
        self,
        log_type: str,
        message: str = "Privacy parsing failed.",
    ) -> None:
        self.log_type = log_type
        super().__init__(
            f"[log_type={log_type}] {message}",
            error_code="PRIVACY_PARSING_ERROR",
        )


class RateLimitExceededError(EcoSphereError):
    """Raised when a client exceeds the configured API rate limit."""

    def __init__(
        self,
        message: str = "Rate limit exceeded. Please retry after cooldown.",
    ) -> None:
        super().__init__(message, error_code="RATE_LIMIT_EXCEEDED")


class CacheError(EcoSphereError):
    """Raised when an internal caching operation fails unexpectedly."""

    def __init__(self, message: str = "Cache operation failed.") -> None:
        super().__init__(message, error_code="CACHE_ERROR")
