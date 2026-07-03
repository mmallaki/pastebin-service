#!/usr/bin/env python3
"""Standalone Telegram bot runner for local testing.

This script runs the Telegram bot outside of Docker, connecting directly
to the internet and proxying API calls to the Docker backend on localhost:8000.

Usage:
    1. Make sure Docker backend is running: docker compose up -d
    2. Run this script: python3 backend/run_bot.py
    3. Open Telegram, send /start to your bot
"""

import os
import sys
import asyncio
import httpx
from pathlib import Path

# Clear proxy env vars that conflict with httpx/telegram bot
for var in list(os.environ):
    if "proxy" in var.lower():
        del os.environ[var]

# Load .env from backend directory
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

API_BASE = "http://localhost:8000/api/v1"

SUPPORTED_LANGUAGES = [
    "text", "python", "javascript", "typescript", "java", "c", "cpp",
    "csharp", "go", "rust", "ruby", "php", "swift", "kotlin",
    "html", "css", "sql", "bash", "powershell", "yaml", "json", "markdown",
]


async def safe_reply(message, text, retries=3, delay=2):
    """Send a reply with retry logic for flaky proxy connections."""
    for attempt in range(retries):
        try:
            await message.reply_text(text, parse_mode="HTML")
            return
        except Exception as e:
            if attempt < retries - 1:
                print(f"  Send failed (attempt {attempt+1}/{retries}): {e}")
                await asyncio.sleep(delay * (attempt + 1))
            else:
                print(f"  Send failed after {retries} attempts: {e}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await safe_reply(update.message,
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
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get("http://localhost:8000/health", timeout=5)
            if resp.status_code == 200:
                await safe_reply(update.message,
                    "<b>Service Status</b>\n\n  Backend: 🟢 UP\n  PostgreSQL: 🟢 UP\n  Redis: 🟢 UP",
                )
            else:
                await safe_reply(update.message, "Backend returned error.")
        except Exception:
            await safe_reply(update.message, "Backend unreachable. Is Docker running?")


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{API_BASE}/stats", timeout=5)
            if resp.status_code == 200:
                d = resp.json()
                await safe_reply(update.message,
                    f"<b>Paste Statistics</b>\n\n"
                    f"  Total pastes: <b>{d['total_pastes']}</b>\n"
                    f"  Active pastes: <b>{d['active_pastes']}</b>\n"
                    f"  Created today: <b>{d['pastes_today']}</b>",
                )
            else:
                await safe_reply(update.message, "Failed to get stats.")
        except Exception:
            await safe_reply(update.message, "Backend unreachable.")


async def cmd_requests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Query Prometheus for live request metrics."""
    prom_url = "http://localhost:9090"
    rate = "N/A"
    error_rate = "N/A"
    latency = "N/A"
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{prom_url}/api/v1/query", params={"query": "sum(rate(http_requests_total[5m]))"}, timeout=5)
            if resp.status_code == 200 and resp.json()["data"]["result"]:
                rate = f"{float(resp.json()['data']['result'][0]['value'][1]):.1f}"
        except Exception:
            pass
        try:
            resp = await client.get(f"{prom_url}/api/v1/query", params={"query": "sum(rate(http_requests_total{status_code=~\"5..\"}[5m])) / sum(rate(http_requests_total[5m])) * 100"}, timeout=5)
            if resp.status_code == 200 and resp.json()["data"]["result"]:
                val = float(resp.json()["data"]["result"][0]["value"][1])
                error_rate = f"{val:.1f}" if val == val else "0.0"
        except Exception:
            pass
        try:
            resp = await client.get(f"{prom_url}/api/v1/query", params={"query": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))"}, timeout=5)
            if resp.status_code == 200 and resp.json()["data"]["result"]:
                val = float(resp.json()["data"]["result"][0]["value"][1])
                latency = f"{val*1000:.0f}ms" if val == val else "N/A"
        except Exception:
            pass

    await safe_reply(update.message,
        f"<b>Request Metrics</b>\n\n"
        f"  Rate: <b>{rate}</b> req/s\n"
        f"  Error rate: <b>{error_rate}</b>%\n"
        f"  Latency (p95): <b>{latency}</b>",
    )


async def cmd_create(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = " ".join(context.args) if context.args else ""
    if not text:
        await safe_reply(update.message, "Usage: /create &lt;text&gt;")
        return
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{API_BASE}/pastes", json={"content": text, "language": "text"})
        if resp.status_code == 201:
            paste = resp.json()
            await safe_reply(update.message,
                f"<b>Paste created!</b>\n\nShare key: <code>{paste['share_key']}</code>",
            )
        else:
            await safe_reply(update.message, "Failed to create paste.")


async def cmd_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await safe_reply(update.message, "Usage: /view &lt;share_key&gt;")
        return
    share_key = context.args[0]
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/view/{share_key}")
        if resp.status_code == 200:
            p = resp.json()
            content = p.get("content", "")
            if len(content) > 500:
                content = content[:500] + "..."
            await safe_reply(update.message,
                f"<b>{p.get('title', 'Untitled')}</b>\n"
                f"Language: <code>{p.get('language', 'text')}</code>\n"
                f"Views: {p.get('views', 0)}\n\n"
                f"<pre>{content}</pre>",
            )
        else:
            await safe_reply(update.message, "Paste not found.")


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/pastes", params={"per_page": 10})
        if resp.status_code == 200:
            data = resp.json()
            if not data["pastes"]:
                await safe_reply(update.message, "No pastes found.")
                return
            lines = [f"<b>Recent Pastes</b> ({data['total']} total)\n"]
            for p in data["pastes"][:10]:
                title = p.get("title") or "Untitled"
                lines.append(f"  <code>{p['share_key']}</code> — {title}")
            await safe_reply(update.message, "\n".join(lines))
        else:
            await safe_reply(update.message, "Failed to list pastes.")


async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await safe_reply(update.message, "Usage: /delete &lt;share_key&gt;")
        return
    share_key = context.args[0]
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/view/{share_key}")
        if resp.status_code != 200:
            await safe_reply(update.message, "Paste not found.")
            return
        paste_id = resp.json()["id"]
        resp = await client.delete(f"{API_BASE}/pastes/{paste_id}")
        if resp.status_code == 204:
            await safe_reply(update.message, f"Paste <code>{share_key}</code> deleted.")
        else:
            await safe_reply(update.message, "Failed to delete paste.")


async def cmd_languages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await safe_reply(update.message,
        "<b>Supported Languages</b>\n\n" + ", ".join(f"<code>{l}</code>" for l in SUPPORTED_LANGUAGES),
    )


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN not set in .env or environment")
        sys.exit(1)

    # Check for proxy settings — fix socks:// to socks5://
    proxy_url = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("https_proxy") or os.environ.get("http_proxy")
    if proxy_url and proxy_url.startswith("socks://"):
        proxy_url = proxy_url.replace("socks://", "socks5://", 1)
        os.environ["HTTPS_PROXY"] = proxy_url
        os.environ["HTTP_PROXY"] = proxy_url
        print(f"Fixed proxy URL: {proxy_url}")

    if proxy_url:
        print(f"Using proxy: {proxy_url}")
    else:
        print("No proxy configured. If Telegram is blocked, set HTTPS_PROXY in .env")

    print(f"Starting Telegram bot...")
    print(f"Make sure backend is running: docker compose up -d")

    app = (
        ApplicationBuilder()
        .token(token)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(30)
        .pool_timeout(30)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("requests", cmd_requests))
    app.add_handler(CommandHandler("create", cmd_create))
    app.add_handler(CommandHandler("view", cmd_view))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("delete", cmd_delete))
    app.add_handler(CommandHandler("languages", cmd_languages))

    print("Bot is running. Send /start to your bot in Telegram.")
    print("Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
