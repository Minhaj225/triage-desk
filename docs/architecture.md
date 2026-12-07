# Architecture

TriageDesk is a single-tenant, local-first support triage service. The design
optimises for a reliable asynchronous pipeline and an explainable decision at
each step, not for maximum ingest throughput.

## Components

```mermaid
flowchart TB
    subgraph Clients
        Integrator[Integrator / webhook sender]
        Agent[Agent browser]
    end

    subgraph Edge
        Web[nginx SPA + /api proxy]
    end

    subgraph Application
        API[FastAPI API]
        Worker[Celery worker pool]
        Beat[Celery beat]
    end

    subgraph State
        Postgres[(PostgreSQL 16 + pgvector)]
        Redis[(Redis 7)]
    end

    Integrator -->|API key or HMAC| API
    Agent -->|JWT| Web
    Web -->|/api| API
    API -->|ticket + event transaction| Postgres
    API -->|post-commit enqueue| Redis
    Redis --> Worker
    Worker -->|embed / classify / dedupe / assign| Postgres
    Beat -->|sweep + SLA scan| Redis
    Prometheus[Prometheus] -.->|scrape /metrics| API
```

- **API** — FastAPI with synchronous SQLAlchemy. Sync DB access keeps API and
  worker sessions identical and avoids a second database stack.
- **Worker** — Celery with Redis broker, ack-late tasks, prefetch 1 and two
  processes by default. Each process loads the ONNX embedder once and is limited
  to two ONNX threads to avoid oversubscription.
- **Beat** — runs the 60-second sweeper and SLA scan.
- **Postgres** — tickets, append-only events, failed jobs, users and API keys.
  Embeddings are `vector(384)` with an HNSW cosine index.
- **Web** — nginx serves the Vite SPA and proxies `/api` to the API by resolving
  `api:8000` at request time.

## Request lifecycle

1. **Intake.** `POST /api/v1/tickets` (or the HMAC webhook) validates a ticket,
   applies the Redis fixed-window rate limit and checks `(source, external_id)`
   or `Idempotency-Key`. The ticket and `created` event are committed in one
   transaction.
2. **Enqueue after commit.** The API adds `process_ticket(ticket_id)` to Celery
   and returns `202 {id,status:"pending"}`. If Redis is unavailable, the ticket
   remains `pending`; the sweeper later enqueues it.
3. **Claim.** The worker executes a compare-and-set update:
   `pending → processing`, incrementing `attempts`. A second delivery sees no
   row to update and exits.
4. **Pipeline.** Text preparation, BGE-small embedding, logistic-regression
   classification, deterministic priority rules, pgvector nearest-neighbour
   dedupe, assignment and SLA calculation. The final update writes the ticket,
   `triaged` event and optional `assigned`/`duplicate_detected` events.
5. **Work.** Agents poll the queue, inspect top-3 scores and priority reasons,
   override category/priority, change status or reassign. Each mutation is an
   event.
6. **Recovery.** Beat reclaims stale pending/processing rows. SLA scan flags
   breached tickets.

## Data model

The migration is the source of truth (`backend/alembic/versions`). The important
properties:

- `tickets` has text status/category/priority with CHECK constraints, a
  `cluster_id`, `duplicate_of_id`, SLA timestamps, attempts and a nullable
  embedding.
- `ticket_events` is append-only and indexed on `(ticket_id, created_at)`.
- `failed_jobs` holds terminal failures for the admin retry path.
- `users.skills` is a text array of categories; API keys store only a prefix and
  a SHA-256 hash.
- `UNIQUE(source, external_id)` makes ingestion idempotent per source.

The HNSW index supports cosine nearest neighbours. At demo scale Postgres may
choose a sequential scan when a filter is very selective; `docs/query-plans.md`
records the measured plan for the current dataset.

## Reliability model

| Failure | Behaviour |
| --- | --- |
| Redis down during intake | Ticket/event commit still returns `202`; sweeper later re-enqueues. |
| Worker killed after claim | Ack-late redelivery plus sweeper resets stale `processing` to `pending`; one retry, one terminal event. |
| Broker task duplicated | CAS claim means only one execution proceeds; the final update is guarded. |
| Transient model/DB error | Celery retry with exponential backoff and jitter, max 5 attempts. |
| Permanent failure | `status=failed`, one `failed_jobs` row, admin retry allowed. |
| API restart | nginx resolves the new container address at request time. |
| Network partition / database loss | Not handled automatically; this is a single-host demo, documented in `docs/deploy.md`. |

The sweeper uses 120 seconds for stale `processing` because the task hard limit is
120 seconds. Redis visibility timeout is 180 seconds, so a hard-killed worker’s
unacknowledged task is redelivered quickly without racing healthy tasks.

## Explainability

- Classification returns the top-3 probabilities and a calibrated confidence
  threshold; below 0.39 the category becomes `other` and the UI flags it.
- Priority is table-driven: tier, critical/urgency keywords, category and surge
  points produce a score plus human-readable reasons.
- Duplicate detection stores the cosine score in the event payload and links the
  original/cluster.
- Assignment records the chosen agent and falls back to any active agent when no
  one lists the category as a skill.

## Observability

- Structured JSON logs include request ids and ticket ids; unhandled errors log a
  type only and return a generic error envelope.
- Prometheus exposes ingest, triage duration, queue depth, failure and SLA
  counters. The API `/metrics` endpoint only sees API-process counters; worker
  counters remain in worker processes. Aggregating them across processes is
  future work.
- `/healthz` is liveness; `/readyz` checks Postgres and Redis.

## Security boundaries

API keys authenticate machines; JWTs authenticate people; webhook HMAC covers
timestamp plus raw body with a 5-minute tolerance. Passwords use argon2, keys are
compared with constant-time digest checks, CORS is an allow-list, request bodies
are capped at 1 MiB and nginx/API add security headers. No secrets are committed;
`.env.example` is development-only and production refuses its placeholder
secrets.

## Design Q&A

**Why async intake?** Classification and embedding are CPU-heavy; doing them in
the request would turn a broker hiccup into an ingest failure. The API commits
first and enqueues after, so a 202 is a durable promise that the sweeper can keep.

**What if the broker dies at each step?** Before enqueue: ticket stays pending.
During enqueue: same. After enqueue but before worker claim: Redis/Celery
redelivery. After claim: ack-late plus stale-claim reset. During final commit:
the transaction rolls back and the task retries.

**How is idempotency enforced?** The unique `(source, external_id)` constraint
and optional Idempotency-Key return the original ticket. In the worker, status
updates are compare-and-set, so duplicate executions cannot both finalise.

**Why pgvector rather than a dedicated vector database?** One transactional
store keeps ticket state, events, vectors and dedupe candidates consistent.
HNSW is approximate and fast; at demo scale exact search is also viable. The
trade-off is that vector recall is tunable but not guaranteed.

**Why logistic regression on embeddings?** It trains in seconds, produces
calibrated probabilities, and the artifact is tiny. A transformer classifier
would improve novel phrasings but add serving cost and less interpretable
confidence.

**What is the concurrent-dedupe race?** Two tickets can be processed before either
has written its embedding, so each sees only older tickets and neither links to
the other. The mitigation at scale is an advisory lock on a similarity bucket or
a post-hoc merge job; the limitation is acceptable for this demo.

**What would change at 100× volume?** Partition tickets/events by time, use
dedicated priority queues, move embeddings to a batched service, add read
replicas for queries, aggregate worker metrics, and replace the single beat with a
leader-elected scheduler. Multi-tenancy would add tenant ids to every table,
per-tenant keys/secrets, and row-level security.
