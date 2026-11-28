# Progress

Updated: 2026-11-28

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
  - Makefile targets from Part 3.1, `.env.example`, pre-commit (ruff, ruff-format,
    hygiene, mypy).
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
- **Phase 2 — Ingestion & queue skeleton**
  - `POST /tickets` with Pydantic limits, one transaction for ticket + `created`
    event, 202 (200 on idempotent repeat), post-commit enqueue; idempotency by
    `(source, external_id)` and `Idempotency-Key` (migration `0002`).
  - Per-API-key Redis fixed-window rate limiter with 429 + `Retry-After`, bounded
    at 0.5 s and failing open when Redis is unavailable.
  - `POST /webhooks/generic` with HMAC-SHA256 over `timestamp.body` and a 300 s
    tolerance.
  - Celery app, stub `process_ticket`, `sweep_stuck_tickets` beat every 60 s,
    fail-soft producer.
  - Compose `api`/`worker`/`beat` on one shared multi-stage non-root image.
  - Tests: idempotent repeat, validation, rate limiting, webhook signature/stale
    timestamp, sweeper re-enqueue, CAS double-processing, broker outage.
- **Phase 3 — ML: data, training, evaluation**
  - `ml/taxonomy.py` (eight categories + audited Bitext mapping), deterministic
    synthetic generator with ≥230 examples/class, typos/casing noise and hard
    negatives, fixed-seed stratified 70/15/15 splits with cross-split de-dup.
  - `services/text_prep.py` and lazy, L2-normalised `services/embeddings.py`
    (fastembed `BAAI/bge-small-en-v1.5`).
  - `ml/train.py`: balanced logistic regression, confidence threshold selected on
    validation, committed 14 KB artifact + `metadata.json`.
  - `services/classifier.py`: top-3 categories, confidence, threshold, version.
  - `ml/evaluate.py` (test macro-F1, per-class table, confusion PNG, warm latency,
    `docs/eval.md`) and `ml/evaluate_dedupe.py` (120-pair threshold sweep).
  - Makefile `train`/`eval`, matplotlib in dev extras, `ml` in mypy/CI and image.
- **Phase 4 — Full triage pipeline & reliability**
  - `services/priority.py`: deterministic table-driven rules (tier, critical and
    urgency keywords, category, surge) with points, score bands and readable
    reasons; every weight lives in one module.
  - `services/dedupe.py`: pgvector cosine nearest neighbours inside the 30-day
    window, cluster inheritance, duplicate linking at `DEDUPE_THRESHOLD`, surge
    counting inside 60 minutes.
  - `services/assignment.py`: least-loaded assignment, skill match first, agents
    preferred over admins, stable tie-breaks, duplicate-to-original-assignee.
  - `services/sla.py`: priority-based due times and an idempotent, bounded breach
    scan; `scan_sla` beat task every 60 s.
  - `services/pipeline.py`: claim → prepare → embed once → classify → dedupe/surge
    → priority → assign → single CAS finalise with events; metrics for duration,
    outcomes and failures.
  - `services/triage.py`: CAS claim/release, multi-field finalise, terminal
    `failed` + `failed_jobs` + event, sweeper query.
  - Celery task retry/backoff/jitter (2/4/8/16 s + jitter, 5 attempts) for
    transient errors, immediate failure otherwise; `worker_process_init` warms the
    embedder and classifier per worker process.
  - Image fixes required by the pipeline: `PYTHONPATH=/app` for Celery,
    `ml/models` no longer dockerignored, relative `CLASSIFIER_PATH` falls back to
    the working directory.
  - Tests: priority table and score boundaries, dedupe integration with seeded
    vectors, assignment rules, SLA maths/scan, pipeline end-to-end, double
    execution, transient-then-success and terminal failure paths.
- **Phase 5 — Agent API & metrics**
  - `GET /tickets`: filters (`status`, `priority`, `category`, `assignee_id`,
    `cluster_id`, subject `q`) and stable keyset cursor pagination on
    `(created_at, id)`.
  - `GET /tickets/{id}`, `/events`, `/similar` (cosine scores, excludes self,
    `409` when not embedded).
  - `PATCH /tickets/{id}`: validated status graph, category/priority overrides with
    `{from, to, confidence}` events and `category_source=agent`, reassignment
    validation, priority-driven due-time recomputation.
  - `POST /tickets/{id}/retry` (admin): failed → pending, attempts reset, retried
    event, post-commit enqueue.
  - `GET /metrics/summary` (counts, latency p50/p95, duplicate rate, Redis queue
    depth, SLA breaches, 24 hourly buckets) and Prometheus `/metrics` with ingest,
    triage, queue-depth, failure and SLA series.
  - `/readyz` checks Postgres and Redis; `/metrics/summary` requires JWT.
  - `scripts/seed_demo.py` and `make seed`: 150 varied tickets with intentional
    duplicates and an outage burst through the real API, rate-limit aware, optional
    wait/summary with admin credentials.
  - `scripts/export_openapi.py` and `make openapi` → `docs/openapi.json`.
  - `docs/query-plans.md` records the `EXPLAIN` findings for list and similarity.
  - Tests: RBAC, pagination stability, filters, invalid transitions, override
    events, retry, metrics-vs-DB, Prometheus series, readiness and seed generation.

## Verification (2026-11-28)

- `make check` green: ruff, ruff-format, mypy (`app`, `scripts`, `ml`), 223 pytest
  tests at **95.67%** coverage (1,757 statements, 76 missed), frontend ESLint,
  `tsc --noEmit` and Vite build. Pre-commit hooks pass on both phase commits.
- **Phase 4 live acceptance.** Eleven hand-written tickets submitted through the
  real API with four agent accounts were all assigned. Examples: duplicate-charge
  billing → `billing` p2 / 240 min; enterprise dashboard outage → `outage` p1 /
  60 min with tier+keyword+urgency+category reasons; login-reset → `account_access`
  p2; CSV 500 → `bug_report` p4 / 4,320 min; refund → p3 / 1,440 min; how-to → p4.
  The outage tickets were linked into one cluster (`duplicate_of_id` + a surge
  reason on the third and later arrivals), and duplicates were routed to the
  original's assignee.
- **Phase 4 forced failure.** A temporary worker with a missing
  `CLASSIFIER_PATH` took 35.8 s across five attempts (processing events at
  +2.4 s, +7.1 s, +16.8 s, +35.9 s — exponential backoff with jitter), then the
  ticket became `failed` with `attempts=5` and one `failed_jobs` row
  (`TransientPipelineError: ClassifierError: classifier artifact not found…`).
- **Phase 5 live acceptance.** `make seed` submitted 150 tickets (all `assigned`);
  the API summary’s `total_tickets` and `by_status` matched direct SQL
  (`167` total; `161 assigned`, `5 triaged`, `1 failed`). Queue depth was 0,
  duplicate rate 0.3072, triage latency p50 1.19 s / p95 2.47 s (includes queue
  wait), SLA breaches 7, and 24 hourly buckets. `/metrics` exposed all custom
  series, `/readyz` returned `200 {"database":"ok","redis":"ok"}`, and the seed
  summary reported 48 linked duplicates out of 150.
- **EXPLAIN** (`docs/query-plans.md`): status-filtered list uses
  `ix_tickets_status_created` (0.08 ms); the unfiltered list is a seq scan + top-N
  sort (0.24 ms at 167 rows); similarity is a seq scan by default (0.45 ms) and
  uses `ix_tickets_embedding` when sequential scans are disabled (0.30 ms).
- **Retry live check.** The Phase 4 failed ticket was requeued through
  `POST /api/v1/tickets/{id}/retry` with an admin JWT: `202 {"status":"pending"}`
  and 8 s later it was `assigned` (`outage` p2, attempt 1) with a `retried`
  event followed by a new `processing` → `triaged` → `assigned` timeline. The
  attempts counter was reset before the new claim.
- Commits: Phase 0 `71e46ed`, Phase 1 `630dc38`, Phase 2 `e864d1b`, Phase 3
  `7359912`, Phase 4 `a509de9`, Phase 5 `5ebb0fa`.

## In progress

- Nothing.

## Next

- **Phase 6 — Frontend.** API client with generated types, auth context and
  protected routes, queue page with filters/polling/SLA countdown, ticket detail
  (score bars, reasons, duplicate banner, similar tickets, timeline, actions),
  dashboard KPIs/charts, admin API-key and user pages, a11y/dark-mode pass,
  Vitest component tests, one Playwright login→override flow, nginx image and the
  `web` Compose service.

## Known issues / notes

- Prometheus counters are per process: ingest in the API, triage/failures in the
  workers, SLA breaches in beat. `GET /metrics` on the API only exposes the API
  process’s view; aggregating worker metrics (multiprocess mode or a worker
  exporter) is deferred to the observability work in Phase 7/8.
- The unfiltered `GET /tickets` ordering has no `(created_at, id)` index yet. At
  the current size a seq scan is optimal; add the index if Phase 7 load tests show
  it matters.
- The synthetic classifier generalises poorly to novel phrasings: 52 of the 150
  varied seed tickets fell back to `other` (confidence below 0.39) and average
  confidence was 0.484. This is expected from template-generated training data;
  the UI flags low confidence and retraining on real/override data is future work.
- Concurrent tickets can miss each other during dedupe (the plan’s known
  limitation); one seed ticket in a burst lacked the surge reason for this reason.
  A per-cluster advisory lock or post-hoc merge job is the documented mitigation.
- The fastembed ONNX model is downloaded on first worker use rather than baked
  into the image; pre-downloading it belongs to Phase 7/8 Docker hardening.
- Docker Desktop’s build cache filled the disk twice during image rebuilds;
  `docker builder prune` freed it, and no images, containers or volumes were
  removed.
- CI has not run on GitHub yet (repository has no remote configured); the workflow
  was validated locally with the same commands it runs.
- `make seed` reruns create new duplicates because external ids are run-scoped;
  delete `tickets` with `external_id LIKE 'seed-%'` (cascades events) if a clean
  demo dataset is wanted.
- `make loadtest` and `make chaos` intentionally exit non-zero until Phase 7.
- Phase 3 metrics are on synthetic data and are not real-world accuracy; this is
  stated in `docs/eval.md`, the README and decision 0010.
- The dedupe threshold deliberately trades recall (0.500) for precision (0.968);
  re-tune on real duplicate pairs before production use.
- The build environment had Python 3.14 as `python3`; a Python 3.12 venv is used
  explicitly (`PYTHON ?= python3.12`).
- Frontend Vitest is installed but there are no tests yet; `npm test` uses
  `--passWithNoTests` until Phase 6.
