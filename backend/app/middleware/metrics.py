"""Prometheus metrics middleware — tracks request count and latency."""

import re
import time
import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core import settings

logger = logging.getLogger(__name__)

# UUIDs and share keys in path segments → normalized placeholders
_PATH_PARAM_RE = re.compile(
    r'/(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-z]{8})(/|$)',
    re.IGNORECASE,
)


def _normalize_path(path: str) -> str:
    """Replace dynamic path segments with placeholders to prevent label cardinality explosion."""
    return _PATH_PARAM_RE.sub(r'/{id}\1', path)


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

    async def dispatch(self, request: Request, call_next) -> Response:
        start_time = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as e:
            logger.error("Request failed: %s %s — %s", request.method, request.url.path, e)
            raise
        duration = time.monotonic() - start_time

        if settings.PROMETHEUS_ENABLED:
            endpoint = _normalize_path(request.url.path)
            REQUEST_COUNT.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=response.status_code
            ).inc()

            REQUEST_LATENCY.labels(
                method=request.method,
                endpoint=endpoint
            ).observe(duration)

        return response
