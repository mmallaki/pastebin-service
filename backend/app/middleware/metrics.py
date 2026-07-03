"""Prometheus metrics middleware — tracks request count and latency."""

import time
import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core import settings

logger = logging.getLogger(__name__)

if settings.PROMETHEUS_ENABLED:
    from prometheus_client import Counter, Histogram

    REQUEST_COUNT = Counter(
        'http_requests_total',
        'Total HTTP requests',
        ['method', 'endpoint', 'status_code']
    )

    REQUEST_LATENCY = Histogram(
        'http_request_duration_seconds',
        'HTTP request latency',
        ['method', 'endpoint']
    )


class MetricsMiddleware(BaseHTTPMiddleware):
    """Collects request count and latency for Prometheus monitoring."""

    async def dispatch(self, request: Request, call_next):
        start_time = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as e:
            logger.error("Request failed: %s %s — %s", request.method, request.url.path, e)
            raise
        duration = time.monotonic() - start_time

        if settings.PROMETHEUS_ENABLED:
            REQUEST_COUNT.labels(
                method=request.method,
                endpoint=request.url.path,
                status_code=response.status_code
            ).inc()

            REQUEST_LATENCY.labels(
                method=request.method,
                endpoint=request.url.path
            ).observe(duration)

        return response
