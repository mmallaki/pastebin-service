"""Per-IP sliding window rate limiter using Redis counters."""

import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from datetime import datetime, timezone

from app.core.database import redis_client
from app.core import settings

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Tracks per-IP request counts in Redis. Returns 429 when limits exceeded.
    Bypasses /health and /metrics so probes aren't counted."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in ("/health", "/metrics"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = datetime.now(timezone.utc)

        minute_key = f"rate_limit:{client_ip}:{now.strftime('%Y%m%d%H%M')}"
        hour_key = f"rate_limit:{client_ip}:{now.strftime('%Y%m%d%H')}"

        try:
            pipe = redis_client.pipeline()
            pipe.incr(minute_key)
            pipe.expire(minute_key, 60)
            pipe.incr(hour_key)
            pipe.expire(hour_key, 3600)
            results = await pipe.execute()

            minute_count = results[0]
            hour_count = results[2]
        except Exception as e:
            logger.warning("Redis unavailable, skipping rate limit: %s", e)
            return await call_next(request)

        if minute_count > settings.RATE_LIMIT_PER_MINUTE:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again later."},
                headers={
                    "Retry-After": "60",
                    "X-RateLimit-Limit": str(settings.RATE_LIMIT_PER_MINUTE),
                    "X-RateLimit-Remaining": "0",
                }
            )

        if hour_count > settings.RATE_LIMIT_PER_HOUR:
            return JSONResponse(
                status_code=429,
                content={"detail": "Hourly rate limit exceeded. Try again later."},
                headers={
                    "Retry-After": "3600",
                    "X-RateLimit-Limit": str(settings.RATE_LIMIT_PER_HOUR),
                    "X-RateLimit-Remaining": "0",
                }
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(settings.RATE_LIMIT_PER_MINUTE)
        response.headers["X-RateLimit-Remaining"] = str(
            max(0, settings.RATE_LIMIT_PER_MINUTE - minute_count)
        )
        response.headers["X-RateLimit-HourLimit"] = str(settings.RATE_LIMIT_PER_HOUR)
        response.headers["X-RateLimit-HourRemaining"] = str(
            max(0, settings.RATE_LIMIT_PER_HOUR - hour_count)
        )
        return response
