"""FastAPI application entrypoint — sets up middleware, routes, and background tasks."""

import asyncio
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


async def _cleanup_loop():
    """Background task that deletes expired pastes every 60 seconds."""
    while True:
        try:
            await cleanup_expired_pastes()
        except Exception as e:
            logger.error("Cleanup error: %s", e)
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create DB tables. Shutdown: cancel cleanup task, dispose engine."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    task = asyncio.create_task(_cleanup_loop())
    yield
    task.cancel()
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


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.VERSION}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
async def root():
    return {"message": "Pastebin Service API", "docs": "/docs"}


@app.get("/view/{share_key}")
async def view_share(share_key: str):
    """Serve a standalone HTML page for sharing pastes via short URL."""
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="theme-color" content="#080c10">
<title>Paste - {share_key}</title>
<link rel="stylesheet" href="/static/style.css?v=5">
<link rel="stylesheet" href="{HIGHLIGHT_JS_CDN}/styles/github-dark.min.css">
</head>
<body>
<main style="max-width:640px;margin:0 auto;padding:0 16px;padding-top:24px">
<div id="loading" class="empty-state">Loading paste...</div>
<div id="paste-view" style="display:none">
<a class="back" href="/static/index.html">&larr; Home</a>
<h2 id="paste-title"></h2>
<div class="meta">
<span id="paste-lang" class="badge"></span>
<span id="paste-date"></span>
<span id="paste-views"></span>
</div>
<div class="sunken">
<pre><code id="paste-code"></code></pre>
</div>
<div class="row">
<button class="btn-copy" onclick="copyKey()">Copy Key</button>
<button class="btn-copy" onclick="copyLink()">Copy Link</button>
</div>
</div>
<div id="not-found" style="display:none;text-align:center;padding:40px 16px">
<div style="font-size:48px;margin-bottom:16px">?</div>
<h2 style="color:var(--text);margin-bottom:8px">Paste not found</h2>
<p style="color:var(--dim);font-size:14px;margin-bottom:24px">This paste may have been deleted or expired.</p>
<a href="/static/index.html" style="display:inline-block;background:var(--accent);color:#fff;border:none;padding:10px 24px;border-radius:6px;font-size:14px;text-decoration:none">Create New Paste</a>
</div>
</main>
<script src="{HIGHLIGHT_JS_CDN}/highlight.min.js"></script>
<script>
const SHARE_KEY = '{share_key}';
function copyToClipboard(text) {{
  if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).catch(() => fbCopy(text));
  else fbCopy(text);
}}
function fbCopy(text) {{
  const t = document.createElement('textarea');
  t.value = text; t.style.position = 'fixed'; t.style.left = '-9999px';
  document.body.appendChild(t); t.select(); document.execCommand('copy');
  document.body.removeChild(t);
}}
function copyKey() {{ copyToClipboard(SHARE_KEY); showToast('Copied'); }}
function copyLink() {{ copyToClipboard(location.href); showToast('Link copied'); }}
function showToast(msg) {{
  let t = document.getElementById('toast');
  if (!t) {{ t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; document.body.appendChild(t); }}
  t.textContent = msg; t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 2000);
}}
fetch('/api/v1/view/' + SHARE_KEY)
  .then(r => {{ if (!r.ok) throw new Error(); return r.json(); }})
  .then(p => {{
    document.getElementById('loading').style.display = 'none';
    document.getElementById('paste-view').style.display = 'block';
    document.getElementById('paste-title').textContent = p.title || 'Untitled';
    document.getElementById('paste-lang').textContent = p.language;
    document.getElementById('paste-date').textContent = new Date(p.created_at).toLocaleString();
    document.getElementById('paste-views').textContent = p.views + ' view' + (p.views !== 1 ? 's' : '');
    const code = document.getElementById('paste-code');
    code.textContent = p.content;
    code.className = 'language-' + p.language;
    if (window.hljs) hljs.highlightElement(code);
    document.title = (p.title || 'Untitled') + ' - Pastebin';
  }})
  .catch(() => {{
    document.getElementById('loading').style.display = 'none';
    document.getElementById('not-found').style.display = 'block';
  }});
</script>
</body>
</html>"""
    return HTMLResponse(content=html)


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
