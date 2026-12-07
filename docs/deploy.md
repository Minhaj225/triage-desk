# Deployment

## Chosen path: Part 10.3 option 2 (local Compose)

TriageDesk v1.0.0 is deliberately a **local, zero-cost deployment**. It ships:

- a one-command demo (`make up && make demo`),
- a production-style Compose topology with only the web port published,
- a 2:17 screen-recorded demo at [`docs/demo.mp4`](demo.mp4),
- screenshots in `docs/screenshots/` and the README,
- reproducible measurement, security and reliability documents.

Option 1 (managed Postgres with pgvector + managed Redis + a free container host)
was not chosen. Current free tiers change frequently, and a combination that
keeps pgvector, Redis, an always-on worker and a beat process within zero cost is
not reliable enough for a release that must be reproducible. The fallback is
honest about that limitation rather than presenting a fragile hosted URL.

## Prerequisites

Docker Engine with Compose v2 and about 5 GB free disk. For the production
topology, only a browser is needed; host Python and Node are not required.

## Demo (three commands)

```bash
cp .env.example .env
make up
make demo
```

Open <http://localhost:8080>, sign in as `admin@example.com` /
`triagedesk-demo-123456`. `make demo` waits for health, runs
`alembic upgrade head` inside the API container, creates/resets the demo admin,
creates a fresh API key and submits 150 tickets through the real API. Rerunning
it is safe but creates a new run-scoped seed batch.

If port 8080 or 8000 is already in use, set `WEB_PORT`/`API_PORT` in `.env` before
`make up`.

## Production-style topology

`docker-compose.prod.yml` is standalone, not an override. It publishes only
`${WEB_PORT:-8080}`; Postgres, Redis, API, worker and beat are reachable only on
the Compose network. It sets `ENVIRONMENT=production`, uses bounded JSON logs and
restart policies.

1. Create `.env` from `.env.example` and replace **all** of these:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"  # JWT_SECRET
   python -c "import secrets; print(secrets.token_urlsafe(48))"  # WEBHOOK_SECRET
   ```

   Set `POSTGRES_PASSWORD`, `JWT_SECRET`, `WEBHOOK_SECRET`, `CORS_ORIGINS`,
   `WEB_PORT`, and optionally `TAG` and `WORKER_CONCURRENCY`.

2. Start and migrate:

   ```bash
   make prod-up
   make prod-migrate
   ```

3. Create the first admin inside the API container:

   ```bash
   docker compose -f docker-compose.prod.yml exec -T api \
     python scripts/create_admin.py --email you@example.com
   ```

4. Open the web port, sign in, create an API key under **API keys**, then submit
   through the integration API. Do not seed demo data into a production database.

The application refuses to start with `ENVIRONMENT=production` if either secret
still starts with `dev-only-insecure`.

### Important environment variables

| Variable | Default / production guidance |
| --- | --- |
| `ENVIRONMENT` | Forced to `production` by the prod Compose file |
| `JWT_SECRET` | Required, 32+ random bytes; never the example |
| `WEBHOOK_SECRET` | Required, 32+ random bytes; never the example |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Change the password before exposure |
| `CORS_ORIGINS` | Comma-separated exact browser origins |
| `WEB_PORT` | Published web port; default 8080 |
| `WORKER_CONCURRENCY` | Worker processes; 2 measured, 1 is safer on small hosts |
| `EMBEDDING_THREADS` | ONNX threads per worker; 2 measured on the reference host |
| `MAX_REQUEST_BYTES` | 1 MiB API body limit; nginx enforces the same |
| `LLM_PROVIDER` | `none` by default; optional `ollama` or `gemini` |
| `TAG` | Image tag; defaults to `1.0.0` |

The complete list with defaults is [`.env.example`](../.env.example). Optional LLM
providers are not required; with `LLM_PROVIDER=none` the system is fully local.

## Demo video

The committed video was recorded from the running app and captured command
outputs. To reproduce it:

```bash
# terminal 1: capture the seed output used in the video
make demo DEMO_COUNT=30 > /tmp/demo-seed.txt

# capture a real chaos run (this kills and restarts the worker)
make chaos CHAOS_ARGS="--runs 1 --count 200 --concurrency 20 --cleanup" \
  > /tmp/demo-chaos.txt

# record the browser chapters and convert WebM to H.264 MP4
cd frontend
npx playwright install chromium ffmpeg
E2E_BASE_URL=http://localhost:8080 \
E2E_CHANNEL=chromium \
E2E_EMAIL=admin@example.com \
E2E_PASSWORD=triagedesk-demo-123456 \
DEMO_SEED_OUTPUT=/tmp/demo-seed.txt \
DEMO_CHAOS_OUTPUT=/tmp/demo-chaos.txt \
npm run record:demo
```

The script writes `docs/demo.mp4` (1280×720, about 2:17). The browser portion is a
real Playwright recording; the terminal chapters display the captured output
from the commands above, and the video labels that distinction.

## Operations

- **Migrate:** `make prod-migrate`.
- **Logs:** `docker compose -f docker-compose.prod.yml logs -f api worker beat`.
- **Health:** `curl http://localhost:8080/healthz`; readiness is available inside
  the network at `api:8000/readyz`.
- **Backup:** take a Postgres dump before upgrades:
  `docker compose -f docker-compose.prod.yml exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql`.
- **Upgrade:** back up, pull/build the new tag, run `make prod-migrate`, then
  recreate services. Migrations are forward-only; test downgrades in a copy.
- **Stop:** `make prod-down` (volumes are retained).

There is no TLS termination in this Compose stack. Put it behind a TLS reverse
proxy before exposing it; set `CORS_ORIGINS` to the final origin.

## CI and release

The GitHub Actions workflow builds both images on every PR and pushes
`ghcr.io/<owner>/triagedesk-api` and `ghcr.io/<owner>/triagedesk-web` on a `v*`
tag. It requires a GitHub remote and package permissions. This checkout has no
remote configured, so the release tag is local and there is no GitHub release
URL yet. After adding a remote:

```bash
git push -u origin main --tags
gh release create v1.0.0 --notes-file docs/release-notes.md
```

Branch protection notes are in the README: require `backend`, `frontend`, `e2e`
and `docker` checks on `main`, require a pull request, and disallow force pushes.

## Limits

- One host; no HA, failover, read replicas or off-host backups.
- Worker crash recovery is bounded by the 60-second sweeper and 120-second stale
  threshold, so the slowest recovered ticket can take 2–3 minutes.
- The API and worker share a host; load numbers are a comparison, not a capacity
  guarantee.
- Postgres and Redis are single containers. Losing the host loses both.
- No hosted URL, custom domain or TLS certificate is included.
- Synthetic classifier/dedupe metrics are not production accuracy.
