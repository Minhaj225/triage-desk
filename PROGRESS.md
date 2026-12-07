# Progress

Updated: 2026-12-07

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

- **Phase 6 — Frontend**
  - React 18 + strict TypeScript + Vite + Tailwind app with TanStack Query,
    React Router and a generated OpenAPI type module; JWT in `sessionStorage`,
    protected and admin-only routes, a single 401 handler that clears the query
    cache, and inline loading/empty/error states.
  - Queue: URL-backed status/priority/category/assignee/search filters with a
    280 ms debounce, keyset “Load more”, 10 s polling, score bars, SLA countdowns,
    duplicate and override badges, responsive dense table, dark mode.
  - Ticket detail: classification score bars and confidence, priority reasons,
    duplicate banner with original link, similar tickets, full timeline, status
    and reassignment workbench, accessible override confirmation modal with focus
    trap, and the optional summary panel.
  - Dashboard: open/P1/SLA/duplicate/queue-depth/latency cards, 24 h activity
    area chart, category bars, priority mix, 30 s refresh and a GSAP closing
    statement (reduced-motion aware). Admin API-key and user pages, 404.
  - Design system: warm paper/ink + vermilion light theme and graphite/bone dark
    theme, Outfit display with Geist/Geist Mono, text labels alongside priority
    colour, local generated login photograph, no runtime font/image CDN.
  - Production web image on unprivileged nginx (SPA fallback, `/api` proxy,
    security headers/CSP, gzip, asset caching, `/healthz`); Compose `web` service
    and full-stack `make up`.
  - API support: `GET /users/assignable` for signed-in agents and exact
    `open_tickets`/`p1_open` metrics fields.
  - 15 Vitest component tests and a Playwright login → seeded ticket → override →
    timeline flow; `make screenshots` captures real screens and the GIF.
- **Phase 6b — Optional LLM summaries**
  - `LlmProvider` protocol with noop (default), Ollama `/api/generate` and Gemini
    `generateContent` providers, per-process circuit breaker (3 failures / 300 s)
    and a labelled Prometheus counter.
  - Best-effort `summarize_ticket` task dispatched only after triage commits; a
    provider failure, timeout or open breaker is logged and swallowed, and can
    never change status, priority, attempts or SLA.
  - Summary service locks the ticket, skips non-triaged/already-summarised rows,
    stores the text plus a `summarized` event, strips finished reasoning traces
    and rejects unfinished ones; configurable 60 s timeout.
  - UI summary panel and timeline provider/model line; `LLM_PROVIDER=none`
    remains the default.

- **Phase 7 — Hardening & proof**
  - `scripts/load_harness.py`, `loadtest.py` and `chaos_test.py`: real async
    ingestion, ephemeral API keys (one per 100 tickets), warm-up isolation,
    Postgres-backed submit→triaged measurement, worker SIGKILL and exactly-once
    event assertions.
  - Measured 400-ticket runs: 1 worker 1,536.9 tickets/min / p95 12.10 s;
    2 workers 3,035.4 tickets/min / p95 4.43 s. ONNX threads were bounded at 2
    per process after two processes measured slower than one; the embedding
    model is now baked into the runtime image.
  - Fixed stale-claim recovery: the sweeper now atomically returns stale
    `processing` rows to `pending` before re-enqueueing. Processing staleness is
    120 s and Redis visibility timeout is 180 s. Two independent 200-ticket crash
    runs recovered 200/200 with zero lost and zero duplicate triage events.
  - Security pass: request-size middleware, API/nginx security headers, CORS
    checks, dependency upgrades (`pytest` 9, `react-router-dom` 7, `vitest` 5),
    clean `pip-audit`/`npm audit`, secret scan and `make audit`.
  - nginx now resolves the API at request time through an envsubst template, so
    an API container recreation no longer leaves the web proxy on a stale IP.
  - Results and methods: `docs/performance.md`, `docs/reliability.md`,
    `docs/security.md`.

- **Phase 8 — CI/CD, deploy, docs**
  - Full GitHub Actions workflow: backend services + migration round trip +
    `pip-audit`; frontend Node 22 lint/types/Vitest/build/`npm audit`; Compose e2e
    with `make demo` and Playwright/Chromium; Docker image builds on PRs and GHCR
    tags on `v*`. `actionlint` passes locally.
  - Part 10.3 option 2 chosen: no hosting. Added a production-style Compose file
    with only the web port published, a one-command local demo path
    (`make up && make demo`), the 150-ticket bootstrap and local demo credentials,
    and the documented fallback.
  - Release docs: README rewrite, `docs/architecture.md`, `docs/api.md`,
    `docs/deploy.md`, `docs/release-notes.md`, ADR 0017, and a 2:17 demo video with
    a reproducible recorder.
  - Version bumped to 1.0.0 in the API, backend package, frontend package and
    OpenAPI; local annotated `v1.0.0` tag (GitHub remote/release pending).

## Verification (2026-12-07)

- `make check` green: **253 pytest**, **94.83%** coverage, 15 Vitest tests,
  frontend lint/typecheck/build; `pre-commit run --all-files` and `actionlint`
  pass.
- `make audit` clean: `pip-audit` no known vulnerabilities, `npm audit` zero.
- `make demo DEMO_COUNT=60` completed 60/60 assigned tickets; Playwright passed
  (`1 passed`, 3.4 s) against the same stack. The demo path creates the admin and
  API key without host Python/Node.
- `docker compose -f docker-compose.prod.yml config --quiet` passes; the file
  publishes only the web port and forces `ENVIRONMENT=production`.
- A fresh 200-ticket chaos run passed after the Phase 7 fix: 200/200, 0 lost,
  0 missing/duplicate triage events, max submit→triaged 151.11 s.
- `docs/demo.mp4` is 136.84 s / 869,309 bytes (2:16.8) and shows the real browser
  flow with captured seed/chaos output cards.
- Phase 8 commit `a0eea7f`. GitHub CI, branch protection, GHCR push and a GitHub
  release could not be exercised because this checkout has no remote; the local
  workflow and commands were validated instead.


- `make check` green: ruff, ruff-format, mypy (`app`, `scripts`, `ml`), **253
  pytest** tests at **94.83%**, frontend ESLint, `tsc --noEmit`, **15 Vitest**
  tests and the production build. The main bundle is 942.7 kB (286.6 kB gzip);
  the chunk-size warning remains.
- **Phase 7 load acceptance.** `loadtest.py` submitted 400 real tickets at
  concurrency 30 with four ephemeral keys; all 400 completed, no 429s:
  one worker **1,536.9 tickets/min**, ingest p95 255.2 ms, submit→triaged p95
  12.10 s; two workers **3,035.4 tickets/min**, ingest p95 320.3 ms,
  submit→triaged p95 4.43 s. Full machine specs, raw output and the ONNX
  thread comparison are in `docs/performance.md`.
- **Phase 7 chaos acceptance.** Two independent runs killed the worker with one
  ticket actively processing. Both returned `200/200` tickets, **0 lost, 0
  missing triaged events, 0 duplicate triaged events**; slowest recovery was
  144.17 s and 170.21 s. The first attempt found a real stale-claim bug, fixed
  before these runs; details in `docs/reliability.md`.
- **Security acceptance.** `pip-audit` and `npm audit` report no known
  vulnerabilities after upgrades; oversized requests return the documented 413
  envelope directly and through nginx; API/nginx security headers are present;
  CORS denies an unlisted origin; no secrets are tracked or present in commit
  history beyond the fake PLAN example. See `docs/security.md`.
- **Frontend/API integration.** Playwright passed (`1 passed`, 3.3 s) after the
  router upgrade and nginx resolver change. Recreating only the API container
  leaves `http://localhost:8080` returning `200` for login through the proxy.
- Commit: Phase 7 `39c3cdb`.

## Verification (2026-11-29)

- `make check` green: ruff, ruff-format, mypy (`app`, `scripts`, `ml`), **244
  pytest** tests at **94.84%** coverage, frontend ESLint, `tsc --noEmit`,
  **15 Vitest** tests and the Vite production build. The only warning is the
  925 kB main bundle (280.9 kB gzip); code-splitting is deferred.
- **Phase 6 acceptance.** The web service is healthy on
  <http://localhost:8080>, proxies `/api` to the API and serves the SPA with CSP,
  `X-Frame-Options: DENY`, `nosniff` and a restrictive referrer policy. The
  Playwright flow passed against the live stack (`1 passed`, 2.3 s): login,
  locate a seeded ticket, override its category in the confirmation modal and
  observe the new `category_overridden` event in the timeline.
- **Fresh demo data.** 150 tickets submitted through the real API were all
  assigned; 48 were linked as duplicates. Including earlier fixtures the database
  held 169 tickets. The dashboard and API summary agreed with direct SQL:
  169 total/open, 164 assigned, 5 triaged, 17 P1 open, 53 duplicates
  (rate 0.3136), 9 SLA breaches, 24 h influx 152, p50 0.65 s / p95 1.456 s.
  The metrics comparison is asserted in the acceptance script.
- **Phase 6b Ollama acceptance.** A temporary worker using
  `LLM_PROVIDER=ollama`, `OLLAMA_URL=http://host.docker.internal:11434` and
  `oodbilav1980/athenea-4b-coding:latest` summarised ticket
  `f36d4827-39a5-4bc3-aafe-d52f9fc49cd0` in about 16 s: a 215-character summary
  and `summarized` event appeared while the ticket stayed `assigned`, `billing`,
  P1. The provider’s reasoning trace did not reach the stored text.
- **No-provider path.** `LLM_PROVIDER=none` is the default; unit tests cover
  noop, malformed provider output, timeouts, open breaker and task isolation.
  The normal seed run without any provider still triaged every ticket.
- Screenshots and a six-frame GIF were generated from the running app in
  `docs/screenshots/` (desktop light/dark, mobile queue, detail, modal, dashboard
  KPIs/charts/closing, admin pages).

## Earlier verification (2026-11-28)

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
  `7359912`, Phase 4 `a509de9`, Phase 5 `5ebb0fa`, Phase 6 `222eaca`,
  Phase 6b `df8b7df`, Phase 7 `39c3cdb`, Phase 8 `a0eea7f`.

## In progress

- Nothing.

## Next

- All required phases are complete. The remaining work is optional stretch:
  the retraining loop from overrides, SSE queue updates, refresh-token rotation,
  provisioned Grafana, or tenant/project scoping. No stretch item is required for
  v1.0.0.

## Known issues / notes

- Prometheus counters are per process: ingest in the API, triage/failures in the
  workers, SLA breaches in beat. `GET /metrics` on the API only exposes the API
  process’s view; aggregating worker metrics (multiprocess mode or a worker
  exporter) is deferred to future observability work.
- The unfiltered `GET /tickets` ordering has no `(created_at, id)` index yet. At
  the current size a seq scan is optimal; the load test exercised ingest and
  triage, not queue-list cardinality. Revisit with a larger dataset.
- The synthetic classifier generalises poorly to novel phrasings: 60 of the 150
  varied seed tickets fell back to `other` (confidence below 0.39). This is
  expected from template-generated training data; the UI flags low confidence and
  retraining on real/override data is future work.
- Concurrent tickets can miss each other during dedupe (the plan’s known
  limitation); one seed ticket in a burst lacked the surge reason for this reason.
  A per-cluster advisory lock or post-hoc merge job is the documented mitigation.
- The fastembed ONNX model is baked into the API/worker image (797 MB), so worker
  recreation does not fetch from Hugging Face. Changing `EMBEDDING_MODEL` still
  needs network access on first use.
- The container build cache filled the disk during repeated image rebuilds;
  unused build cache was pruned. Images, containers and volumes were not
  removed.
- CI has not run on GitHub because the checkout has no remote. The four-job
  workflow is committed and locally validated with the same commands; branch
  protection, GHCR pushes and the GitHub release remain remote-only steps.
- The annotated `v1.0.0` tag and `docs/release-notes.md` are local. After adding a
  remote: `git push -u origin main --tags` and
  `gh release create v1.0.0 --notes-file docs/release-notes.md`.
- Part 10.3 option 2 is the release deployment: there is no hosted URL, TLS
  termination, off-host backup or HA. `make prod-up` is a single-host topology.
- The demo bootstrap deliberately resets the local demo admin password; never use
  `make demo` credentials outside the local demo.
- `make seed` reruns create new duplicates because external ids are run-scoped;
  delete `tickets` with `external_id LIKE 'seed-%'` (cascades events) if a clean
  demo dataset is wanted.
- A hard-killed worker can take 2–3 minutes to recover a lost task because the
  sweeper runs every 60 s with a 120 s stale threshold. This is bounded and
  measured, not instant; a dedicated queue-level visibility reclaim is future
  work.
- The load test runs on one host with one API process and one worker container.
  The demo volume at measurement time had one active admin, so assignment had one
  candidate; throughput is a local comparison, not a capacity guarantee.
- The ONNX thread and database-pool settings are host-sensitive. `EMBEDDING_THREADS=2`
  is measured on a 6-core/12-thread Ryzen; the pool comparison was within
  variance, so no pool speedup is claimed.
- The frontend now requires Node 22.12+ because of Vitest 5; CI and the Docker
  builder use Node 22.
- The acceptance environment used rootless Podman through the Docker-compatible
  socket. A stale `localhost/triagedesk-api` tag initially masked the new image;
  the build was tagged explicitly before measuring. Normal Docker Compose users
  do not need that workaround.
- The production image is 797 MB after baking the embedding model, up from
  662 MB; this removes the roughly 25 s Hugging Face fetch on worker restart.
- Phase 3 metrics are on synthetic data and are not real-world accuracy; this is
  stated in `docs/eval.md`, the README and decision 0010.
- The dedupe threshold deliberately trades recall (0.500) for precision (0.968);
  re-tune on real duplicate pairs before production use.
- The build environment had Python 3.14 as `python3`; a Python 3.12 venv is used
  explicitly (`PYTHON ?= python3.12`).
- The main frontend bundle is ~943 kB (287 kB gzip) because Recharts, GSAP and
  the app ship together; introduce route-level `lazy()`/manual chunks if a real
  user measurement justifies it.
- Summaries are deliberately best-effort: no Celery retry, a per-process breaker
  and no persisted provider error. A provider outage simply leaves the summary
  panel empty and is visible in logs/metrics, not on the ticket.
- The Playwright test mutates one seeded ticket’s category (billing → refund) and
  appends an event; reseed for a pristine demo. Mobile layouts were reviewed via
  screenshots, not an automated viewport suite.
- The Phase 6b live check used a local Ollama model that is not part of the repo;
  CI covers the provider code with mocks, not a live model.
