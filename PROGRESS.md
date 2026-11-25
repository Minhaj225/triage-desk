# Progress

Updated: 2026-11-25

## Done

- **Phase 0 — Scaffold & tooling**
  - Repo layout (backend/frontend/docs), `.gitignore`, `.editorconfig`, MIT licence,
    README, `PROGRESS.md`, ADR-style `docs/DECISIONS.md`.
  - `backend/pyproject.toml` with runtime/dev dependencies, ruff, mypy and pytest
    configuration.
  - Compose services `db` (pgvector/pgvector:pg16) and `redis` (redis:7-alpine)
    with healthchecks and named volumes.
  - FastAPI app factory, `/healthz`, typed settings, structlog JSON logging,
    request-id middleware, uniform error envelope, CORS allow-list.
  - Makefile targets from Part 3.1 (later-phase targets fail with a clear message).
  - `.env.example`, pre-commit (ruff, ruff-format, hygiene, mypy).
  - Vite + React 18 + TypeScript + Tailwind + Vitest scaffold with placeholder routes.
  - GitHub Actions: backend lint/type/tests/migration and frontend lint/type/build.
- **Phase 1 — Data layer & auth**
  - SQLAlchemy 2.0 models for `users`, `api_keys`, `tickets`, `ticket_events`,
    `failed_jobs`; Alembic initial migration with pgvector extension and HNSW index.
  - Session dependency and pytest fixtures against real Postgres with per-test
    transaction rollback.
  - Argon2 password hashing, JWT issue/verify, `POST /auth/login`, `GET /auth/me`,
    role dependency.
  - API key service and admin endpoints (show-once key, prefix-only listing,
    revocation); admin user management endpoints.
  - `scripts/create_admin.py`.
  - Tests: password hashing, JWT expiry, login success/failure, inactive user,
    RBAC matrix, API key lifecycle, users CRUD, DB constraints and pgvector.

## Verification (2026-11-25)

- `make up`: `db` and `redis` reached healthy (Compose run through rootless
  Podman's Docker-compatible API because this machine has no Docker daemon).
- `make check`: ruff, ruff-format, mypy, 73 pytest tests at 97.64% coverage,
  frontend ESLint, `tsc --noEmit` and Vite production build.
- Alembic: `upgrade head` on an empty database, `downgrade base` (tables and
  `vector` extension removed), `upgrade head` again; `make migrate` also checked
  against the host-reachable database.
- `scripts/create_admin.py`: create succeeds, a duplicate without `--update`
  exits 1, and `--update` resets the password while preserving the display name
  when `--name` is omitted.
- Live HTTP smoke test: `/healthz` 200; anonymous admin endpoint 401; login
  returns a JWT; `/auth/me`; API-key create (full key shown once), list by
  prefix, revoke; wrong password returns the 401 error envelope.
- Commits: Phase 0 `71e46ed`, Phase 1 `630dc38`.

## In progress

- Nothing.

## Next

- **Phase 2 — Ingestion & queue skeleton**: `POST /tickets` with transactional
  intake and idempotency, API-key auth dependency, Redis rate limiter, signed
  webhook, Celery app + `process_ticket` stub + sweeper, api/worker/beat Compose
  services, ingestion tests.

## Known issues / notes

- Docker is not available in the agent's environment (no daemon, no sudo), so
  Compose was exercised through rootless Podman's Docker-compatible API. The
  repository files target Docker normally; no project-specific workaround was added.
- CI has not run on GitHub yet (repository has no remote configured); the workflow
  was validated locally with the same commands it runs.
- `make seed`, `make train`, `make eval`, `make loadtest`, `make chaos`,
  `make dev-worker` intentionally exit non-zero until their phase is implemented
  (Phase 2/3/5/7). They are listed as required Makefile targets by the plan.
- The build environment had Python 3.14 as `python3`; a Python 3.12 venv is used
  explicitly (`PYTHON ?= python3.12`).
- Frontend Vitest is installed but there are no tests yet; `npm test` uses
  `--passWithNoTests` until Phase 6.
