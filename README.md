# Pastebin Service

A self-hosted pastebin alternative with Telegram bot integration, Prometheus/Grafana monitoring, and full Kubernetes deployment support.

Built with **FastAPI**, **PostgreSQL**, **Redis**, and a **Matrix-themed** frontend.

## Features

- **Paste CRUD** — Create, read, list, and delete pastes with unique share keys
- **Syntax Highlighting** — 22 languages via highlight.js with a dark theme
- **Expiration** — Auto-expire pastes after 10min, 1hr, 1day, 1week, or never
- **Share Keys** — 8-character alphanumeric keys for easy sharing (`/view/abc123xy`)
- **Search & Filter** — Full-text search, language filtering, paginated results
- **Rate Limiting** — Redis-backed per-IP sliding window (per-minute and per-hour)
- **Telegram Bot** — Create, view, list, and delete pastes from Telegram
- **Prometheus Metrics** — Request rate, latency histograms, error rate, paste counts
- **Grafana Dashboard** — Pre-built dashboard with QPS, latency percentiles, and more
- **Kubernetes Ready** — Full K8s manifests with health probes and resource limits
- **CI/CD** — GitHub Actions pipeline with test, build, and Docker Hub push

## Architecture

```
                    ┌─────────────┐
                    │    Nginx    │
                    │  (reverse   │
                    │   proxy)    │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
       ┌──────▼──────┐ ┌──▼───┐ ┌──────▼──────┐
       │   FastAPI   │ │Static│ │  /view/{key} │
       │   Backend   │ │Files │ │  HTML Page   │
       └──────┬──────┘ └──────┘ └─────────────┘
              │
    ┌─────────┼─────────┐
    │         │         │
┌───▼───┐ ┌──▼──┐ ┌────▼────┐
│Postgres│ │Redis│ │Telegram │
│  (DB)  │ │(Cache│ │  Bot    │
└────────┘ └─────┘ └─────────┘
```

## Quick Start

### Docker Compose (recommended)

```bash
# Clone and configure
git clone https://github.com/mmallaki/pastebin-service.git
cd pastebin-service
cp backend/.env.example backend/.env
# Edit backend/.env with your settings

# Start all services
docker compose up -d

# Verify
curl http://127.0.0.1/health          # via nginx
curl http://127.0.0.1/health/ready    # deep check: PostgreSQL + Redis
```

> Tip: use `127.0.0.1` instead of `localhost` — on some Windows/macOS setups
> `localhost` resolves to `::1` first and connections to Docker-published
> ports time out.

### Service URLs

| Service | URL |
|---------|-----|
| Frontend | `http://127.0.0.1/` |
| API | `http://127.0.0.1/api/v1/...` |
| API Docs (Swagger) | `http://127.0.0.1/docs` |
| API Docs (ReDoc) | `http://127.0.0.1/redoc` |
| Health Check | `http://127.0.0.1/health` |
| Readiness (DB + Redis) | `http://127.0.0.1/health/ready` |
| Backend (loopback only, for run_bot.py) | `http://127.0.0.1:8000` |
| Prometheus | `http://127.0.0.1:9090` |
| Grafana | `http://127.0.0.1:3000` (admin / `GRAFANA_ADMIN_PASSWORD`, default `admin`) |

### Containers & Images

Containers get fixed, predictable names (prefix `pastebin-`), and locally
built images are tagged with their Docker Hub names:

| Container | Image | Role |
|-----------|-------|------|
| `pastebin-nginx` | `mmallaki13/pastebin-nginx` | reverse proxy + static frontend |
| `pastebin-backend` | `mmallaki13/pastebin-backend` | FastAPI app |
| `pastebin-postgres` | `postgres:16-alpine` | database |
| `pastebin-redis` | `redis:7-alpine` | cache / rate limiting |
| `pastebin-prometheus` | `prom/prometheus:v2.53.0` | metrics (loopback only) |
| `pastebin-grafana` | `grafana/grafana:11.1.0` | dashboards |

```bash
docker logs -f pastebin-backend                       # follow app logs
docker exec -it pastebin-postgres psql -U pastebin    # DB shell
docker compose push                                   # publish the images
```

### Local Development (without Docker)

```bash
# Backend
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Start PostgreSQL and Redis locally, then:
uvicorn app.main:app --reload --port 8000

# Run tests
python -m pytest tests/ -v
```

## API Reference

### Paste Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/pastes` | Create a new paste |
| `GET` | `/api/v1/pastes/{id}` | Get a paste by UUID |
| `GET` | `/api/v1/view/{share_key}` | Get a paste by share key (increments views) |
| `GET` | `/api/v1/pastes` | List pastes with filters |
| `DELETE` | `/api/v1/pastes/{id}` | Delete a paste (requires `X-Delete-Token` or `X-Admin-Key`) |
| `GET` | `/api/v1/stats` | Aggregate statistics |
| `GET` | `/api/v1/languages` | Supported language list |

### Create a Paste

```bash
curl -X POST http://localhost:8000/api/v1/pastes \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Hello World",
    "content": "print(\"hello world\")",
    "language": "python",
    "expiration": "1day"
  }'
```

Response:
```json
{
  "id": "2d853781-1234-5678-abcd-ef0123456789",
  "share_key": "a1b2c3d4",
  "delete_token": "9f2c4e7a1b8d3f6a5c0e2b4d8f1a3c5e",
  "title": "Hello World",
  "content": "print(\"hello world\")",
  "language": "python",
  "expiration": "1day",
  "views": 0,
  "created_at": "2026-07-06T12:00:00Z",
  "updated_at": "2026-07-06T12:00:00Z",
  "expires_at": "2026-07-07T12:00:00Z"
}
```

> The `delete_token` is only returned at creation time — store it if you want
> to be able to delete the paste later.

### List with Filters

```bash
# List recent Python pastes
curl "http://localhost:8000/api/v1/pastes?language=python&per_page=10"

# Search pastes
curl "http://localhost:8000/api/v1/pastes?search=hello"
```

### Share a Paste

Share the link: `http://localhost:8000/view/a1b2c3d4`

This serves a standalone HTML page with syntax highlighting, copy buttons, and a clean UI.

### Delete a Paste

Deleting is authorized with one of two headers:

| Header | Scope | Source |
|--------|-------|--------|
| `X-Delete-Token` | That single paste | Returned in the create response (the web UI stores it and shows the Delete button only for pastes you created) |
| `X-Admin-Key` | Any paste | `ADMIN_API_KEY` in `backend/.env` (used by the Telegram bot) |

```bash
curl -X DELETE http://localhost:8000/api/v1/pastes/2d853781-1234-5678-abcd-ef0123456789 \
  -H "X-Delete-Token: 9f2c4e7a1b8d3f6a5c0e2b4d8f1a3c5e"

# Or with the admin key (e.g. for the Telegram bot / admin scripts):
curl -X DELETE http://localhost:8000/api/v1/pastes/2d853781-1234-5678-abcd-ef0123456789 \
  -H "X-Admin-Key: $ADMIN_API_KEY"
```

Unauthorized deletes return `403`; unknown pastes return `404`.

### Rate Limit Headers

All API responses include rate limit headers:

```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 59
X-RateLimit-HourLimit: 1000
X-RateLimit-HourRemaining: 999
```

## Telegram Bot Setup

### 1. Create a Bot

1. Open Telegram, search for **@BotFather**
2. Send `/newbot`
3. Choose a display name and username (must end in `bot`)
4. Copy the bot token

### 2. Get Your Chat ID

1. Open your bot, send any message
2. Open in browser: `https://api.telegram.org/botYOUR_TOKEN/getUpdates`
3. Find `"chat":{"id":123456789}` — that's your chat ID

### 3. Configure

Edit `backend/.env`:

```env
TELEGRAM_BOT_TOKEN=your_token_here
TELEGRAM_CHAT_ID=your_chat_id_here

# If Telegram is blocked in your country:
HTTPS_PROXY=socks5://127.0.0.1:2080
```

### 4. Run the Bot

```bash
# Option A: Standalone (recommended for local testing)
cd pastebin-service
python3 -m venv backend/venv
source backend/venv/bin/activate
pip install -r backend/requirements.txt
python3 backend/run_bot.py

# Option B: Inside Docker (set TELEGRAM_BOT_TOKEN in .env)
docker compose up -d
```

### Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message with command list |
| `/help` | Show available commands |
| `/status` | Service health check (backend, Postgres, Redis) |
| `/stats` | Paste statistics (total, active, today) |
| `/requests` | Live metrics from Prometheus (QPS, error rate, p95 latency) |
| `/create <text>` | Create a new paste |
| `/view <key>` | View a paste by share key |
| `/list` | List 10 most recent pastes |
| `/delete <key>` | Delete a paste |
| `/languages` | List supported languages |

## Monitoring

### Prometheus

- **URL**: `http://localhost:9090`
- Scrapes the backend every 15 seconds
- Custom metrics exported:

| Metric | Type | Description |
|--------|------|-------------|
| `http_requests_total` | counter | Requests by method, normalized endpoint, and status |
| `http_request_duration_seconds` | histogram | Response latency distribution |
| `pastebin_total_pastes` | gauge | Total pastes in database |
| `pastebin_active_pastes` | gauge | Non-expired pastes |
| `pastebin_pastes_today` | gauge | Pastes created today |

### Grafana

- **URL**: `http://localhost:3000` (admin/admin)
- Pre-provisioned dashboard: **Pastebin Overview**
- Panels: QPS, error rate, p50/p95/p99 latency, paste counts, top endpoints

## Configuration

All settings are configured via environment variables or `backend/.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `POSTGRES_SERVER` | `localhost` | PostgreSQL host |
| `POSTGRES_USER` | `pastebin` | PostgreSQL user |
| `POSTGRES_PASSWORD` | *(empty)* | PostgreSQL password |
| `POSTGRES_DB` | `pastebin` | PostgreSQL database name |
| `POSTGRES_PORT` | `5432` | PostgreSQL port |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_DB` | `0` | Redis database number |
| `CORS_ORIGINS` | `[]` | Allowed CORS origins |
| `ADMIN_API_KEY` | *(empty)* | Admin key for `X-Admin-Key` deletion (Telegram bot); empty disables it |
| `RATE_LIMIT_PER_MINUTE` | `60` | Per-IP requests per minute |
| `RATE_LIMIT_PER_HOUR` | `1000` | Per-IP requests per hour |
| `PROMETHEUS_ENABLED` | `true` | Enable Prometheus metrics |
| `BACKEND_URL` | `http://localhost:8000` | Backend URL (for bot/monitoring) |
| `PROMETHEUS_URL` | `http://localhost:9090` | Prometheus URL (for bot queries) |
| `TELEGRAM_BOT_TOKEN` | *(empty)* | Telegram bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | *(empty)* | Telegram chat ID |
| `HTTPS_PROXY` | *(empty)* | SOCKS5 proxy for Telegram API |

## Database Migrations (Alembic)

Schema changes are managed with Alembic. On startup the backend runs
`alembic upgrade head` automatically (serialized across replicas with a
Postgres advisory lock), so every deploy converges to the current schema —
including databases created by earlier versions.

Creating a new migration after changing the models:

```bash
cd backend
alembic revision --autogenerate -m "add author column"
alembic upgrade head          # apply locally
alembic downgrade -1          # step back if needed
```

- Migrations target **PostgreSQL** (the production database).
- `alembic.ini` lives in `backend/`; the database URL comes from the same
  `POSTGRES_*` / `DATABASE_URL` settings as the app.
- The baseline revision (`0001`) is idempotent: it creates the table on fresh
  databases and upgrades legacy `create_all`-era tables in place.

## Kubernetes Deployment

```bash
# Deploy all resources
./k8s/deploy.sh

# Or manually:
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/config.yaml
kubectl apply -f k8s/postgres.yaml
kubectl apply -f k8s/redis.yaml
kubectl apply -f k8s/backend.yaml
kubectl apply -f k8s/nginx.yaml
kubectl apply -f k8s/ingress.yaml
```

**Requirements:**
- `kubectl` configured with cluster access
- Docker Hub credentials in `~/.docker/config.json`
- `.env` file with secrets (for ConfigMap/Secret creation)

**Included manifests:**
- Namespace, ConfigMap, Secrets
- Deployments with health probes and resource limits
- Services for internal networking
- Ingress for external access

## Docker Images & Releases

CI publishes images to Docker Hub on every push to `master` and on `v*` tags:

| Tag | Published when | Use |
|-----|----------------|-----|
| `latest` | every `master` push | current stable — used by `k8s/deploy.sh` |
| `sha-<short>` | every `master` push | exact commit — pin this to roll back |
| `1.2.3` | when you push git tag `v1.2.3` | immutable release |

Cut a release:

```bash
git tag v1.0.0
git push origin v1.0.0
# -> publishes :1.0.0 and :sha-<short> to Docker Hub
```

## Project Structure

```
pastebin-service/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   │   └── routes.py         # 7 REST API endpoints
│   │   ├── bot/
│   │   │   ├── handlers.py       # 10 Telegram command handlers
│   │   │   ├── monitoring.py     # Prometheus query helpers
│   │   │   └── templates.py      # Message formatting
│   │   ├── core/
│   │   │   ├── __init__.py       # Settings (pydantic-settings)
│   │   │   └── database.py       # SQLAlchemy engine, Redis client
│   │   ├── middleware/
│   │   │   ├── metrics.py        # Prometheus request tracking
│   │   │   └── rate_limit.py     # Per-IP sliding window limiter
│   │   ├── models/
│   │   │   └── __init__.py       # Paste model with share keys
│   │   ├── schemas/
│   │   │   └── __init__.py       # Pydantic request/response models
│   │   ├── services/
│   │   │   └── __init__.py       # Business logic, caching, cleanup
│   │   ├── constants.py          # Shared constants
│   │   └── main.py               # FastAPI app, lifespan, middleware
│   ├── templates/
│   │   └── share_view.html       # Share page HTML template
│   ├── tests/
│   │   ├── conftest.py           # Shared test fixtures
│   │   └── test_api.py           # 17 integration tests
│   ├── alembic.ini                # Alembic configuration
│   ├── alembic/
│   │   └── versions/              # DB schema migrations
│   ├── requirements.txt          # Pinned production dependencies
│   ├── requirements-dev.txt      # Test dependencies
│   ├── pytest.ini                # pytest configuration
│   └── run_bot.py                # Standalone bot runner
├── frontend/
│   ├── index.html                # SPA entry point
│   ├── app.js                    # Client-side routing & API calls
│   └── style.css                 # Matrix-themed dark UI
├── monitoring/
│   ├── prometheus/
│   │   └── prometheus.yml        # Scrape configuration
│   └── grafana/
│       ├── dashboards/
│       │   └── pastebin-overview.json
│       └── provisioning/
│           ├── dashboards/
│           └── datasources/
├── k8s/                          # Kubernetes manifests
├── nginx/
│   ├── Dockerfile
│   └── nginx.conf                # Reverse proxy config
├── docker-compose.yml            # Local orchestration
├── Dockerfile                    # Backend image (python:3.12-slim)
└── .github/workflows/ci.yml      # CI/CD pipeline
```

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | FastAPI + SQLAlchemy (async) + Pydantic v2 |
| Database | PostgreSQL 16 (Alpine) |
| Cache | Redis 7 (Alpine) |
| Frontend | Vanilla JS SPA, highlight.js |
| Bot | python-telegram-bot with SOCKS5 proxy |
| Monitoring | Prometheus + Grafana |
| Proxy | Nginx reverse proxy |
| Deployment | Docker Compose / Kubernetes |
| CI/CD | GitHub Actions |
| Tests | pytest + pytest-asyncio + httpx |

## License

MIT
