"""FastAPI application entrypoint — sets up middleware, routes, and background tasks."""

import asyncio
import html
import logging
import re
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from alembic import command
from alembic.config import Config
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse, Response, HTMLResponse

from app.core import settings
from app.core.database import engine, get_db
from app.api.v1.routes import router as api_router
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.metrics import MetricsMiddleware
from app.services import cleanup_expired_pastes

logger = logging.getLogger(__name__)

# Telegram bot (lazy init — only starts if token is configured)
_bot_app = None


async def _cleanup_loop() -> None:
    """Background task that deletes expired pastes every 60 seconds."""
    while True:
        try:
            await cleanup_expired_pastes()
        except Exception as e:
            logger.error("Cleanup error: %s", e)
        await asyncio.sleep(60)


async def _start_telegram_bot() -> None:
    """Initialize and start the Telegram bot polling loop. Non-fatal on failure."""
    global _bot_app
    if not settings.TELEGRAM_BOT_TOKEN:
        return

    from telegram.ext import ApplicationBuilder, CommandHandler
    from app.bot.handlers import (
        cmd_start, cmd_help, cmd_status, cmd_stats, cmd_requests,
        cmd_create, cmd_view, cmd_list, cmd_delete, cmd_languages,
    )

    _bot_app = (
        ApplicationBuilder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .build()
    )

    _bot_app.add_handler(CommandHandler("start", cmd_start))
    _bot_app.add_handler(CommandHandler("help", cmd_help))
    _bot_app.add_handler(CommandHandler("status", cmd_status))
    _bot_app.add_handler(CommandHandler("stats", cmd_stats))
    _bot_app.add_handler(CommandHandler("requests", cmd_requests))
    _bot_app.add_handler(CommandHandler("create", cmd_create))
    _bot_app.add_handler(CommandHandler("view", cmd_view))
    _bot_app.add_handler(CommandHandler("list", cmd_list))
    _bot_app.add_handler(CommandHandler("delete", cmd_delete))
    _bot_app.add_handler(CommandHandler("languages", cmd_languages))

    try:
        await _bot_app.initialize()
        await _bot_app.start()
        await _bot_app.updater.start_polling()
        logger.info("Telegram bot started")
    except Exception as e:
        logger.warning("Telegram bot failed to start (will retry): %s", e)
        _bot_app = None


async def _stop_telegram_bot() -> None:
    """Stop the Telegram bot gracefully."""
    global _bot_app
    if _bot_app:
        await _bot_app.updater.stop()
        await _bot_app.stop()
        await _bot_app.shutdown()
        _bot_app = None
        logger.info("Telegram bot stopped")


async def _bot_retry_loop() -> None:
    """Retry starting the bot every 30 seconds until it succeeds."""
    while True:
        if _bot_app is None and settings.TELEGRAM_BOT_TOKEN:
            await _start_telegram_bot()
        await asyncio.sleep(30)


_MIGRATION_LOCK_KEY = 727411  # arbitrary constant for the Postgres advisory lock


def _upgrade_database_sync() -> None:
    """Run `alembic upgrade head` synchronously.

    Executed in a worker thread: the async alembic env.py calls asyncio.run(),
    which must not observe an already-running event loop.
    """
    ini_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    command.upgrade(Config(str(ini_path)), "head")


async def _run_migrations() -> None:
    """Apply pending database migrations.

    Serialized across replicas with a Postgres advisory lock — alembic itself
    has no cross-process locking, and k8s runs 2 replicas.
    """
    if engine.url.get_backend_name() == "sqlite":
        await asyncio.to_thread(_upgrade_database_sync)
        return
    async with engine.connect() as conn:
        await conn.execute(
            text("SELECT pg_advisory_lock(:key)"), {"key": _MIGRATION_LOCK_KEY}
        )
        try:
            await asyncio.to_thread(_upgrade_database_sync)
        finally:
            await conn.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": _MIGRATION_LOCK_KEY}
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: apply DB migrations, start bot. Shutdown: cancel tasks, stop bot, dispose engine."""
    await _run_migrations()
    cleanup_task = asyncio.create_task(_cleanup_loop())
    bot_task = asyncio.create_task(_bot_retry_loop())
    yield
    cleanup_task.cancel()
    bot_task.cancel()
    await _stop_telegram_bot()
    await engine.dispose()


app = FastAPI(
    title="Pastebin Service API",
    description="A comprehensive pastebin service with syntax highlighting and expiration",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(MetricsMiddleware)

app.include_router(api_router, prefix="/api/v1")

HIGHLIGHT_JS_CDN = "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0"
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"


@app.get("/health")
async def health_check() -> dict:
    return {"status": "healthy", "version": settings.VERSION}


@app.get("/health/ready")
async def readiness_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Deep readiness probe — verifies PostgreSQL and Redis connectivity.

    /health stays a lightweight process-level check (K8s liveness);
    /health/ready is for readiness probes and the Telegram bot /status.
    """
    details: dict = {"database": False, "redis": False}
    try:
        await db.execute(text("SELECT 1"))
        details["database"] = True
    except Exception as e:
        logger.warning("Readiness: database check failed: %s", e)
    try:
        from app.core import database as dbmod

        await dbmod.redis_client.ping()
        details["redis"] = True
    except Exception as e:
        logger.warning("Readiness: redis check failed: %s", e)

    ready = all(details.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "degraded",
            **details,
            "version": settings.VERSION,
        },
    )


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
async def root() -> dict:
    return {"message": "Pastebin Service API", "docs": "/docs"}


@app.get("/view/{share_key}")
async def view_share(share_key: str) -> HTMLResponse:
    """Serve a standalone HTML page for sharing pastes via short URL."""
    # Share keys are 8-char lowercase alphanumerics (see app.models.generate_share_key).
    # Reject anything else before it reaches str.format() below — braces or quotes
    # in the key would crash formatting (500) or inject into the template.
    if not re.fullmatch(r"[a-z0-9]{8}", share_key):
        raise HTTPException(status_code=404, detail="Invalid share key")
    escaped_key = html.escape(share_key)
    template_path = TEMPLATE_DIR / "share_view.html"
    template = template_path.read_text()
    page_html = template.format(
        share_key=escaped_key,
        highlight_cdn=HIGHLIGHT_JS_CDN,
    )
    return HTMLResponse(content=page_html)


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
