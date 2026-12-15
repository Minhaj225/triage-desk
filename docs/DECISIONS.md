# Decisions

ADR-style log. Each entry records context, the decision and the alternatives
considered. Ambiguities in the original build plan are resolved here.

## 0001 — Scaffold and tool versions

**Context.** Phase 0 fixes the stack but not every version or layout detail.

**Decision.** Use one Python 3.12 virtualenv at `backend/.venv` and install the
backend as an editable package (`pip install -e "backend[dev]"`). Frontend uses
Vite 6, React 18.3 (as specified), TypeScript 5.7 in strict mode, Tailwind 3.4
with PostCSS, ESLint 9 flat config and Vitest 2 (jsdom). Dependencies are expressed
as bounded ranges in `pyproject.toml` / `package.json`; lockfiles pin the frontend.

**Alternatives.** Poetry/uv for Python (more tooling than the plan needs); Tailwind
4 (newer, but its Vite-plugin setup and config surface diverge from the widely
documented 3.x conventions used here); a monorepo workspace manager (unnecessary
for two packages).

## 0002 — Host vs container connection strings

**Context.** `.env.example` documents Docker-internal hosts (`db`, `redis`), but
`make migrate`, `make test`, `make dev-api` run on the host, where those names do
not resolve.

**Decision.** Keep the documented Compose values in `.env.example`. Host-side
Makefile targets force `DATABASE_URL`/`REDIS_URL` with `localhost` (overridable via
`HOST_DATABASE_URL`/`HOST_REDIS_URL`). Compose services will receive the
Docker-internal URLs in Phase 2.

**Alternatives.** Putting `localhost` in `.env.example` (breaks out-of-the-box
Compose for api/worker once they exist); running every command inside a container
(slower feedback, more moving parts).

## 0003 — Test database and isolation

**Context.** Phase 1 requires tests against real Postgres with pgvector and
per-test rollback, while keeping `make test` a single command.

**Decision.** Tests read `TEST_DATABASE_URL` (default
`postgresql+psycopg://triage:triage@localhost:5432/triagedesk_test`), set it as
`DATABASE_URL` before app imports, create the database if missing in a
session-scoped fixture, apply Alembic to it, and wrap each test in an outer
transaction with `join_transaction_mode="create_savepoint"`. This gives real SQL
and real pgvector behaviour with automatic rollback, including for endpoint code
that commits.

**Alternatives.** SQLite in-memory (cannot test pgvector or Postgres constraints);
`docker compose exec` the test suite (slow, depends on the compose stack); truncate
tables between tests (works, but slower and easy to get wrong with identity
sequences).

## 0004 — Coverage gate scope

**Context.** Part 9 sets an 80% gate on the service/worker layer but Phase 0 asks
for a green `make check` on a skeleton that has no services yet.

**Decision.** Measure the whole `app` package with an 80% floor from Phase 0
onward. This is stricter than the plan's minimum, keeps the skeleton honest, and
avoids changing the gate mid-project. Glue code is still excluded from obsessive
testing; if a line is not worth testing it should not be there.

**Alternatives.** Gate only `app/services` and `app/workers` (no data in Phase 0);
no gate until Phase 4 (allows coverage to rot silently).

## 0005 — pgvector integration

**Context.** Part 4 requires a `vector(384)` column and an HNSW index; the Part 3
dependency list omits a pgvector Python helper.

**Decision.** Add the small official `pgvector` package and use
`pgvector.sqlalchemy.Vector(384)` in the model. The extension is created with
explicit `op.execute("CREATE EXTENSION IF NOT EXISTS vector")` in the initial
migration, and the HNSW index is created with explicit SQL because Alembic cannot
express the operator class portably.

**Alternatives.** Hand-rolled `UserDefinedType` (more code to own, easy to get
binding wrong); storing embeddings as `jsonb` (no index, no ANN search).

## 0006 — Auth and API key semantics

**Context.** Phase 1 needs JWT auth, RBAC and API key lifecycle. The plan fixes
argon2, SHA-256 key hashes and constant-time comparison but leaves details open.

**Decision.** JWTs are HS256, include `sub` (user UUID), `role`, `iat`, `exp`, and
are looked up against the database on every request so deactivation takes effect
immediately. Login returns `expires_in` in seconds. API keys use the documented
`td_live_<8-char prefix>_<32-char secret>` format, are generated with
`secrets.token_urlsafe`, stored as SHA-256 of the full key, looked up by prefix and
compared with `hmac.compare_digest`. Revocation is a soft delete (`revoked_at`).
The full key is returned exactly once. Emails are stored lower-cased and unique.
Admin-created users require passwords of at least 12 characters; login only
requires a non-empty password so legacy/short passwords still authenticate.

**Alternatives.** Storing JWTs server-side (extra state, not needed for a 60-minute
token); role claims trusted without a DB lookup (deactivation and role changes
would be delayed); hard-deleting keys (loses audit trail); bcrypt (argon2 is the
plan's choice and the current recommendation).

## 0007 — Error envelope and request IDs

**Context.** Part 5.2 requires a single error shape, correct statuses, no stack
traces and `X-Request-ID` on responses.

**Decision.** An `ApiError` exception plus handlers for validation, HTTP and
unhandled exceptions produce `{"error": {"code", "message", "details"}}`. Error
codes are a fixed snake_case map by status. Unhandled errors are logged with a
stack trace server-side and return a generic 500 body. Incoming `X-Request-ID`
values are accepted only if they match `[A-Za-z0-9._-]{1,64}`; otherwise a UUID4
hex is generated. The ID is bound to structlog context and returned in the header.

**Alternatives.** FastAPI's default `{"detail": ...}` (inconsistent across error
types); echoing arbitrary client request IDs (log injection); including exception
messages in 500s (information leak).

## 0008 — Admin bootstrap and partial-update semantics

**Context.** Phase 1 needs a repeatable way to create the first admin, and
`PATCH /users/{id}` has optional fields whose columns are `NOT NULL`.

**Decision.** `scripts/create_admin.py` creates only by default and refuses an
existing email; `--update` explicitly resets the password, promotes the user to
an active admin and only changes the display name when `--name` is supplied.
`PATCH /users/{id}` excludes explicit JSON `null` values, so null and omission
both mean "leave unchanged" (clearing a non-nullable field would otherwise fail
with a database error). API-key lookup by prefix uses its own index
(`ix_api_keys_key_prefix`).

**Alternatives.** Upserting on every run (silently resets credentials); treating
null as a clear operation (impossible for these columns); requiring clients to
omit fields instead of allowing null (less forgiving, same effect).

## 0009 — Intake idempotency and behaviour during a Redis outage

**Context.** Phase 2 requires both `(source, external_id)` and an
`Idempotency-Key` header, but the Part 4 DDL has no column or index for the
latter. It also requires ingest to keep returning 202 while Redis is stopped, and
the sweeper to recover the backlog once it returns.

**Decision.** Add a nullable `tickets.idempotency_key` plus a partial unique
index on `(source, idempotency_key)` in migration `0002`. A repeated key returns
the original ticket with 200; payloads are *not* compared because storing a
request hash is out of scope for this phase. Redis rate limiting fails open on a
`RedisError` and is bounded by a 0.5 s timeout in a worker thread, so a slow DNS
lookup cannot hold the request open. Enqueue happens after the response is ready
(FastAPI `BackgroundTasks`) and is fail-soft; the Celery producer disables its
retries so an unreachable broker fails fast. Tickets left `pending` are picked up
by `sweep_stuck_tickets`.

**Alternatives.** Keeping idempotency keys only in Redis (not transactional with
the insert, lost on flush); comparing request bodies on repeats (needs another
column and an explicit conflict response, not required here); enqueuing
synchronously before returning (broker latency becomes ingest latency); letting
redis-py's default three retries run (observed 8 s stalls with the broker down).

## 0010 — ML data source: synthetic generator instead of Bitext

**Context.** Part 6.3 prefers a public dataset when its labels map cleanly onto
the fixed taxonomy. The Bitext customer-support dataset was checked: it is
licensed CDLA-Sharing-1.0 and has 27 intents in 11 categories. Mapping it would
cover billing (PAYMENT, INVOICE, ORDER, CANCELLATION_FEE), refund (REFUND) and
part of account_access (ACCOUNT), but it has no intent for outage, bug_report,
feature_request or how_to. CONTACT, FEEDBACK, DELIVERY, NEWSLETTER,
SHIPPING_ADDRESS and similar intents would all collapse into `other`, so four
required classes would be empty and `other` would dominate.

**Decision.** Use Option B: the deterministic template generator in
`ml/prepare_data.py`. It produces 230 examples per class (1,840 total) with
typos, casing/punctuation noise, prefixes/suffixes and deliberate hard negatives
(billing vs refund, outage vs bug_report, how_to vs feature_request). Splits are
stratified 70/15/15 with a fixed seed and exact-text de-duplication across
train/validation/test. The mapping that was considered is kept in
`ml/taxonomy.py` for audit. The synthetic nature is disclosed in
`docs/eval.md`, the README and the artifact metadata; no result is presented as
real-world accuracy.

**Alternatives.** Bitext with four classes dropped (changes the product
taxonomy); Bitext with merged classes (ambiguous labels, skewed distribution); a
hybrid of Bitext plus hand-written examples (still needs synthetic data for half
the taxonomy and makes provenance harder to explain).

## 0011 — Classifier artifact, confidence and dedupe thresholds

**Context.** Phase 3 must select `CLASSIFIER_MIN_CONFIDENCE` on validation, save
a small committed artifact, and choose `DEDUPE_THRESHOLD` from a labelled-pair
sweep while favouring precision.

**Decision.** Embed with `BAAI/bge-small-en-v1.5` (384 dimensions, ONNX via
fastembed) and fit `LogisticRegression(class_weight="balanced")` on the training
split. The confidence threshold maximises validation macro-F1 subject to at
least 75% coverage; predictions below it fall back to `other`. That selected
0.39, and the test split was scored once (`macro-F1 0.9929` on synthetic data).
The 14 KB `classifier-v1.joblib` and `metadata.json` (taxonomy, model name,
metrics, git SHA, timestamp) are committed so serving needs no training step.
`git_sha` records `HEAD` when training ran, which is the parent of the commit
that adds the artifact (a commit cannot contain its own hash); retrain after a
checkout if byte-exact provenance matters.
The dedupe sweep over 120 labelled pairs selected 0.81: it is the highest-recall
threshold with precision >= 95% (precision 0.968, recall 0.500, one false
positive). The 0.50 recall is the deliberate cost of avoiding wrong merges;
re-tune on real duplicate pairs before relying on it.

**Alternatives.** Keeping the previous 0.55/0.88 defaults (not data-driven);
maximising dedupe F1 (about 0.70, but with 12 false positives — a wrong merge is
worse than a missed duplicate); training a transformer (explicitly a non-goal).

## 0012 — Pipeline ordering, surge counting, retry and assignment semantics

**Context.** Part 6.1 lists prioritisation before de-duplication but also says to
run the surge check after de-duplication and before computing priority; it leaves
several edge cases open (surge counting, assignment tie-breaks, which exceptions
retry, how attempts are counted).

**Decision.** Run the steps in this order: claim → prepare text → embed →
classify → de-dupe/cluster → surge → priority → assign → finalise. Priority is
computed last so the surge signal exists. The surge count includes the current
ticket (three arrivals in the cluster in 60 minutes trigger +2). De-dupe writes
nothing; finalisation is one compare-and-set `UPDATE` plus the
`duplicate_detected`, `triaged` and `assigned` events in the same transaction, so
a failed step leaves only the `processing` claim behind.

`ClassifierError`, SQLAlchemy `OperationalError`, `TimeoutError` and `OSError`
are transient: the task releases the claim to `pending` and retries with
exponential backoff (2/4/8/16 s plus up to 25% jitter, `MAX_TASK_RETRIES=5`
attempts). Every other exception is terminal. Both terminal paths write
`status=failed`, one `failed_jobs` row and one `failed` event. `attempts`
increments on every successful claim, so it is the single retry counter.

Assignment considers active `role='agent'` users first and falls back to admins
only when no agent account exists. It prefers agents whose skills contain the
category, then the fewest tickets in `assigned`/`in_progress`, then the oldest
`max(updated_at)` over the agent's tickets as a proxy for last assignment (NULLs
first). A duplicate goes to the original's assignee only while the original is
`assigned` or `in_progress`.

SLA due time is anchored at triage time; `scan_sla` runs every 60 s, processes at
most 200 rows, and flags each ticket once with a compare-and-set plus one
`sla_breached` event.

The runtime image installs `app` into the virtualenv and copies `ml/` to
`/app`, but Celery does not add the working directory to `sys.path`, so the
image now sets `PYTHONPATH=/app`, `.dockerignore` no longer excludes
`ml/models`, and a relative `CLASSIFIER_PATH` resolves against the backend
checkout first and then the working directory.

**Alternatives.** Computing priority before de-dupe (no surge signal); counting
surge without the current ticket (a third arrival is the signal, so it must
count); adding an `assigned_at` column (schema is fixed by Part 4; `updated_at`
is a documented proxy); Celery's `autoretry_for` (cannot release the claim or
record `failed_jobs` deterministically at the terminal attempt).

## 0013 — Ticket queries, overrides, retry and metric definitions

**Context.** Phase 5 fixes the endpoints but leaves the cursor format, override
semantics, retry budget reset, and the exact definition of several summary
metrics open.

**Decision.** List responses are keyset-paginated on `(created_at, id)` descending.
The cursor is URL-safe base64 of `"<created_at ISO>|<uuid>"`; an unparseable
cursor is a `400 invalid_cursor`, while invalid filter values are `422`. `q`
matches the subject case-insensitively (`ILIKE`, wildcards escaped) and `limit`
is capped at 100.

`PATCH` only accepts targets on the Part 5.2 graph and never system-only states
(`pending`, `processing`, `failed`); a failed ticket must go through
`POST /tickets/{id}/retry`, which resets `attempts` to 0 and enqueues it. Category
and priority overrides write `category_overridden` / `priority_overridden` events
with `{from, to, confidence}`, and category overrides set
`category_source=agent`. A priority override recomputes `due_at` from
`triaged_at` and clears `sla_breached_at` when the new deadline is still in the
future (the historical `sla_breached` event stays). Reassigning validates an
active user and writes `reassigned`; clearing the assignee is allowed.

`duplicate_rate` is duplicates divided by tickets that finished triage
(`triaged_at IS NOT NULL`); `triage_latency` uses PostgreSQL `percentile_cont`
over `triaged_at - created_at`; `queue_depth` is `LLEN triage` in Redis (null
when Redis is unreachable); `sla_breaches` counts tickets with
`sla_breached_at`; `tickets_per_hour` returns 24 UTC buckets with zero-filled
gaps. Prometheus counters are per process: ingest is counted by the API,
failures and triage duration by workers, SLA breaches by beat. Aggregating the
worker counters into the API exposition (multiprocess mode or a worker exporter)
is left for the observability work in Phase 7/8.

The demo seed uses one distinct subject per varied ticket so that only the
intentional duplicates and the outage burst cluster; it retries `429`s after the
full `Retry-After` window, and only waits for triage/prints a summary when
`TRIAGEDESK_ADMIN_EMAIL`/`TRIAGEDESK_ADMIN_PASSWORD` are provided.

`EXPLAIN` findings are recorded in `docs/query-plans.md`: status-filtered list
queries use `ix_tickets_status_created`, the similarity query uses the HNSW index
when the planner considers it cheaper, and an unfiltered `(created_at, id)` index
is deferred until Phase 7 load tests justify its write cost.

**Alternatives.** Offset pagination (unstable under inserts and slows with depth);
an opaque signed cursor with an HMAC (no security requirement for a read cursor,
so base64 is enough); auto-moving status when the assignee changes (hides intent
and complicates the status graph); deriving SLA counters from the DB at scrape
time (they are counters, not gauges); sleeping a fixed 10 s on 429 in the seed
(stays inside the same minute and fails, as observed on the first run).

## 0014 — Frontend architecture, API additions and the design system

**Context.** Phase 6 needs a production dashboard, admin screens, component tests
and an end-to-end browser flow against the real API. Two gaps surfaced while wiring
the UI: agents could not list assignable people (`GET /users` is admin-only), and
the metrics summary had no exact “open” or “P1 open” counts even though the dashboard
spec asks for both cards.

**Decision.** The web app is Vite + React 18 + strict TypeScript + Tailwind, with
TanStack Query for every read, React Router for the route tree and Recharts for the
three charts. OpenAPI types are generated from `docs/openapi.json` into
`src/api/schema.ts` and committed so a clean checkout typechecks without running the
API; `npm run generate:api` refreshes them after an API change. The JWT is stored in
`sessionStorage` (per the plan), a single fetch wrapper attaches it, clears it and
emits an unauthorized event on `401`, and the auth provider clears the query cache
and returns the user to `/login`. Polling is 10 s for the queue, 15 s for detail and
timeline, and 30 s for metrics, and pauses in background tabs; cached pages stay
visible through `keepPreviousData`. Queue filters live in the URL, the search input
is debounced by 280 ms, and pagination uses the API cursor with an explicit “Load
more” button rather than infinite scroll. Writes (status, reassignment, overrides,
retry, admin changes) are never optimistic: the server validates the transition,
the UI waits for the response and then invalidates the ticket, timeline, list and
metrics queries, so an audited action can never appear to have succeeded when the
API rejected it. The role guard hides admin navigation and renders an explicit
“admins only” panel instead of a blank route.

The two API additions are deliberately narrow. `GET /users/assignable` returns only
`id`, `display_name`, `role` and `skills` for active users to any signed-in agent,
which is exactly what the owner filter and reassignment control need without leaking
emails or password metadata. `MetricsSummary` gains `open_tickets` (anything outside
resolved/closed/failed) and `p1_open`, computed in the same SQL aggregate as the
rest of the summary, so the dashboard’s two headline cards are true counts rather
than estimates derived from a paginated list.

The visual system is “signal room”: warm paper and ink with a single vermilion
accent in light mode, graphite and bone in dark mode, Outfit for display type and
Geist/Geist Mono for UI and data. Priority and status chips always include a text
label; colour is never the only signal. The login screen is the one editorial page
(asymmetric type, a local generated photograph with a mask reveal, and a GSAP
entrance); inside the app motion is limited to page/queue reveals and one
scroll-scrubbed closing statement, all disabled under `prefers-reduced-motion`. No
remote image or font service is needed at runtime.

The production web image is a multi-stage build on
`nginxinc/nginx-unprivileged:1.27-alpine`, listening on 8080, with SPA fallback,
`/api` proxying to the API service, security headers/CSP, gzip, hashed asset caching
and a `/healthz` endpoint. Compose health checks use `127.0.0.1` because `localhost`
resolved to IPv6 in the container while nginx listened on IPv4, a real failure found
during acceptance. Playwright uses the installed Chrome channel so CI/local runs need
no browser download; credentials come from `E2E_EMAIL`/`E2E_PASSWORD` and the one
test mutates a seeded ticket by overriding its category and asserting the timeline
event. Screenshots and the GIF are generated by `make screenshots` from the running
stack; the GIF uses viewport frames because full-page captures have different
dimensions.

**Alternatives.** Fetching `/users` as an agent and tolerating a 403 (breaks the
reassign/filter requirement); returning emails in the assignable list (unnecessary
exposure); computing open/P1 counts in the browser from loaded pages (wrong as soon
as the list is paginated); optimistic PATCH updates (hides validation failures and
makes the audit timeline lie); offset pagination (unstable under inserts); a global
toast library (the app uses inline, contextual errors); a remote font CDN or stock
image URLs (adds a runtime dependency to a local-first demo); rendering the login
image as a flat background (loses the editorial mask reveal).

## 0015 — Optional summaries: separate task, best effort, per-process breaker

**Context.** Phase 6b asks for pluggable summaries without making any paid service
or provider part of the triage path, and without changing behaviour when
`LLM_PROVIDER=none`.

**Decision.** A small `LlmProvider` protocol exposes `name`, `model` and
`summarize(text) -> str | None`, with `NoopProvider` as the default, an
`OllamaProvider` over `POST /api/generate`, and a `GeminiProvider` over the
Generative Language REST API. The provider is built once per worker process from
settings; an Ollama/Gemini selection with missing URL/key logs a warning and falls
back to the no-op provider instead of failing startup. A `GuardedProvider` wraps
real providers in a thread-safe circuit breaker: three consecutive failures open it
for 300 s, a successful call resets it, and open calls raise `LlmCircuitOpen` without
making a network request.

Triage commits first; only then does `process_ticket` enqueue
`summarize_ticket`. That task is separate from `process_ticket`, has no retry, and
catches provider/database errors so it cannot change the ticket’s status, attempts,
category, priority or SLA. The summary service locks the ticket row, skips anything
not triaged or already summarised, asks the provider once, stores the text and a
`summarized` event in the same transaction, and increments a labelled Prometheus
counter. The timeout defaults to 60 s (local 4B models are slow); `OllamaProvider`
allows 400 generated tokens and `clean_summary` removes a finished reasoning trace,
rejects an unfinished one, collapses whitespace and caps the stored text at 800
characters. The UI shows the summary in a dedicated panel when present; the timeline
shows the provider and model.

**Alternatives.** Calling the provider inside the triage pipeline (makes optional
AI a latency and availability dependency); retrying summaries in Celery (delays
tickets and repeats failures); storing provider errors on the ticket (turns a
best-effort feature into a triage failure); a global (not per-process) breaker
without shared state (each prefork worker has its own view anyway, so a per-process
breaker is honest and simple); trusting a reasoning model’s raw output (leaks a
scratchpad into the UI, as observed live); requiring Ollama for the acceptance run
(the no-provider path is the default and must remain fully functional).

## 0016 — Phase 7 measurement, worker tuning and recovery

**Context.** The load/chaos tests are the project’s proof point, so invalid
measurements are worse than no measurements. During the first run the Compose
project was still using a nine-day-old Phase 2 stub image: tickets reached
`triaged` in milliseconds because the worker was not running the classifier,
embedder or assignment code. The image build had produced
`docker.io/library/triagedesk-api:latest`, while the Podman/Docker Compose
resolver used the older `localhost/triagedesk-api:latest`. All measurements from
that stack were discarded, both tags were aligned, API/worker/beat were recreated
with the current source, and the numbers were measured again.

**Decision — test harness.** `scripts/load_harness.py` is shared by
`loadtest.py` and `chaos_test.py`. It creates one short-lived API key per 100
tickets (through an authenticated admin), submits through the real API and polls
the host-reachable database for `triaged_at`. This keeps the production
120 requests/minute/key limiter enabled instead of weakening it for benchmarks.
Each key is revoked in a `finally` block; tickets use a unique run prefix and
`--cleanup` deletes only that prefix. The load test excludes a warm-up ticket and
reports ingest p50/p95/p99, submit-to-triaged p50/p95/p99 and tickets/minute.
The chaos test waits for a ticket to enter `processing`, runs
`docker compose kill worker`, restarts it, then checks every id for existence,
terminal triage and exactly one `triaged` event.

**Decision — worker tuning.** FastEmbed’s default ONNX thread count
oversubscribed the host when two Celery processes ran concurrently. Two processes
were slower than one (975–1,035 tickets/min, p95 18.2–19.8 s) until
`EMBEDDING_THREADS=2` was set; the same topology then reached 2,761–3,035
tickets/min and p95 4.43–5.11 s. The setting is exposed in config/env and defaults
to 2. The embedding model is downloaded in the builder into
`FASTEMBED_CACHE_PATH` and copied into the runtime image, removing a roughly
25-second Hugging Face fetch on every worker recreation (image 662 MB → 797 MB).
The API database pool is configurable at 10 + 20 connections: a 5 + 10 run
measured 3,402 tickets/min versus 3,035 for 10 + 20, which is within run-to-run
variance. The larger pool is kept for headroom, and no speedup is claimed for it.

**Decision — crash recovery.** The first chaos attempt left one ticket stuck in
`processing`. Visibility redelivery was working, but the task’s CAS only claims
`pending`, and the old sweeper merely re-enqueued the stale processing row, so it
could never be claimed. `triage.reclaim_stuck_tickets` now atomically resets a
bounded batch of stale processing rows to `pending` and returns them with old
pending tickets; the sweeper enqueues them and the normal CAS claim runs. The
processing staleness threshold is 120 s because the task hard limit is 120 s, and
the Celery Redis visibility timeout is 180 s (instead of one hour) so a
SIGKILLed worker’s unacknowledged task is redelivered promptly. Two independent
200-ticket runs then recovered with zero lost and zero duplicate triage events;
the slowest recovered ticket took 144–170 s, versus 347 s with the old threshold.

**Decision — dependency and HTTP hardening.** Phase 7 upgraded `pytest` to 9.2
(PYSEC-2026-1845), `react-router-dom` to 7.18.7 (high-severity open
redirect/ReDoS), and `vitest` to 5.1.2 (critical dev-server/test-runner chain);
`npm audit` is clean. Vitest 5 requires Node 22.12, so the frontend engine and CI
job moved to Node 22. `MAX_REQUEST_BYTES` (1 MiB) is enforced by an ASGI
middleware with the standard error envelope, nginx enforces the same at the
public entry point, and the API adds nosniff/frame/referrer headers. CORS remains
an explicit allow-list; security headers and denied-origin behavior are tested.
The web proxy now resolves `api:8000` at request time via an envsubst template
(`NGINX_RESOLVER`, Docker default `127.0.0.11`) so recreating the API container
does not leave nginx pointing at a stale IP.

**Alternatives.** Disabling the rate limiter for load tests (would make the
reported ingest latency unrepresentative and weaken a production control);
sleeping through the limiter with one key (would cap throughput at 120/min and
hide worker scaling); allowing `processing` rows to be claimed without resetting
their state (harder to audit and risks duplicate work); leaving the stale
threshold at 300 s (recovery took almost six minutes); leaving the model fetch at
runtime (every crash restart would depend on Hugging Face); upgrading Node only
in CI but not in the engine declaration (unreproducible local installs); using
nginx’s startup DNS cache (a real 502 after API recreation, observed during
acceptance).

## 0017 — Phase 8 release, CI and local deployment

**Context.** Phase 8 asks for full CI, a free deployment attempt or a documented
fallback, release docs and a `v1.0.0` tag. The checkout has no GitHub remote, and
Part 10.3 explicitly permits option 2: ship a reproducible local Compose system,
screenshots and a 2–3 minute demo video instead of hosted infrastructure. The
project is zero-cost by rule, and a hosted combination of pgvector Postgres,
Redis, a worker and beat is fragile on current free tiers.

**Decision — deployment.** Choose Part 10.3 option 2. `docker-compose.prod.yml`
is a standalone production-style topology that publishes only the web port and
sets `ENVIRONMENT=production`; `docs/deploy.md` carries the env, backup, upgrade
and limitation notes. No external account, domain, secret or paid service is
required. Option 1 was not attempted because it would add a hosted service
dependency and secret to a release that is explicitly zero-cost and local-first.

**Decision — three-command demo.** The original `make seed` needed a manually
created admin and API key, so a stranger could not reach a populated dashboard in
three commands. `scripts/bootstrap_demo.py` runs inside the API container after
`make up`: it resets the local demo admin, creates a fresh key, and invokes the
existing seed path through the real API. The credentials are deliberately local
demo credentials; production uses `create_admin.py` and never the demo password.
This also gives CI one path that exercises migration, admin/key creation, ingest,
worker processing and the database-backed summary.

**Decision — CI.** One workflow has four jobs: backend (Postgres/Redis services,
ruff, format, mypy, pytest coverage, pip-audit, migration up/down), frontend
(Node 22.12, npm ci, lint, typecheck, Vitest, build, npm audit), e2e (real Compose,
`make demo`, Playwright/Chromium) and docker (build both images on PRs; push
tagged images to GHCR). The plan’s Node 20 line is superseded by Vitest 5’s
Node 22.12 requirement, already recorded in 0016. Branch protection is documented
in the README rather than configured because there is no remote.

**Decision — release artefacts and limitation.** The README has badges, the
Mermaid diagram, screenshots, three-command quickstart, script-backed results,
API/testing/layout sections and limits. `docs/architecture.md`, `docs/api.md` and
`docs/deploy.md` complete the documentation set. `docs/demo.mp4` is a 2:17
recording of the real browser flow plus captured seed/chaos outputs; the recording
script is committed. The annotated `v1.0.0` tag and `docs/release-notes.md` are
local. A GitHub release and GHCR push are intentionally not performed without a
configured remote; `docs/deploy.md` gives the two commands to publish once one
exists.

**Alternatives considered.** Creating a public GitHub repository and pushing
without an explicit account target (external, hard-to-undo action not requested);
managed free-tier Postgres/Redis/host (cost and pgvector/worker limits); keeping
the manual seed flow (fails the three-command acceptance); recording only a GIF
(not the requested 2–3 minute video); putting the production topology behind a
`-f` override (would leave host DB/Redis ports published); silently treating
local checks as GitHub CI (would fabricate a green badge).
