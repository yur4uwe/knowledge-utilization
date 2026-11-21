"""
Security, authentication, and sliding-window rate limiting for the REST API.
"""

import time
from collections import defaultdict
from typing import Any, Final

from fastapi import Header, HTTPException, status

API_KEYS: dict[str, dict[str, Any]] = {
    "key-public-demo": {
        "role": "public",
        "description": "Public Guest / Read-only Public",
    },
    "key-operator-demo": {
        "role": "operator",
        "description": "Grid Operator (Public + Internal)",
    },
    "key-admin-demo": {
        "role": "admin",
        "description": "Chief Dispatcher / Full Access",
    },
}

RATE_LIMIT_MAX_REQUESTS: Final[int] = 20
RATE_LIMIT_WINDOW_SECONDS: Final[float] = 60.0


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter per API key."""

    def __init__(
        self,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.history: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str) -> tuple[bool, int]:
        """
        Checks if request is within limits.
        Returns (is_allowed, retry_after_seconds).
        """
        now = time.time()
        timestamps = self.history[key]
        active = [t for t in timestamps if now - t < self.window_seconds]
        self.history[key] = active

        if len(active) >= self.max_requests:
            retry_after = int(self.window_seconds - (now - active[0])) + 1
            return False, max(1, retry_after)

        self.history[key].append(now)
        return True, 0


# Shared rate limiter instance and legacy dict reference for backwards compatibility
rate_limiter = SlidingWindowRateLimiter()
request_history = rate_limiter.history


def authenticate(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, Any]:
    """Authenticates API key via header X-API-Key or Authorization Bearer token."""
    token = x_api_key
    if not token and authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials. Provide 'X-API-Key' header or 'Authorization: Bearer <key>'.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    user_info = API_KEYS.get(token)
    if not user_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key provided.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    allowed, retry_after = rate_limiter.is_allowed(token)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded ({rate_limiter.max_requests} requests/min). "
                f"Please try again in {retry_after} seconds."
            ),
            headers={"Retry-After": str(retry_after)},
        )

    return {"api_key": token, **user_info}
