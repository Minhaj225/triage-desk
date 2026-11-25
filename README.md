# TriageDesk

Support tickets arrive through an API or signed webhook, are queued, and a worker
pool categorises them, sets an explainable priority, detects semantic duplicates,
assigns the least-loaded qualified agent and starts an SLA clock. Agents work the
queue from a React dashboard.

**Status:** under construction. Phase 0 (scaffold and tooling) and Phase 1 (data
layer and auth) are complete; the ticket pipeline arrives in later phases. Progress
and known issues live in [PROGRESS.md](PROGRESS.md); design decisions are recorded
in [docs/DECISIONS.md](docs/DECISIONS.md).

## Stack

FastAPI · SQLAlchemy 2.0 · PostgreSQL 16 + pgvector · Celery + Redis · scikit-learn
on fastembed embeddings · React 18 + TypeScript + Vite + Tailwind · Docker Compose ·
GitHub Actions.

## Quickstart (current phase)

Prerequisites: Docker Engine with Compose v2, Python 3.12, Node 20+.

```bash
cp .env.example .env        # then replace JWT_SECRET and WEBHOOK_SECRET
make install                # Python venv, backend + frontend dependencies, git hooks
make up                     # Postgres (pgvector) and Redis
make migrate                # schema
make check                  # lint, typecheck, tests, frontend build
```

Create the first administrator:

```bash
cd backend
.venv/bin/python scripts/create_admin.py --email admin@example.com --password 'change-me-please'
```

Run the API and dashboard:

```bash
make dev-api     # http://localhost:8000/docs
make dev-web     # http://localhost:5173
```

`make migrate`, `make dev-api` and other host-side targets connect to Postgres on
`localhost:5432`. Compose services use the Docker-internal `db`/`redis` hosts
instead (see `.env.example`).

## Current API

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` | — | Liveness |
| POST | `/api/v1/auth/login` | — | Email + password → JWT |
| GET | `/api/v1/auth/me` | JWT | Current user |
| GET/POST | `/api/v1/api-keys` | admin JWT | List (prefix only) / create (key shown once) |
| DELETE | `/api/v1/api-keys/{id}` | admin JWT | Revoke a key |
| GET/POST | `/api/v1/users` | admin JWT | List / create users |
| PATCH | `/api/v1/users/{id}` | admin JWT | Update role, skills, active flag, password |

Errors use a single envelope: `{"error": {"code", "message", "details"}}`.

## Layout

```
backend/    FastAPI app, models, services, workers, Alembic, ML, scripts, tests
frontend/   Vite + React + TypeScript + Tailwind
docs/       decisions, architecture (later), evaluation (later)
```

## Licence

MIT — see [LICENSE](LICENSE).
