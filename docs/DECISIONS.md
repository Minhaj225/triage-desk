# Decisions

ADR-style log. Each entry records context, the decision and the alternatives
considered. Ambiguities in `PLAN.html` are resolved here.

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
