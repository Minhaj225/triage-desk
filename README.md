# TriageDesk

Support tickets arrive through an API or signed webhook, are queued, and a worker
pool categorises them, sets an explainable priority, detects semantic duplicates,
assigns the least-loaded qualified agent and starts an SLA clock. Agents work the
queue from a React dashboard.

**Status:** Phases 0–7 are complete. The API, worker pipeline, agent dashboard,
admin screens, browser test, optional LLM summaries, and measured load/chaos
hardening all run through Docker Compose. Phase 8 (CI/CD, deploy, release docs) is
next. Progress and known issues live in [PROGRESS.md](PROGRESS.md); decisions are
recorded in [docs/DECISIONS.md](docs/DECISIONS.md).

![TriageDesk demo](docs/screenshots/demo.gif)

## Stack

FastAPI · SQLAlchemy 2.0 · PostgreSQL 16 + pgvector · Celery + Redis · scikit-learn
on fastembed embeddings · React 18 + TypeScript + Vite + Tailwind · TanStack Query ·
Recharts · nginx · Docker Compose · GitHub Actions.

## Quickstart

Prerequisites: Docker Engine with Compose v2, Python 3.12, Node 22.12+.

```bash
cp .env.example .env        # replace JWT_SECRET and WEBHOOK_SECRET
make install                # Python venv, backend + frontend dependencies, git hooks
make up                     # builds and starts db, redis, api, worker, beat, web
make migrate                # schema
```

Create an administrator, then open the dashboard:

```bash
cd backend
.venv/bin/python scripts/create_admin.py --email admin@example.com --password 'change-me-please'
```

Go to <http://localhost:8080>, sign in, and create an API key under **API keys**.
Load the demo batch through the real API:

```bash
TRIAGEDESK_API_KEY='td_live_…' make seed
# optional: wait for triage and print a status/category summary
TRIAGEDESK_API_KEY='td_live_…' \
TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='change-me-please' make seed
```

The web container proxies `/api` to the API service, so the browser talks to one
origin. API docs remain at <http://localhost:8000/docs>. Host-side targets
(`make migrate`, `make dev-api`, …) use `localhost:5432` and `localhost:6379`;
Compose services use the internal `db`/`redis` hosts.

## Screens

![Login](docs/screenshots/login.png)

![Queue](docs/screenshots/queue-light.png)

![Ticket detail](docs/screenshots/ticket-detail.png)

![Dashboard](docs/screenshots/dashboard-light.png)

![Charts](docs/screenshots/dashboard-charts.png)

Screenshots and the GIF are produced from the running app (`make screenshots`);
the mobile and dark-mode captures live in `docs/screenshots/`.

## Measured results

All values below are pasted from the scripts in this repo, not estimates. The
full machine specification, method, raw output and limitations are in
[docs/performance.md](docs/performance.md) and
[docs/reliability.md](docs/reliability.md).

| Check | Result |
| --- | --- |
| Ingest p95 at 30 concurrent (400 tickets) | 255 ms with 1 worker / 320 ms with 2 |
| Submit→triaged p95 (400 tickets) | 12.10 s with 1 worker / **4.43 s with 2** |
| Throughput | 1,537 tickets/min with 1 worker / **3,035 tickets/min with 2** |
| Chaos, two runs (200 tickets, SIGKILL worker mid-run) | **0 lost, 0 duplicate triage events**; recovery 144–170 s |

Reproduce the measurements (API keys are created and revoked by the harness):

```bash
# 1 worker (set WORKER_CONCURRENCY=2 and recreate worker for the 2-worker row)
TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='change-me-please' \
make loadtest LOADTEST_ARGS="--count 400 --concurrency 30"

TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='change-me-please' \
make chaos CHAOS_ARGS="--runs 2 --count 200"

make audit                       # pip-audit + npm audit (network required)
```

See [docs/security.md](docs/security.md) for the dependency audit results,
request-size limit, security headers, CORS checks and residual risks.

## Current API

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` · `/readyz` · `/metrics` | — | Liveness, dependency readiness, Prometheus exposition |
| POST | `/api/v1/auth/login` | — | Email + password → JWT |
| GET | `/api/v1/auth/me` | JWT | Current user |
| GET/POST | `/api/v1/api-keys` | admin JWT | List (prefix only) / create (key shown once) |
| DELETE | `/api/v1/api-keys/{id}` | admin JWT | Revoke a key |
| GET | `/api/v1/users/assignable` | JWT | Active people for filters and reassignment |
| GET/POST | `/api/v1/users` | admin JWT | List / create users |
| PATCH | `/api/v1/users/{id}` | admin JWT | Update role, skills, active flag, password |
| POST | `/api/v1/tickets` | API key | Ingest a ticket (202; idempotent repeats return 200) |
| POST | `/api/v1/webhooks/generic` | HMAC | Ingest from a signed webhook |
| GET | `/api/v1/tickets` | JWT | Filtered keyset-paginated queue |
| GET | `/api/v1/tickets/{id}` · `/events` · `/similar` | JWT | Detail, timeline, nearest tickets |
| PATCH | `/api/v1/tickets/{id}` | JWT | Status, assignee, category or priority update |
| POST | `/api/v1/tickets/{id}/retry` | admin JWT | Requeue a failed ticket |
| GET | `/api/v1/metrics/summary` | JWT | Counts, latency, duplicate rate, queue depth, SLA breaches |

Errors use a single envelope: `{"error": {"code", "message", "details"}}`. The
generated TypeScript client types are committed at
`frontend/src/api/schema.ts` and can be refreshed with `make openapi` followed by
`cd frontend && npm run generate:api`.

## Frontend checks

```bash
make web-test                    # Vitest + Testing Library
E2E_EMAIL=admin@example.com \
E2E_PASSWORD='change-me-please' make e2e
E2E_EMAIL=admin@example.com \
E2E_PASSWORD='change-me-please' make screenshots   # docs/screenshots/*
```

The browser flow logs in, finds a seeded ticket, overrides its category through
the confirmation modal and asserts the change appears on the timeline. Playwright
uses the locally installed Chrome channel, so no browser download is required.

## ML classifier (Phase 3)

The classifier maps a ticket to the eight categories in `backend/ml/taxonomy.py`
using `bge-small-en-v1.5` embeddings and logistic regression.

```bash
make train   # writes backend/ml/models/classifier-v1.joblib + metadata.json
make eval    # writes docs/eval.md and docs/confusion-matrix.png
```

**The training data is synthetic** (`backend/ml/prepare_data.py`, Option B in the
plan): the Bitext dataset does not cover outage, bug_report, feature_request or
how_to, so it was rejected. Metrics in [docs/eval.md](docs/eval.md) are therefore
not real-world accuracy. The artifact is committed so serving needs no training
step; the first embedder start downloads the model (~20 s with a cold cache).

## Optional LLM summaries (Phase 6b)

`LLM_PROVIDER=none` is the default and leaves the system unchanged. To use a local
Ollama instance on the host:

```bash
# .env
LLM_PROVIDER=ollama
OLLAMA_URL=http://host.docker.internal:11434
OLLAMA_MODEL=llama3.2
```

Recreate the worker (`docker compose up -d worker`). After triage, a separate
Celery task asks the provider for a two-sentence summary, stores it on the ticket
and adds a `summarized` event. Provider failures, timeouts and the per-process
circuit breaker never change the ticket’s triage status. Gemini is available with
`LLM_PROVIDER=gemini` and `GEMINI_API_KEY`; no provider is required for any other
feature.

## Design notes

The dashboard is a warm “signal room”: paper and ink in light mode, graphite in
dark mode, Outfit display type with Geist for UI text and Geist Mono for data.
Priority and status always carry a text label as well as colour. Motion is GSAP
with a `prefers-reduced-motion` escape hatch; the login photograph is a local asset
generated for the project, not a remote dependency.

## Layout

```
backend/    FastAPI app, models, services, workers, Alembic, ML, scripts, tests
frontend/   Vite + React + TypeScript + Tailwind, e2e, nginx image
docs/       decisions, evaluation, query plans, OpenAPI, screenshots
```

## Licence

MIT — see [LICENSE](LICENSE).
