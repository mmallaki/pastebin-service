"""Prometheus query helpers for the Telegram bot."""

import logging

import httpx

from app.core import settings

logger = logging.getLogger(__name__)


async def query_prometheus(expr: str) -> dict | None:
    """Execute an instant Prometheus query and return the result."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{settings.PROMETHEUS_URL}/api/v1/query", params={"query": expr})
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == "success":
                return data["data"]
    return None


async def get_service_health() -> dict:
    """Check backend deep health (PostgreSQL/Redis via /health/ready)."""
    result = {"backend": False, "postgres": False, "redis": False}
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{settings.BACKEND_URL}/health/ready", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                result["backend"] = True
                result["postgres"] = bool(data.get("database"))
                result["redis"] = bool(data.get("redis"))
        except Exception as e:
            logger.warning("Failed to reach backend at %s: %s", settings.BACKEND_URL, e)
    return result


async def get_paste_stats() -> dict:
    """Get paste count statistics from Prometheus."""
    stats = {}
    for name in ("pastebin_total_pastes", "pastebin_active_pastes", "pastebin_pastes_today"):
        data = await query_prometheus(name)
        if data and data.get("result"):
            stats[name] = float(data["result"][0]["value"][1])
        else:
            stats[name] = 0
    return stats


async def get_request_rate() -> float:
    """Get current requests per second."""
    data = await query_prometheus('sum(rate(http_requests_total[5m]))')
    if data and data.get("result"):
        return float(data["result"][0]["value"][1])
    return 0.0


async def get_error_rate() -> float:
    """Get 5xx error rate as a percentage."""
    data = await query_prometheus(
        'sum(rate(http_requests_total{status_code=~"5.."}[5m])) / sum(rate(http_requests_total[5m])) * 100'
    )
    if data and data.get("result"):
        val = data["result"][0]["value"][1]
        if val != "NaN":
            return float(val)
    return 0.0


async def get_latency_p95() -> float:
    """Get p95 latency in milliseconds."""
    data = await query_prometheus(
        'histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))'
    )
    if data and data.get("result"):
        val = data["result"][0]["value"][1]
        if val != "NaN":
            return float(val) * 1000
    return 0.0


async def get_top_endpoints(limit: int = 5) -> list[dict]:
    """Get top endpoints by request count."""
    data = await query_prometheus(
        f'topk({limit}, sum(http_requests_total) by (endpoint, method))'
    )
    if data and data.get("result"):
        return [
            {
                "endpoint": r["metric"].get("endpoint", "?"),
                "method": r["metric"].get("method", "?"),
                "count": float(r["value"][1]),
            }
            for r in data["result"]
        ]
    return []
