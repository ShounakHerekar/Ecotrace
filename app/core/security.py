"""
Security middleware and utilities for the EcoSphere Edge AI platform.

Provides:
- Sliding-window rate limiter (in-memory token bucket).
- Security headers middleware (OWASP best practices).
- Request ID middleware for distributed tracing.
- Cache key generation utility using SHA-256.
"""

import hashlib
import logging
import time
import uuid
from collections import defaultdict
from typing import Dict, List, Tuple

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.constants import MAX_REQUESTS_PER_MINUTE

__all__ = [
    "RateLimiter",
    "rate_limiter",
    "SecurityHeadersMiddleware",
    "RequestIDMiddleware",
    "generate_cache_key",
    "sanitize_input",
]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Rate Limiter
# ---------------------------------------------------------------------------

class RateLimiter:
    """In-memory sliding-window rate limiter.

    Tracks timestamps of recent requests per client and rejects
    clients that exceed the configured threshold within the window.

    Args:
        max_requests: Maximum allowed requests within the window.
        window_seconds: Duration of the sliding window in seconds.

    Example:
        >>> limiter = RateLimiter(max_requests=10, window_seconds=60)
        >>> allowed, remaining = limiter.is_allowed("192.168.1.1")
    """

    __slots__ = ("max_requests", "window_seconds", "_requests")

    def __init__(
        self,
        max_requests: int = MAX_REQUESTS_PER_MINUTE,
        window_seconds: int = 60,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, List[float]] = defaultdict(list)

    def is_allowed(self, client_id: str) -> Tuple[bool, int]:
        """Check whether a client is allowed to make a request.

        Args:
            client_id: Unique identifier for the client (e.g. IP address).

        Returns:
            A tuple of ``(is_allowed, remaining_requests)``.
        """
        now = time.time()
        window_start = now - self.window_seconds

        # Prune expired timestamps
        self._requests[client_id] = [
            ts for ts in self._requests[client_id] if ts > window_start
        ]

        current_count = len(self._requests[client_id])

        if current_count >= self.max_requests:
            logger.warning("Rate limit exceeded for client %s", client_id)
            return False, 0

        self._requests[client_id].append(now)
        return True, self.max_requests - current_count - 1


# Module-level singleton instance
rate_limiter = RateLimiter()


# ---------------------------------------------------------------------------
# Security Headers Middleware
# ---------------------------------------------------------------------------

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Injects OWASP-recommended security headers into every HTTP response.

    Headers applied:
    - ``X-Content-Type-Options: nosniff``
    - ``X-Frame-Options: DENY``
    - ``X-XSS-Protection: 1; mode=block``
    - ``Referrer-Policy: strict-origin-when-cross-origin``
    - ``Permissions-Policy: geolocation=(), camera=(), microphone=()``
    """

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), camera=(), microphone=()"
        )
        return response


# ---------------------------------------------------------------------------
# Request ID Middleware
# ---------------------------------------------------------------------------

class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attaches a unique UUID request ID to every request/response pair.

    The ID is stored in ``request.state.request_id`` for downstream
    use in logging and error reporting, and returned to the caller in
    the ``X-Request-ID`` response header.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        logger.info(
            "[%s] %s %s",
            request_id,
            request.method,
            request.url.path,
        )

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# ---------------------------------------------------------------------------
# Utility Functions
# ---------------------------------------------------------------------------

def generate_cache_key(*args: str) -> str:
    """Generate a deterministic SHA-256 cache key from input strings.

    Args:
        *args: Variable number of strings to include in the hash.

    Returns:
        A 64-character hex digest suitable for use as a cache key.

    Example:
        >>> generate_cache_key("baseline_json", "telemetry_json")
        'a3f2b8c1...'
    """
    hasher = hashlib.sha256()
    for arg in args:
        hasher.update(arg.encode("utf-8"))
    return hasher.hexdigest()


def sanitize_input(text: str) -> str:
    """Remove potentially dangerous characters from user-provided text.

    Strips HTML tags, script injections, and null bytes to prevent
    XSS and injection attacks on raw log inputs.

    Args:
        text: Raw user input string.

    Returns:
        Sanitized string with dangerous characters removed.
    """
    import re

    # Remove null bytes
    text = text.replace("\x00", "")
    # Strip HTML/script tags
    text = re.sub(r"<[^>]*>", "", text)
    # Remove javascript: protocol
    text = re.sub(r"javascript:", "", text, flags=re.IGNORECASE)
    return text
