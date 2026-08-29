"""Message formatting templates for the Telegram bot."""


def format_status(health: dict) -> str:
    """Format service health status."""
    icons = {"backend": "🟢", "postgres": "🟢", "redis": "🟢", "prometheus": "🟢", "grafana": "🟢"}
    lines = ["<b>Service Status</b>\n"]
    for service, ok in health.items():
        icon = icons.get(service, "⚪")
        if not ok:
            icon = "🔴"
        lines.append(f"  {icon} {service.title()}: {'UP' if ok else 'DOWN'}")
    return "\n".join(lines)


def format_stats(stats: dict) -> str:
    """Format paste statistics."""
    return (
        f"<b>Paste Statistics</b>\n\n"
        f"  Total pastes: <b>{int(stats.get('pastebin_total_pastes', 0))}</b>\n"
        f"  Active pastes: <b>{int(stats.get('pastebin_active_pastes', 0))}</b>\n"
        f"  Created today: <b>{int(stats.get('pastebin_pastes_today', 0))}</b>"
    )


def format_requests(rate: float, error_rate: float, latency: float) -> str:
    """Format request metrics."""
    return (
        f"<b>Request Metrics</b>\n\n"
        f"  Request rate: <b>{rate:.1f}</b> req/s\n"
        f"  Error rate: <b>{error_rate:.1f}%</b>\n"
        f"  Latency (p95): <b>{latency:.0f}ms</b>"
    )


def format_paste_view(paste: dict) -> str:
    """Format a paste for display in Telegram."""
    lines = [
        f"<b>{paste.get('title', 'Untitled')}</b>",
        f"Language: <code>{paste.get('language', 'text')}</code>",
        f"Views: {paste.get('views', 0)}",
        f"Share key: <code>{paste.get('share_key', '?')}</code>",
        f"Created: {paste.get('created_at', '?')}",
    ]
    content = paste.get("content", "")
    if len(content) > 500:
        content = content[:500] + "..."
    lines.append(f"\n<pre>{content}</pre>")
    return "\n".join(lines)


def format_paste_list(pastes: list[dict], total: int) -> str:
    """Format a list of pastes."""
    if not pastes:
        return "No pastes found."
    lines = [f"<b>Recent Pastes</b> ({total} total)\n"]
    for p in pastes[:10]:
        title = p.get("title") or "Untitled"
        lines.append(f"  /view_{p['share_key'][:8]} — {title}")
    return "\n".join(lines)


def format_languages(languages: list[str]) -> str:
    """Format supported languages."""
    return "<b>Supported Languages</b>\n\n" + ", ".join(f"<code>{l}</code>" for l in languages)
