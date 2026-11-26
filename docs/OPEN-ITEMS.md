# Open items

<!-- A checklist, not prose. Cheapest first. Each item: what it means, then the file/command.
     `S` < 15 min · `M` half a day · `L` more. Rules (not work) go at the bottom, never as a row. -->

Started here: read `AGENTS.md`, then `HANDOFF.md`, then this file. Last verified 2026-11-27.

## 1) Cheap — `S`

- [ ] **Publish a Redis for tests.** `docker compose up -d redis` does not publish `6379`, so
      `pytest` on a fresh clone fails with "Connection refused" until someone runs a throwaway
      container. Add a `redis-test` service with `ports: ["127.0.0.1:6379:6379"]` (profile `test`)
      or switch the suite to `fakeredis`. `S` `docker-compose.yml`, `backend/tests/conftest.py`
- [ ] **`GRAFANA_ADMIN_PASSWORD` is invisible.** `docker-compose.yml` reads it from the shell and
      falls back to `admin`; `backend/.env.example` never mentions it, so the fallback is what
      everyone gets. Add it to the example with a "compose reads this from the shell, not from
      backend/.env" note. `S` `backend/.env.example`
- [ ] **Screenshots.** `docs/images/` holds only `.gitkeep`; the README has no picture of the app.
      Take `home-desktop.webp` (1280) and `home-mobile.webp` (390) from the running stack and link
      them in both READMEs. `S` `docs/images/`
- [ ] **Pin `requirements-dev.txt`.** `pytest`, `pytest-asyncio` and `httpx` are unpinned, so CI and
      a laptop can resolve different majors; pytest 9 already warns about `CallSpec2`. `S`
      `backend/requirements-dev.txt`

## 2) Medium — `M`

- [ ] **Tests need a live Redis.** Even with a published port, the suite assumes a real server and
      flushes db 15. `fakeredis` (or a session-scoped container fixture) would make `pytest` work on
      a clone with nothing installed. `M` `backend/tests/conftest.py`
- [ ] **Run the k8s path once.** `k8s/` is documented but nothing in CI touches it; `deploy.sh` may
      already be stale. Bring up `kind`, apply the manifests, fix or delete what fails, and record
      the result in `README.md` and `HANDOFF.md`. `M` `k8s/`
- [ ] **Backup and restore, written down.** The only state is the `postgres_data` volume. Document
      `docker exec pastebin-postgres pg_dump -U pastebin pastebin > dump.sql` and the restore, and
      test it once on a scratch database. `M` `docs/ARCHITECTURE.md`, `README.md`

## 3) Large — `L`

- [ ] **Ownership instead of per-paste tokens.** Tokens are lost if the browser tab is closed and
      pastes have no owner, so nothing can list "my pastes" or revoke a leak. Accounts (or signed
      cookies) would replace `delete_token` and the admin key. `L` `backend/app/models/`
- [ ] **Retention for `never` pastes.** The cleanup loop only deletes rows with `expires_at`; a
      `never` paste lives forever. A storage cap or a max age for anonymous pastes needs a product
      decision first. `L`

## Parked on purpose

- Nothing is parked. The list above is ordered by cost, not by who wants it.

## Environment traps

- `PYTHONPATH` pointing at another venv's site-packages → `pydantic_core` import errors that look
  like a broken install → run tests with `env -u PYTHONPATH ./venv/bin/python -m pytest`.
- A venv created before a commit that added a dependency → `ImportError: cannot import name …` →
  `pip install -r requirements-dev.txt` inside that venv again.
- Port 80 taken by anything else → `docker compose up` fails on nginx with "address already in use" →
  stop the other listener or change the published port.
- `localhost` resolving to `::1` on some hosts → published-port timeouts → use `127.0.0.1` everywhere.
