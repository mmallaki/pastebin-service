"""Telegram bot command handlers for paste management and monitoring."""

import httpx
from telegram import Update
from telegram.ext import ContextTypes

from app.constants import SUPPORTED_LANGUAGES
from app.core import settings
from app.bot.monitoring import (
    get_service_health,
    get_paste_stats,
    get_request_rate,
    get_error_rate,
    get_latency_p95,
)
from app.bot.templates import (
    format_status,
    format_stats,
    format_requests,
    format_paste_view,
    format_paste_list,
    format_languages,
)

API_BASE = f"{settings.BACKEND_URL}/api/v1"


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start — welcome message."""
    await update.message.reply_text(
        "<b>Welcome to Pastebin Bot!</b>\n\n"
        "Create, view, and manage pastes directly from Telegram.\n\n"
        "Commands:\n"
        "/status — Service health\n"
        "/stats — Paste statistics\n"
        "/requests — Request metrics\n"
        "/create &lt;text&gt; — Create a paste\n"
        "/view &lt;share_key&gt; — View a paste\n"
        "/list — List recent pastes\n"
        "/delete &lt;share_key&gt; — Delete a paste\n"
        "/languages — Supported languages\n"
        "/help — Show this message",
        parse_mode="HTML",
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help — show all commands."""
    await cmd_start(update, context)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /status — service health check."""
    health = await get_service_health()
    await update.message.reply_text(format_status(health), parse_mode="HTML")


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /stats — paste statistics."""
    stats = await get_paste_stats()
    await update.message.reply_text(format_stats(stats), parse_mode="HTML")


async def cmd_requests(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /requests — request rate, error rate, latency."""
    rate = await get_request_rate()
    error_rate = await get_error_rate()
    latency = await get_latency_p95()
    await update.message.reply_text(
        format_requests(rate, error_rate, latency), parse_mode="HTML"
    )


async def cmd_create(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /create <text> — create a paste."""
    text = " ".join(context.args) if context.args else ""
    if not text:
        await update.message.reply_text("Usage: /create &lt;text&gt;", parse_mode="HTML")
        return

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{API_BASE}/pastes",
            json={"content": text, "language": "text"},
        )

    if resp.status_code == 201:
        paste = resp.json()
        await update.message.reply_text(
            f"<b>Paste created!</b>\n\n"
            f"Share key: <code>{paste['share_key']}</code>\n"
            f"View: /view {paste['share_key']}",
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text("Failed to create paste.")


async def cmd_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /view <share_key> — view a paste."""
    if not context.args:
        await update.message.reply_text("Usage: /view &lt;share_key&gt;", parse_mode="HTML")
        return

    share_key = context.args[0]
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/view/{share_key}")

    if resp.status_code == 200:
        paste = resp.json()
        await update.message.reply_text(format_paste_view(paste), parse_mode="HTML")
    else:
        await update.message.reply_text("Paste not found.")


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /list — list recent pastes."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/pastes", params={"per_page": 10})

    if resp.status_code == 200:
        data = resp.json()
        text = format_paste_list(data["pastes"], data["total"])
        await update.message.reply_text(text, parse_mode="HTML")
    else:
        await update.message.reply_text("Failed to list pastes.")


async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /delete <share_key> — delete a paste."""
    if not context.args:
        await update.message.reply_text("Usage: /delete &lt;share_key&gt;", parse_mode="HTML")
        return

    share_key = context.args[0]

    # First, look up the paste by share key to get its ID
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/view/{share_key}")
        if resp.status_code != 200:
            await update.message.reply_text("Paste not found.")
            return
        paste_id = resp.json()["id"]

        resp = await client.delete(
            f"{API_BASE}/pastes/{paste_id}",
            headers={"X-Admin-Key": settings.ADMIN_API_KEY},
        )
        if resp.status_code == 204:
            await update.message.reply_text(f"Paste <code>{share_key}</code> deleted.", parse_mode="HTML")
        else:
            await update.message.reply_text("Failed to delete paste.")


async def cmd_languages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /languages — list supported languages."""
    await update.message.reply_text(format_languages(SUPPORTED_LANGUAGES), parse_mode="HTML")
