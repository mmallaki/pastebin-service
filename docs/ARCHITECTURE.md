# Architecture

<!-- Read only when the question is "why is it built this way". The README answers "what is it";
     HANDOFF answers "where are we". This file answers "why these pieces and not others". -->

## The problem this shape solves

One paste store on one host, used from a browser and from Telegram, in a country where the Telegram
API is blocked. The first version put every port on the host (`network_mode: host`), created its
schema with `create_all` and let anyone delete a paste by id. Each of those broke once the store had
to survive a restart: port collisions with a second stack, a column that could not be added to an
existing table, and a deletion nobody could authorize.

## Layers

| layer | responsibility | what must never leak into it |
|---|---|---|
| nginx | public listener: static frontend, proxy for `/api`, `/view`, `/health`, `/docs`, `/metrics` | application logic, database access |
| FastAPI app (`app/main.py`) | wiring, middleware order, lifespan (migrations, cleanup loop, bot), share page | direct SQL — it calls services |
| routes (`api/v1/routes.py`) | HTTP shape, auth headers, status codes | queries, business rules |
| services (`services/__init__.py`) | paste CRUD, share key, expiry, stats, cleanup | HTTP concerns (headers, status codes) |
| models / schemas | the row and the wire format | policy (what may be expired, what may be deleted) |
| middleware | rate limit counters (Redis) and request metrics | knowledge of pastes |
| bot (`app/bot/`) | Telegram formatting, command dispatch, Prometheus queries | database access — it uses HTTP |

## Flow

```mermaid
sequenceDiagram
    participant B as browser / bot
    participant N as nginx
    participant A as FastAPI
    participant S as PasteService
    participant P as PostgreSQL
    participant R as Redis
    B->>N: POST /api/v1/pastes
    N->>A: proxy
    A->>R: rate-limit window (INCR + TTL)
    A->>S: create_paste(schema)
    S->>P: INSERT paste (share_key, delete_token, expires_at)
    S-->>A: Paste
    A-->>B: 201 + share_key + delete_token
```

Reads of `/view/<key>` go through the same path, increment `views` atomically, and are served by the
HTML page from `backend/templates/share_view.html` when the request asks for HTML.

## State: files versus runtime

| state | owner | where |
|---|---|---|
| pastes (row, share key, delete token) | PostgreSQL volume `postgres_data` | `docker volume inspect pastebin_postgres_data` |
| rate-limit windows | Redis `redis_data`; lost on flush by design | no backup needed |
| dashboards, datasource, scrape config | files in `monitoring/` — the source of truth | git |
| schema | `backend/alembic/versions/` | git; applied at startup |
| settings | `backend/.env` + `.env.example` | never in git |
| screenshots for docs | `docs/images/` | git |

The migration chain is the only path a change takes from code to database: edit the model, add a
revision, let `upgrade head` run at startup under the advisory lock.

## Gates

- `python -m pytest tests/ -q` — 23 tests over the ASGI app with SQLite and Redis db 15. Proves the
  routes, auth headers, expiry math and cleanup loop; cannot prove PostgreSQL-specific SQL.
- `curl 127.0.0.1/health/ready` — proves the process reached PostgreSQL and Redis.
- `python3 check-docs.py .` — proves both READMEs exist with the switch link and required sections,
  and that no credential-shaped string is in a tracked file. Cannot prove the docs are true.
- CI `build` job — proves the two images build; it does not start the stack.

## What was tried and dropped

- **`network_mode: host`** — dropped when a second stack and a local Postgres could not share ports;
  replaced by bridge + nginx, with loopback publishing for the bot's path.
- **`Base.metadata.create_all` at startup** — dropped because it cannot alter a table; legacy
  databases are now upgraded by the idempotent `0001` baseline.
- **Open deletion by id** — dropped after a paste could be deleted by anyone holding the link;
  replaced by per-paste tokens plus an admin key.
- **SQLite fallback for local runs** — dropped: two dialects meant "works locally, fails in compose".
- **Bot inside the backend container** — dropped: proxy resolution inside the container and coupled
  restarts; the bot is a standalone client now.
