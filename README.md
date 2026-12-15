# TriageDesk

## ▶ Watch it in 22 seconds

https://github.com/user-attachments/assets/ef85fbe0-3eec-41a3-b7d8-45577a852432

*TriageDesk turns a pile of unranked support tickets into a queue ordered by
what burns first: each ticket is classified, ranked with its reasons, deduped
and assigned before an agent opens it. Sound on.*

| Time | What you're seeing |
| --- | --- |
| 0:00 | 150 tickets arrive through the API, all unranked: which one is on fire? |
| 0:03 | TriageDesk: every ticket classified, ranked, deduped and assigned. |
| 0:06 | One ticket triaged live: category scores, P1 priority with its three reasons, a 91.3% duplicate match, an owner and an SLA clock. |
| 0:11 | The queue triages itself and reorders so P1s rise to the top. |
| 0:15 | Chaos test: a worker is SIGKILLed mid-run, and 0 tickets are lost. |
| 0:18 | Local-first, no external AI required: `make up && make demo`. |

An async support-ticket triage service: API and signed-webhook intake feed a
Celery pipeline that classifies, prioritises with reasons, finds semantic
duplicates, assigns the least-loaded qualified agent and starts an SLA clock.
Agents work the queue from a React dashboard.

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions%20workflow-2088FF)](.github/workflows/ci.yml)
![coverage](https://img.shields.io/badge/coverage-94.83%25-brightgreen)
![python](https://img.shields.io/badge/python-3.12-3776AB)
![node](https://img.shields.io/badge/node-22.12-339933)
![licence](https://img.shields.io/badge/licence-MIT-green)

![TriageDesk demo](docs/screenshots/demo.gif)

seed → dashboard → category
override → worker-kill recovery.

![Queue](docs/screenshots/queue-light.png)

![Ticket detail](docs/screenshots/ticket-detail.png)

![Dashboard](docs/screenshots/dashboard-light.png)

**v1.0.0** is a local, zero-cost release. The deployment choice is documented in
[docs/deploy.md](docs/deploy.md): no hosting, reproducible Compose, screenshots
and the demo video; release notes are in
[docs/release-notes.md](docs/release-notes.md). The architecture is in
[docs/architecture.md](docs/architecture.md), the API guide in
[docs/api.md](docs/api.md), and the decisions in
[docs/DECISIONS.md](docs/DECISIONS.md).

## Architecture

```mermaid
flowchart LR
    I[Integrator / webhook] --> API[FastAPI API]
    A[Agent dashboard] --> W[nginx web]
    W -->|/api proxy| API
    API -->|transaction + event| DB[(PostgreSQL + pgvector)]
    API -->|enqueue after commit| R[(Redis / Celery)]
    R --> WK[Celery workers]
    WK -->|embed, classify, dedupe, assign| DB
    B[Celery beat] -->|sweeper + SLA scan| R
    P[Prometheus] -.->|/metrics| API
```

Request lifecycle:

1. The API validates, rate-limits, enforces idempotency and commits the ticket
   plus its `created` event.
2. After the commit, it enqueues `process_ticket` and returns `202`; a broker
   failure still leaves a recoverable `pending` ticket.
3. A worker claims with `pending → processing` CAS, then embeds, classifies,
   deduplicates, assigns and finalises in one transaction.
4. Agents poll the queue, inspect the reasons/scores/timeline, and can override
   model decisions; every override is an event.
5. The sweeper resets abandoned claims, and the SLA scanner flags breaches.

## Quickstart — three commands

Requires Docker Engine with Compose v2. No host Python or Node install is needed
for the demo.

```bash
cp .env.example .env
make up
make demo
```

Open <http://localhost:8080> and sign in with the demo account:

```text
admin@example.com
triagedesk-demo-123456
```

`make demo` waits for the API, applies migrations inside the API container,
creates the admin and a fresh API key, then submits 150 tickets through the real
API. It is safe to rerun (new run-scoped external ids). The production-style
topology is separate:

```bash
make prod-up
make prod-migrate
```

For host development, use `make install`, `make migrate`, `make dev-api`,
`make dev-worker` and `make dev-web`. The Makefile targets document the rest.

## Results

Every number is copied from a script in this repository. Data-source caveats are
part of the result, not a footnote.

| Check | Result | Source |
| --- | --- | --- |
| Classifier macro-F1 | **0.9929** (280 synthetic test examples; not real-world accuracy) | [`docs/eval.md`](docs/eval.md) |
| Duplicate precision / recall | **0.968 / 0.500** at threshold 0.81 on 120 labelled pairs; precision-first | [`docs/eval.md`](docs/eval.md) |
| Ingest p95, 30 concurrent | 255 ms (1 worker) / 320 ms (2 workers) | [`docs/performance.md`](docs/performance.md) |
| Submit→triaged p95 | 12.10 s (1 worker) / **4.43 s** (2 workers) | [`docs/performance.md`](docs/performance.md) |
| Throughput | 1,537 (1 worker) / **3,035 tickets/min** (2 workers) | [`docs/performance.md`](docs/performance.md) |
| Chaos, two 200-ticket runs | **0 lost, 0 duplicate triage events**; recovery 144–170 s | [`docs/reliability.md`](docs/reliability.md) |
| Quality gate | **253 pytest**, **94.83%** coverage, 15 Vitest, Playwright | `make check`, `make e2e` |

The classifier and duplicate metrics are on the synthetic generator because the
Bitext labels do not map cleanly to this taxonomy. The load test ran on one
6-core/12-thread Ryzen host with the production rate limiter enabled; it is a
comparison on that machine, not a capacity guarantee. The ONNX thread limit and
baked embedding model are the changes that made two workers beat one.

Reproduce the measurements:

```bash
make loadtest LOADTEST_ARGS="--count 400 --concurrency 30"
make chaos CHAOS_ARGS="--runs 2 --count 200"
make audit                         # pip-audit + npm audit, network required
```

## Reliability by design

- Transactional intake means the ticket and `created` event exist before the
  broker is called; intake returns `202` even when enqueueing fails.
- Ack-late Celery tasks use compare-and-set status updates. A duplicate delivery
  cannot produce a second `triaged` event.
- The beat sweeper resets stale `processing` claims to `pending` before
  re-enqueueing them. This was a real bug found by the chaos test; the detailed
  timeline is in [`docs/reliability.md`](docs/reliability.md).
- Redis visibility timeout is 180 s and the processing staleness threshold is
  120 s, matching the task hard limit. Recovery is bounded at roughly 2–3
  minutes rather than the one-hour Celery default.
- Transient pipeline failures retry with exponential backoff and jitter, then
  terminal failures create a `failed_jobs` row and an admin-visible retry path.
- API keys are SHA-256 hashed; passwords use argon2; request bodies are capped at
  1 MiB; CORS is an allow-list; nginx and the API add security headers.

## API overview

Base path `/api/v1`; interactive OpenAPI at <http://localhost:8000/docs>. The
generated JSON is committed at [`docs/openapi.json`](docs/openapi.json), and the
full auth/error/curl guide is [`docs/api.md`](docs/api.md).

| Auth | Endpoints |
| --- | --- |
| Public | `POST /auth/login`, `GET /healthz`, `GET /readyz`, `GET /metrics` |
| API key | `POST /tickets` (idempotent repeat returns `200`) |
| HMAC | `POST /webhooks/generic` |
| JWT | ticket queue/detail/events/similar, `PATCH /tickets/{id}`, `GET /metrics/summary`, `GET /users/assignable` |
| Admin JWT | users, API keys, `POST /tickets/{id}/retry` |

Errors use one envelope: `{"error": {"code", "message", "details"}}` with a
request id in `X-Request-ID`. Ingestion supports `(source, external_id)` and an
`Idempotency-Key` header. Queue pagination is cursor-based (default 25, maximum
100).

## Testing and CI

```bash
make check                  # lint, types, pytest, Vitest, production build
E2E_EMAIL=admin@example.com \
E2E_PASSWORD=triagedesk-demo-123456 make e2e
```

The GitHub Actions workflow has four jobs:

- `backend`: Python 3.12, service Postgres/Redis, ruff, format, mypy, pytest with
  the 80% gate, `pip-audit`, and Alembic upgrade/downgrade/upgrade.
- `frontend`: Node 22.12, `npm ci`, ESLint, `tsc`, Vitest, build and
  `npm audit --audit-level=high`.
- `e2e`: builds the real Compose stack, runs `make demo`, installs Chromium and
  runs Playwright.
- `docker`: builds both images for every PR; on a `v*` tag it pushes
  `ghcr.io/<owner>/triagedesk-api` and `.../web` with the tag and `latest`.

**Branch protection (after adding the GitHub remote):** require a pull request
and the `backend`, `frontend`, `e2e` and `docker` checks on `main`; disallow force
pushes and direct pushes. The workflow is in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml). This checkout has no
remote configured, so CI has been validated locally with the same commands, not
on GitHub.

## Deployment — Part 10.3 option 2

No free hosting is used. The supported deployment is the local Compose stack plus
the production topology, screenshots and the demo video:

```bash
cp .env.example .env
# set JWT_SECRET, WEBHOOK_SECRET and POSTGRES_PASSWORD first
make prod-up
make prod-migrate
```

`docker-compose.prod.yml` publishes only the web port; Postgres, Redis, the API,
worker and beat stay on the Compose network. Change the demo secrets before
using it outside localhost. [docs/deploy.md](docs/deploy.md) lists the env vars,
backup/upgrade steps, demo-video capture and the limits of this fallback.

## Project layout

```
backend/    FastAPI app, models, services, workers, Alembic, ML, scripts, tests
frontend/   Vite + React + TypeScript + Tailwind, e2e, nginx image
docs/       architecture, API, deploy, decisions, evaluation, measurements,
            OpenAPI, screenshots and demo.mp4
```

## Limitations and future work

- Classifier and duplicate metrics are synthetic and optimistic; retrain on real
  overrides before using the confidence/threshold values in production.
- Two near-identical tickets processed simultaneously can miss each other during
  duplicate detection. [`docs/architecture.md`](docs/architecture.md) records the
  advisory-lock/post-hoc-merge mitigation.
- The demo is single-host with one API process. Worker recovery is bounded but
  takes 2–3 minutes; worker metrics are not aggregated across processes.
- The main frontend bundle is ~943 kB (287 kB gzip); route-level code splitting is
  deferred until a user-visible measurement justifies it.
- No hosted deployment: free tiers for pgvector Postgres + Redis + workers were
  not reliable enough for a zero-cost release, so option 2 ships a reproducible
  local system and a recorded proof instead.

## Licence

MIT — see [LICENSE](LICENSE).
