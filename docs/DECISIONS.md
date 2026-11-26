# Decisions

<!-- One entry per decision, newest first. Never rewrite an old entry: if a decision changes,
     add a new dated entry that says which one it replaces. The rejected options are the point —
     they are what stops the same argument from happening again. -->

## `2026-11-27` — Documentation follows the project-standards skeleton

- **Decision:** `README.md` (English) + `README.fa.md` (Persian twin), `AGENTS.md`, `HANDOFF.md`,
  `docs/{OPEN-ITEMS,DECISIONS,ARCHITECTURE}.md`, checked by `check-docs.py` in CI.
- **Why:** the page had grown to 459 lines of features and no "how do I know it still works"; a
  stranger (or an agent) could not tell which claims were verified.
- **Rejected:** one bilingual README — it doubles the length and the two halves drift; a wiki —
  it lives outside the history that the code changes in.
- **Revisit if:** the gate starts failing on things a reviewer would accept, which means the gate
  is measuring shape that no longer matters.

## `2026-08-29` — Deletion is authorized per paste, or by an admin key

- **Decision:** `DELETE /api/v1/pastes/{id}` needs `X-Delete-Token` (returned once at creation) or
  `X-Admin-Key` (`ADMIN_API_KEY`, used by the bot); otherwise 403.
- **Why:** the UUID is guessable-ish and the share key is handed out; without a token anyone who
  saw the link could delete the paste.
- **Rejected:** no auth (the previous behaviour) — one leaked id destroys data; chat-id-only check
  in the bot — the API stays open to anyone else.
- **Revisit if:** pastes get real owners (accounts), in which case the owner id replaces the token.

## `2026-08-29` — Schema by Alembic, migrations at startup

- **Decision:** `alembic upgrade head` runs in `lifespan`, serialized with Postgres advisory lock
  `727411`; `0001` is idempotent and upgrades `create_all`-era tables in place.
- **Why:** `create_all` cannot add a column to an existing table, and k8s runs two replicas that
  would race on a migration.
- **Rejected:** manual `psql` steps — not reproducible and not in git; one replica doing migrations
  (a separate job) — more moving parts than an advisory lock for two replicas.
- **Revisit if:** migrations get long enough to delay startup, then they move to a Job/initContainer.

## `2026-08-29` — Bridge network; nginx is the only public listener

- **Decision:** compose runs on a bridge network with service DNS names (`postgres`, `redis`,
  `backend`); nginx publishes `:80`; the backend publishes `127.0.0.1:8000` for the bot and
  Prometheus `127.0.0.1:9090`; Grafana `:3000`.
- **Why:** `network_mode: host` made every port a host port, so two stacks could not coexist and
  the API was reachable directly, bypassing the proxy.
- **Rejected:** host networking (the previous setup) — port collisions, no isolation; publishing the
  backend on `0.0.0.0` — it would be public without the proxy in front.
- **Revisit if:** the stack moves under an external load balancer that terminates TLS itself.

## `2026-08-29` — Image tags: `sha-<short>`, `latest`, `v<version>`

- **Decision:** CI pushes `sha-<short>` on every `master` push, `latest` on `master`, and `<version>`
  on a `v*` tag; `k8s/deploy.sh` consumes `latest`, rollbacks pin a sha.
- **Why:** `latest` alone makes a rollback a guess; the sha tag is an exact commit.
- **Rejected:** only `latest` — no way to say "the image from yesterday"; only sha — manifests and
  people read versions, not hashes.
- **Revisit if:** a registry with immutable tags and digests becomes the deployment source.

## `2026-08-29` — Liveness and readiness are separate endpoints

- **Decision:** `/health` returns process state only; `/health/ready` checks PostgreSQL and Redis
  and returns 503 when either fails.
- **Why:** a liveness probe that pings the database restarts a healthy app every time the database
  blips; a readiness probe that only checks the process routes traffic into a broken app.
- **Rejected:** one `/health` doing both — it forces one of the two wrong behaviours.
- **Revisit if:** the platform grows a real dependency-aware probe (then this is just a convention).

## `2026-07-03` — The Telegram bot is a standalone client

- **Decision:** `backend/run_bot.py` runs on the host, talks HTTP to the API, and `compose` keeps
  the in-container bot off by leaving `TELEGRAM_BOT_TOKEN` empty for the backend.
- **Why:** Telegram is blocked on the host network unless a local SOCKS5 proxy is used, and a bot
  crash inside the app container used to take requests down with it.
- **Rejected:** bot as a compose service — proxy resolution inside the container (`host.docker.internal`)
  and restarts coupled to the API; bot importing the services layer — two code paths for one query.
- **Revisit if:** the bot moves to a host where Telegram is reachable directly.

## `2026-07-03` — PostgreSQL only

- **Decision:** remove the SQLite fallback; every environment runs PostgreSQL (`aiosqlite` stays as a
  test-only dependency).
- **Why:** the fallback produced two dialects, two sets of behaviours, and a "works on my laptop"
  bug that never reproduced in compose.
- **Rejected:** keep SQLite for local dev — the divergence cost more than the setup it saved.
- **Revisit if:** a single-binary distribution is wanted, which would need its own storage layer.

## `2026-06-16` — Default expiration is one day

- **Decision:** `PasteCreate.expiration` defaults to `1day` (values: `10min`, `1hr`, `1day`,
  `1week`, `never`).
- **Why:** an unauthenticated paste store that defaults to `never` grows forever; the cleanup loop
  only deletes what has `expires_at`.
- **Rejected:** `never` — unbounded growth; an hour — too short for the share-a-snippet use case.
- **Revisit if:** pastes get owners with quotas, where `never` becomes a paid/default choice.
