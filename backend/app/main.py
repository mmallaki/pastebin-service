"""FastAPI application entrypoint — sets up middleware, routes, and background tasks."""

import asyncio
import html
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response, HTMLResponse

from app.core import settings
from app.core.database import engine, Base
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create DB tables, start bot. Shutdown: cancel tasks, stop bot, dispose engine."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
async def root() -> dict:
    return {"message": "Pastebin Service API", "docs": "/docs"}


@app.get("/view/{share_key}")
async def view_share(share_key: str) -> HTMLResponse:
    """Serve a standalone HTML page for sharing pastes via short URL."""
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
