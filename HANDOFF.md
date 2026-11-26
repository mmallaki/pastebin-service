# Handoff

**State (2026-11-27):** `v1.0.0` at `d66a896` + the documentation commit. The compose stack was
started on this host for verification and stopped again afterwards; the volumes
(`pastebin_postgres_data`, empty of pastes) persist. Open work lives in `docs/OPEN-ITEMS.md`.

## Last change — docs: the bilingual standard

- Added `README.fa.md`, `AGENTS.md`, `HANDOFF.md`, filled `docs/{OPEN-ITEMS,DECISIONS,ARCHITECTURE}.md`
  and added `.github/workflows/docs.yml` (runs `check-docs.py` from `project-standards` on every push).
- `README.md` rewritten from the 459-line feature list into the standard shape, correcting two claims:
  the test count (17 → 23) and "all responses" carry rate-limit headers (verified on a 201).
- Verified on the running stack: `/health` 200, `/health/ready` `{database:true, redis:true}`,
  create 201 with `delete_token`, delete without / with wrong token 403, with token 204 then 404,
  22 languages, `/metrics` populated, 2 Prometheus targets `up`, Grafana `/api/health` `ok`,
  `pytest` 23 passed.

## Live decisions

- **Bridge network; nginx is the only public listener.** Backend on `127.0.0.1:8000` and Prometheus on
  `127.0.0.1:9090` are loopback on purpose (bot, dashboards). Do not widen them.
- **Deletion needs `X-Delete-Token` or `X-Admin-Key`.** The admin key is empty by default, so the bot's
  `/delete` only works after `ADMIN_API_KEY` is set.
- **Schema is Alembic; startup runs `upgrade head` under advisory lock 727411.** Never edit `0001`.
- **The bot runs standalone** (`backend/run_bot.py`); compose leaves the in-app token empty.
- **The stack is normally down on this host.** Grafana still falls back to `admin/admin` because
  `GRAFANA_ADMIN_PASSWORD` is not in `.env.example` (open item).

## Do not touch

- `Paste.to_dict()` keys and `delete_token` exposure rules — the frontend and the bot read them by name.
- Metric names in `middleware/metrics.py` and `bot/monitoring.py` — `monitoring/grafana/` refers to
  them by string.
- The old `pastebin-service_postgres_data` volume (pre-rename) — it holds pastes from an earlier
  stack and is not used by the current compose project.

## Where the work stopped

Next concrete step: make `pytest` work on a fresh clone without a hand-started Redis — either add a
`redis-test` service publishing `127.0.0.1:6379` (profile `test`) or move the fixtures to `fakeredis`.
Start with `cd backend && env -u PYTHONPATH ./venv/bin/python -m pytest tests/ -q` (23 passed today
with the old `pastebin-service-redis-1` container serving `:6379`).
