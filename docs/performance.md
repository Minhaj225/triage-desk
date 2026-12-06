# Load test — measured results

These are the outputs of `backend/scripts/loadtest.py` against the real pipeline
on 2026-12-06. No numbers here are estimates. The first Phase 7 measurements were
discarded because the running containers were still a nine-day-old Phase 2 stub
image; the stack was rebuilt, the image was tagged explicitly for the Podman
Compose setup, and the runs below were repeated against the current source.

## Machine and topology

| Item | Value |
| --- | --- |
| Host | Fedora Linux 44, kernel 7.3.6, AMD Ryzen 5 5600H, 6 cores / 12 threads |
| RAM | 14 GiB |
| Container runtime | rootless Podman 5.8.9 with Docker Compose v5.6.1 compatibility |
| Backend Python | 3.12.16 virtualenv |
| API | one uvicorn process; SQLAlchemy pool 10 + 20 overflow |
| Worker | one Celery container, `--concurrency=1` or `--concurrency=2` |
| Embeddings | ONNX `BAAI/bge-small-en-v1.5`, **2 threads per worker process** |
| Database / broker | Postgres 16 + pgvector, Redis 7 (Compose) |
| Test traffic | 400 tickets, concurrency 30, 4 short-lived API keys (100 requests/key) |

The production rate limiter stayed enabled. Each run created its own keys so
each key received at most 100 submissions, below the 120/minute/key limit. Keys
were revoked after the run. A warm-up ticket was submitted and excluded from the
measured batch.

Ingest latency is the client-side `POST /api/v1/tickets` response time.
Submit-to-triaged is `tickets.triaged_at - tickets.created_at`, including queue
wait, worker processing and dedupe. Throughput is completed tickets divided by
the wall time from the first measured POST until the last ticket was triaged.

## Results

| Worker processes | Throughput | Ingest p50 | Ingest p95 | Ingest p99 | Triaged p50 | Triaged p95 | Triaged p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **1,536.9 tickets/min** | 200.6 ms | 255.2 ms | 284.3 ms | 6.27 s | **12.10 s** | 12.68 s |
| 2 | **3,035.4 tickets/min** | 228.0 ms | 320.3 ms | 438.6 ms | 2.22 s | **4.43 s** | 4.56 s |

Both runs submitted and completed 400/400 tickets with HTTP `202`, no 429s and
no lost work. Two worker processes gave **1.98× the throughput** and cut p95
submit-to-triaged latency by **2.7×**. The 30-concurrent ingest path is the
limiter here (p95 around 255–320 ms); this is not a claim about maximum API
throughput.

### Raw final run — one worker

```text
warm-up: 12.2 ms
submitted: 400/400  completed: 400/400  http: {'202': 400}
ingest latency: p50 200.6 ms  p95 255.2 ms  p99 284.3 ms  max 308.2 ms
submit-to-triaged: p50 6.27 s  p95 12.10 s  p99 12.68 s  max 12.82 s
throughput: 1536.9 tickets/min  wall: 15.62 s
statuses: {'assigned': 400}
```

### Raw final run — two workers

```text
warm-up: 44.0 ms
submitted: 400/400  completed: 400/400  http: {'202': 400}
ingest latency: p50 228.0 ms  p95 320.3 ms  p99 438.6 ms  max 703.8 ms
submit-to-triaged: p50 2.22 s  p95 4.43 s  p99 4.56 s  max 4.65 s
throughput: 3035.4 tickets/min  wall: 7.91 s
statuses: {'assigned': 400}
```

## What the load test changed

### 1. ONNX thread oversubscription (large, measured)

The first real-pipeline run used FastEmbed's default ONNX thread count. Two
Celery processes were **slower than one**:

| Configuration | 2-process throughput | p95 submit-to-triaged |
| --- | ---: | ---: |
| FastEmbed default threads | 1,034.6 tickets/min | 18.15 s |
| FastEmbed default threads (repeat) | 975.0 tickets/min | 19.77 s |
| `EMBEDDING_THREADS=2` | 2,760.8 tickets/min | 5.11 s |
| `EMBEDDING_THREADS=2` (final repeat) | 3,035.4 tickets/min | 4.43 s |

Each ONNX session was using enough threads that two workers fought over the
same 12 hardware threads. Limiting each process to two threads produced roughly
a 2.7–3.1× throughput improvement and a 3.5–4.5× p95 improvement with no extra
hardware. The setting is now `EMBEDDING_THREADS` (default `2`) in
`backend/app/config.py`.

### 2. Embedding model baked into the image

A fresh worker previously pulled five model files from Hugging Face during
`worker_process_init`; the observed cold fetch took about 25 seconds. The
builder now downloads `BAAI/bge-small-en-v1.5` into `FASTEMBED_CACHE_PATH` and
copies that cache into the runtime image, so a recreated worker logs
`models_warmed` immediately after Celery starts. Image size grew from 662 MB to
797 MB. Changing `EMBEDDING_MODEL` still works but requires a network fetch at
runtime.

### 3. Database pool sizing (inconclusive, documented honestly)

`DB_POOL_SIZE` and `DB_MAX_OVERFLOW` are now configurable and default to
10 + 20 so a 30-concurrent ingest burst does not immediately queue on
SQLAlchemy's default five connections. A controlled 5 + 10 run measured
3,402 tickets/min versus 3,035 for 10 + 20, so the throughput difference is
within run-to-run variance; no speedup is claimed. The larger pool is retained
for headroom, and the API p95 remains the bottleneck at this concurrency.

## Reproduce

Run from the repository root after `make up`, `make migrate` and `make seed`.
For rootless Podman, export the Docker-compatible socket first; Docker users can
omit it.

```bash
export DOCKER_HOST=unix:///run/user/1000/podman/podman.sock

WORKER_CONCURRENCY=1 docker compose up -d --force-recreate worker
TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='…' \
make loadtest LOADTEST_ARGS="--count 400 --concurrency 30 --workers 1 --label 1-proc --cleanup"

WORKER_CONCURRENCY=2 docker compose up -d --force-recreate worker
TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='…' \
make loadtest LOADTEST_ARGS="--count 400 --concurrency 30 --workers 2 --label 2-proc --cleanup"
```

The script creates and revokes its own API keys; it never prints a full key.
`--cleanup` removes only tickets whose external ids start with that run's prefix.
When admin credentials are absent it falls back to `TRIAGEDESK_API_KEY` and
refuses batches above 100, because a single key would hit the real rate limiter.

## Limitations

- One host, one API process, one worker container. It does not characterise a
  multi-host cluster or network latency between services.
- The database used for this run had a single active admin (from an older demo
  volume), so assignment chose that account; dedupe, embedding and classification
  costs were fully exercised, but agent-selection cardinality was minimal.
- Test subjects repeat across eight templates, which deliberately exercises the
  duplicate path; this is not a representative distribution of production text.
- The API and worker share the host CPU. The numbers are useful for comparing
  changes on this machine, not as a capacity guarantee.
