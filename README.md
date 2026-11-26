# pastebin-service — self-hosted paste store with a Telegram bot and Grafana dashboards

[فارسی](README.fa.md) · **English**

A self-hosted pastebin: create a paste, get an 8-character share key, read it at `/view/<key>`,
delete it with the token you got at creation. FastAPI owns the data in PostgreSQL, Redis holds the
per-IP rate-limit windows, Prometheus scrapes the app and Grafana renders the bundled dashboard.
nginx serves the static frontend and proxies the API, and a Telegram bot does the same operations
from chat. One `docker compose up -d` brings up all six services on one host.

## At a glance

| | |
|---|---|
| What | paste CRUD + share pages, expiration, search, rate limiting, metrics, Telegram bot |
| Runs on | one host, compose bridge network: nginx `:80`, backend `127.0.0.1:8000`, Prometheus `127.0.0.1:9090`, Grafana `:3000` |
| Status | tag `v1.0.0` (`d66a896`); CI `success` on `master`; re-verified 2026-11-27 (23 tests, stack up) |
| Owner / visibility | mmallaki / public — `github.com/mmallaki/pastebin-service`, branch `master` |

## How it fits together

```mermaid
flowchart LR
    browser[browser] --> nginx[nginx :80 — static + proxy]
    nginx --> backend[FastAPI :8000]
    bot[Telegram bot — run_bot.py] --> backend
    backend --> pg[(PostgreSQL 16 — pastes)]
    backend --> redis[(Redis 7 — rate limits)]
    prom[Prometheus :9090] -->|scrape /metrics every 15s| backend
    graf[Grafana :3000] -->|query| prom
    bot -->|query| prom
```

The backend is the only writer to PostgreSQL. nginx is the only public surface: `/` serves
`frontend/`, `/api/`, `/view/`, `/health`, `/docs` and `/metrics` are proxied. Prometheus and the
backend's loopback port exist for the host — the bot and dashboards reach them through that, not
through nginx.

## Repository map

| path | role |
|---|---|
| `backend/app/main.py` | app wiring: middleware, routers, `/health` + `/health/ready`, `/view/{key}`, migrations at startup, 60 s cleanup loop |
| `backend/app/api/v1/routes.py` | the 7 REST routes; deletion requires `X-Delete-Token` or `X-Admin-Key` |
| `backend/app/services/` | `PasteService` (create/get/list/delete/stats), expired-paste cleanup |
| `backend/app/middleware/` | per-IP sliding-window rate limit (Redis) and request metrics |
| `backend/app/bot/` | Telegram handlers, Prometheus queries, message templates |
| `backend/app/models/`, `schemas/`, `constants.py` | `Paste` model, Pydantic shapes, `SUPPORTED_LANGUAGES`, `MAX_PASTE_SIZE` |
| `backend/alembic/` | schema migrations; `0001` is the idempotent baseline |
| `backend/tests/` | 23 pytest tests (httpx against the ASGI app, SQLite, Redis db 15) |
| `backend/templates/share_view.html` | the `/view/<key>` page |
| `frontend/` | vanilla-JS SPA served by nginx |
| `monitoring/` | Prometheus scrape config, Grafana provisioning + dashboard JSON |
| `k8s/`, `nginx/` | cluster manifests and the nginx image CI builds |
| `.github/workflows/ci.yml` | pytest on push/PR; image build+push on `master` and `v*` tags |

## Run it

```bash
git clone https://github.com/mmallaki/pastebin-service.git
cd pastebin-service
cp backend/.env.example backend/.env      # required: every service reads it via env_file
$EDITOR backend/.env                      # set POSTGRES_PASSWORD and ADMIN_API_KEY

docker compose up -d                      # nginx, backend, postgres, redis, prometheus, grafana
curl -s http://127.0.0.1/health           # {"status":"healthy","version":"1.0.0"}
curl -s http://127.0.0.1/health/ready     # {"status":"ready","database":true,"redis":true,...}
```

| Service | URL |
|---|---|
| Frontend | `http://127.0.0.1/` |
| API / Swagger / ReDoc | `http://127.0.0.1/api/v1/…`, `/docs`, `/redoc` |
| Health / readiness | `http://127.0.0.1/health`, `/health/ready` |
| Backend (loopback, for `run_bot.py`) | `http://127.0.0.1:8000` |
| Prometheus / Grafana | `http://127.0.0.1:9090`, `http://127.0.0.1:3000` (`admin` / `GRAFANA_ADMIN_PASSWORD`, default `admin`) |

Use `127.0.0.1`, not `localhost`: on some Windows/macOS setups `localhost` resolves to `::1` and the
Docker-published IPv4 ports time out. Containers get fixed names (`pastebin-backend`,
`pastebin-postgres`, …): `docker logs -f pastebin-backend`, `docker exec -it pastebin-postgres psql -U pastebin`.

Without Docker (the bot, or a debug loop):

```bash
cd backend && python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000     # needs PostgreSQL + Redis on 127.0.0.1
python3 run_bot.py                            # standalone bot, reads backend/.env
```

## Verify it

Every row below was run on 2026-11-27 against the compose stack on this host:

| check | expected | seen |
|---|---|---|
| `curl -s 127.0.0.1/health` | `{"status":"healthy","version":"1.0.0"}` | 200 |
| `curl -s 127.0.0.1/health/ready` | 200, `database` and `redis` true | `{"status":"ready","database":true,"redis":true}` |
| `POST /api/v1/pastes` | 201, 8-char `share_key`, `delete_token`, `expires_at` | 201, all present |
| `DELETE` without / with a wrong token | 403 | 403, 403 |
| `DELETE` with `X-Delete-Token` → read again | 204 → 404 | 204 → 404 |
| rate-limit headers on a response | `x-ratelimit-limit: 60`, `x-ratelimit-hourlimit: 1000` | present, `remaining` decreasing |
| `GET /api/v1/languages`, `/api/v1/stats` | 22 languages, 200 | 22, 200 |
| `GET :8000/metrics` | `pastebin_total_pastes`, `http_requests_total`, latency histogram | all present |
| `GET :9090/api/v1/targets` | both targets `up` | `pastebin-backend` up, `prometheus` up |
| `GET :3000/api/health` | 200, database `ok` | 200, `ok` |
| `cd backend && python -m pytest tests/ -q` | all pass | `23 passed` in 3.3 s |

The test suite needs a Redis on `127.0.0.1:6379` (it uses db 15 and flushes it) — CI supplies one as
a service; locally `docker compose up -d redis` does not publish the port, so either publish it or run
a throwaway `docker run -p 6379:6379 redis:7-alpine`. CI:
<https://github.com/mmallaki/pastebin-service/actions> — `CI/CD` on `master`, conclusion `success`,
run `33265275279` on `d66a896`.

## API

| method | path | what |
|---|---|---|
| POST | `/api/v1/pastes` | create — `title`, `content` (≤1 MiB), `language`, `expiration`; returns `delete_token` |
| GET | `/api/v1/pastes/{id}` | read by UUID |
| GET | `/api/v1/view/{share_key}` | read by share key, increments `views` |
| GET | `/api/v1/pastes?search=&language=&page=&per_page=` | list, paginated (default 20, max 100) |
| DELETE | `/api/v1/pastes/{id}` | 204 with `X-Delete-Token` (that paste) or `X-Admin-Key` (any); else 403 |
| GET | `/api/v1/stats` | totals, today, top languages |
| GET | `/api/v1/languages` | the 22 highlight.js ids |
| GET | `/health`, `/health/ready`, `/metrics`, `/view/{key}` | liveness, DB+Redis readiness, Prometheus text, share page |

Expiration: `10min`, `1hr`, `1day` (default), `1week`, `never`. Rate limit: 60/min and 1000/hour per
IP, counted in Redis, reported in `X-RateLimit-*` headers.

```bash
curl -X POST http://127.0.0.1/api/v1/pastes -H 'Content-Type: application/json' \
  -d '{"title":"Hello","content":"print(1)","language":"python","expiration":"1day"}'
```

## Telegram bot

Commands: `/start` `/help` `/status` `/stats` `/requests` `/create <text>` `/view <key>`
`/list` `/delete <key>` `/languages`. `/status` uses `/health/ready`; `/requests` reads Prometheus;
`/delete` uses `X-Admin-Key`, so `ADMIN_API_KEY` must be set for it to work. Set
`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `backend/.env`; on a blocked network the standalone
runner is the path (`HTTPS_PROXY=socks5://…`, and `run_bot.py` strips proxy variables from the
environment, so that variable affects the in-container bot only).

## Schema and releases

- Schema changes go through Alembic; the app runs `alembic upgrade head` at startup, serialized
  across replicas with a Postgres advisory lock (`727411`). Never edit an applied revision — add one.
  `cd backend && alembic revision --autogenerate -m "…"`, then `alembic upgrade head`.
- CI publishes `mmallaki13/pastebin-backend` and `…/pastebin-nginx` as `sha-<short>` on every
  `master` push, `latest` on `master`, and `<version>` on a `v*` tag. `v1.0.0` exists.
- `./k8s/deploy.sh` applies the cluster manifests; they are not exercised by CI, so treat them as
  untested until someone runs them against a cluster.

## Decisions that are easy to get wrong

- **Bridge network with service names, not `network_mode: host`.** `POSTGRES_SERVER=postgres` and
  `REDIS_HOST=redis` are set in compose; the `.env` defaults are `127.0.0.1` for host runs. Mixing
  the two gives a backend that starts and then cannot reach its database.
- **Deletion is authorized, never open.** A paste is deleted only with its own `delete_token` or the
  admin key; both are compared with `secrets.compare_digest`. The token is returned once, at creation.
- **The backend port is published to loopback on purpose** — `127.0.0.1:8000` exists for
  `run_bot.py`, metrics stay on `127.0.0.1:9090`, and nginx is the only public listener.
- **`/health` is liveness, `/health/ready` is the truth.** Only the second one touches PostgreSQL and
  Redis; using `/health` for a readiness probe hides a dead database.
- **Rate limiting is per-IP sliding window in Redis.** Restarting Redis resets every window; two
  backends share the counters only because they share Redis.

## Status and next

Current state: `HANDOFF.md`. Open work: `docs/OPEN-ITEMS.md` (cheapest first). Why it is built this
way: `docs/ARCHITECTURE.md`.

## Where to start reading

1. `AGENTS.md` — file map and hard rules
2. `HANDOFF.md` — where the work stopped
3. `docs/OPEN-ITEMS.md` — what is next
