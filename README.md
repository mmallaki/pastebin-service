# Pastebin Service

A full-featured Pastebin service with Telegram bot integration, Prometheus monitoring, and Grafana dashboards. Built with FastAPI, PostgreSQL, Redis, and deployed via Docker Compose or Kubernetes.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Host / Cluster                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐     │
│  │  Nginx   │──│  FastAPI │  │Prometheus│  │ Grafana  │     │
│  │ (proxy)  │  │  Backend │  │ (scrape) │  │(dashboard│     │
│  └──────────┘  └────┬─────┘  └──────────┘  └──────────┘     │
│                     │                                       │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                    Data Layer                        │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌───────────┐   │   │
│  │  │ PostgreSQL   │  │    Redis     │  │ Telegram  │   │   │
│  │  │  (Primary)   │  │   (Cache)    │  │   Bot     │   │   │
│  │  └──────────────┘  └──────────────┘  └───────────┘   │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## Features

- **Paste Management**: Create, read, delete pastes with share keys
- **Syntax Highlighting**: 22+ languages via highlight.js
- **Expiration**: 10min, 1hr, 1day, 1week, never
- **View Counts**: Tracked per share key access
- **Rate Limiting**: Redis-based per-IP rate limiting
- **Telegram Bot**: Create, view, delete pastes + monitoring via Telegram
- **Prometheus Metrics**: Request rate, latency, error rate, paste counts
- **Grafana Dashboard**: Pre-built dashboard with all metrics
- **Kubernetes Ready**: Full K8s manifests included

## Quick Start

```bash
# Start all services
docker compose up -d

# Access
# Frontend: http://localhost:8000/static/index.html
# API Docs: http://localhost:8000/docs
# Grafana:  http://localhost:3000 (admin/admin)
# Prometheus: http://localhost:9090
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
```
TELEGRAM_BOT_TOKEN=your_token_here
TELEGRAM_CHAT_ID=your_chat_id_here
# If Telegram is blocked in your country:
HTTPS_PROXY=socks5://127.0.0.1:2080
```

### 4. Run the Bot
```bash
cd pastebin-service
python3 -m venv backend/venv
source backend/venv/bin/activate
pip install "python-telegram-bot[socks]" httpx
python3 backend/run_bot.py
```

### Bot Commands
| Command | Description |
|---------|-------------|
| `/start` | Welcome message |
| `/status` | Service health |
| `/stats` | Paste statistics |
| `/requests` | Live metrics from Prometheus |
| `/create <text>` | Create a paste |
| `/view <key>` | View a paste |
| `/list` | List recent pastes |
| `/delete <key>` | Delete a paste |
| `/languages` | Supported languages |

## Monitoring

### Prometheus
- URL: `http://localhost:9090`
- Scrapes backend every 15s
- Metrics: request rate, latency histograms, paste count gauges

### Grafana
- URL: `http://localhost:3000` (admin/admin)
- Pre-provisioned dashboard: "Pastebin Overview"
- Panels: QPS, error rate, p50/p95/p99 latency, paste counts, top endpoints

### Custom Metrics
| Metric | Type | Description |
|--------|------|-------------|
| `pastebin_total_pastes` | gauge | Total pastes in database |
| `pastebin_active_pastes` | gauge | Non-expired pastes |
| `pastebin_pastes_today` | gauge | Pastes created today |
| `http_requests_total` | counter | Requests by method/endpoint/status |
| `http_request_duration_seconds` | histogram | Response latency |

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/pastes` | Create a paste |
| GET | `/api/v1/pastes/{id}` | Get a paste by ID |
| GET | `/api/v1/pastes` | List pastes (search, language filter, pagination) |
| GET | `/api/v1/view/{share_key}` | Get paste by share key |
| DELETE | `/api/v1/pastes/{id}` | Delete a paste |
| GET | `/api/v1/stats` | Paste statistics |
| GET | `/api/v1/languages` | Supported languages |
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/view/{share_key}` | Shareable landing page |

## Configuration

All configuration via environment variables or `backend/.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `POSTGRES_SERVER` | localhost | PostgreSQL host |
| `POSTGRES_USER` | pastebin | PostgreSQL user |
| `POSTGRES_PASSWORD` | (empty) | PostgreSQL password |
| `POSTGRES_DB` | pastebin | PostgreSQL database |
| `REDIS_HOST` | localhost | Redis host |
| `CORS_ORIGINS` | [] (empty) | Allowed CORS origins |
| `RATE_LIMIT_PER_MINUTE` | 60 | Per-IP minute limit |
| `RATE_LIMIT_PER_HOUR` | 1000 | Per-IP hour limit |
| `TELEGRAM_BOT_TOKEN` | (empty) | Telegram bot token |
| `TELEGRAM_CHAT_ID` | (empty) | Telegram chat ID |
| `HTTPS_PROXY` | (empty) | SOCKS5 proxy for Telegram |

## Kubernetes Deployment

```bash
./k8s/deploy.sh
```

Requires:
- `kubectl` configured
- Docker Hub credentials in `~/.docker/config.json`
- `.env` file with secrets

## Project Structure

```
pastebin-service/
├── backend/
│   ├── app/
│   │   ├── api/v1/routes.py    # API endpoints
│   │   ├── bot/                # Telegram bot
│   │   │   ├── handlers.py     # Command handlers
│   │   │   ├── monitoring.py   # Prometheus queries
│   │   │   └── templates.py    # Message formatting
│   │   ├── core/               # Settings, database
│   │   ├── middleware/          # Rate limit, metrics
│   │   ├── models/             # SQLAlchemy models
│   │   ├── schemas/            # Pydantic schemas
│   │   ├── services/           # Business logic
│   │   └── main.py             # FastAPI app
│   ├── tests/                  # pytest tests
│   ├── requirements.txt        # Pinned dependencies
│   ├── requirements-dev.txt    # Test dependencies
│   └── run_bot.py              # Standalone bot runner
├── frontend/                   # Vanilla JS SPA
├── monitoring/
│   ├── prometheus/             # Prometheus config
│   └── grafana/                # Grafana provisioning + dashboard
├── k8s/                        # Kubernetes manifests
├── docker-compose.yml          # Docker Compose setup
├── Dockerfile                  # Backend image
└── .github/workflows/ci.yml    # CI/CD pipeline
```

## License

MIT
