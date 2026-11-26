# Progress

Updated: 2026-11-26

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
- **Phase 2 — Ingestion & queue skeleton**
  - `POST /tickets` with Pydantic limits, one transaction for ticket + `created`
    event, 202 (200 on idempotent repeat), post-commit enqueue; idempotency by
    `(source, external_id)` and `Idempotency-Key` (migration `0002`).
  - Per-API-key Redis fixed-window rate limiter with 429 + `Retry-After`, bounded
    at 0.5 s and failing open when Redis is unavailable.
  - `POST /webhooks/generic` with HMAC-SHA256 over `timestamp.body` and a 300 s
    tolerance.
  - Celery app, stub `process_ticket` (CAS claim → triaged placeholders),
    `sweep_stuck_tickets` beat every 60 s, fail-soft producer.
  - Compose `api`/`worker`/`beat` on one shared multi-stage non-root image;
    `make dev-worker` implemented.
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

## Verification (2026-11-26)

- `make check`: ruff, ruff-format, mypy (`app`, `scripts`, `ml`), 134 pytest
  tests at 96.81% coverage, frontend ESLint, `tsc --noEmit` and Vite build.
- Alembic: fresh database upgraded through `0001` and `0002`; later downgrade/
  upgrade cycle verified for `0001` in Phase 1.
- Phase 2 Compose acceptance: 100 submissions all returned 202 and all 100
  reached `triaged` (1.10 s of API time); worker logs show the tasks executing.
  With Redis stopped, 5 new tickets all returned 202 (`pending`) in 0.52–0.56 s
  each; after Redis restarted, beat's sweeper moved all 5 to `triaged` within
  ~2 min 20 s. The earlier 2.4–7.2 s stalls were redis-py retrying a failed DNS
  lookup; the client now has no retries and the limiter is bounded at 0.5 s.
- Compose beat initially crash-looped because the non-root image could not write
  `celerybeat-schedule` in `/app`; the schedule is now `/tmp/celerybeat-schedule`.
- Phase 2 migration `0002` applied to the dev database; admin recreated and an
  API key issued for the live rerun.
- Phase 3: `make train` (validation macro-F1 1.000, threshold 0.39) and
  `make eval` reproduced the same test numbers on a rerun: 280 test examples,
  accuracy 0.9929, macro-F1 0.9929; dedupe sweep selected 0.81 with precision
  0.968, recall 0.500, 1 false positive on 60 negative pairs. Warm single-ticket
  latency: p50 6.48–6.65 ms, p95 8.41–9.65 ms over 50 calls. The real artifact
  predicted `refund` (0.745) for a duplicate-charge/refund ticket.
- Docker image rebuilt with `ml/` included; `python -c "import ml.taxonomy,
  app.services.classifier"` succeeds inside the image.
- Commits: Phase 0 `71e46ed`, Phase 1 `630dc38`, Phase 2 `e864d1b`, Phase 3
  `7359912`.

## In progress

- Nothing.

## Next

- **Phase 4 — Full triage pipeline & reliability**: priority rule engine with
  reasons, pgvector dedupe/cluster/surge logic, least-loaded assignment, SLA
  due-time and breach scan, pipeline wiring that replaces the stub with the
  classifier, retry/backoff/failed_jobs handling, and end-to-end tests.

## Known issues / notes

- Docker Desktop's engine was used for the final Phase 2/3 verification. Build
  cache filled the disk once and was pruned; no images, containers or volumes
  were removed.
- CI has not run on GitHub yet (repository has no remote configured); the workflow
  was validated locally with the same commands it runs.
- `make seed`, `make loadtest`, `make chaos` intentionally exit non-zero until
  their phase is implemented (Phase 5/7).
- Phase 3 metrics are on synthetic data and are not real-world accuracy; this is
  stated in `docs/eval.md`, the README and decision 0010.
- The dedupe threshold deliberately trades recall (0.500) for precision (0.968);
  re-tune on real duplicate pairs before production use.
- The build environment had Python 3.14 as `python3`; a Python 3.12 venv is used
  explicitly (`PYTHON ?= python3.12`).
- Frontend Vitest is installed but there are no tests yet; `npm test` uses
  `--passWithNoTests` until Phase 6.
