# pastebin-service — entry point

A self-hosted pastebin: FastAPI + PostgreSQL + Redis, nginx in front, Prometheus/Grafana beside it,
and a Telegram bot that is a client of the same API. Six compose services on one host.

- Local: `docker compose up -d` at the repo root — `http://127.0.0.1/` (see `README.md`)
- Source of truth: **this repo**; `k8s/` is documented but not exercised by CI. Open only the file
  the task names.

## File map

| path | role |
|---|---|
| `backend/app/main.py` | wiring: middleware, routers, `/health` + `/health/ready`, `/view/{key}`, migrations at startup, cleanup loop, bot |
| `backend/app/api/v1/routes.py` | the 7 REST routes; delete auth headers live here |
| `backend/app/services/` | `PasteService` (CRUD, stats, token) + expired-paste cleanup |
| `backend/app/middleware/`, `bot/` | rate limit (Redis) + request metrics; Telegram handlers and Prometheus queries |
| `backend/app/models/`, `schemas/`, `constants.py` | `Paste`, wire shapes, language list, size cap |
| `backend/alembic/`, `backend/tests/` | migrations (`0001` is the idempotent baseline); 23 pytest tests (ASGI + SQLite + Redis db 15) |
| `frontend/`, `backend/templates/` | SPA and the `/view/<key>` page |
| `monitoring/`, `k8s/`, `nginx/` | scrape config + dashboards, cluster manifests, proxy image |
| `.github/workflows/` | `ci.yml` (pytest, image push), `docs.yml` (documentation gate) |

## Hard rules

1. A route never runs SQL — it calls `PasteService`. Query logic in `routes.py` is how expiry and
   pagination drifted before.
2. Compose uses **service DNS names** (`postgres`, `redis`); `.env` defaults are `127.0.0.1` for host
   runs. Do not unify them — each is correct in its own mode.
3. A schema change is an Alembic revision. Never edit `alembic/versions/0001_*`, never add
   `create_all` back.
4. Deletion is authorized: `X-Delete-Token` for one paste, `X-Admin-Key` for any, compared with
   `secrets.compare_digest`; never log either value.
5. `.env` never enters the repo; only `backend/.env.example` is tracked.
6. Metric names (`pastebin_total_pastes`, `http_requests_total`, `http_request_duration_seconds`)
   are a contract with `monitoring/grafana/` — renaming one kills a panel silently.
7. Every doc change touches `README.md` and `README.fa.md` in the same commit.

## Add a feature

Shape in `schemas/`, model + migration in `alembic/versions/`, logic in `services/__init__.py`, route
in `api/v1/routes.py`; a new language goes in `app/constants.py` (one list, three consumers).

## Verify (never eyeball a refactor)

```bash
docker compose up -d && curl -s 127.0.0.1/health/ready   # stack + DB + Redis
cd backend && python -m pytest tests/ -q                 # 23 tests, needs Redis on :6379 (db 15)
python3 <standards>/scripts/check-docs.py .              # both READMEs, switch links, no secrets
```

## Traps

- `backend/venv/` holds ~1300 files of third-party code — exclude it from every search and `find`.
- `docker compose up` fails at `env_file` without `backend/.env`; the error names `.env`, the cause is
  the `cp` step in `README.md`.
- Published ports: nginx `:80`, Grafana `:3000`, loopback `:8000` / `:9090`. A local Postgres or a
  second stack fails with "address already in use".
- A venv older than a requirements change imports nothing new (`alembic` → "cannot import name …
  (unknown location)"); re-run `pip install -r requirements-dev.txt` inside it, with `env -u PYTHONPATH`.
