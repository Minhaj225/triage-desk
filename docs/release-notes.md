# TriageDesk v1.0.0

Release date: 2026-12-07

The first release is a local, zero-cost support-ticket triage service. It covers
API-key and HMAC ingestion, the full Celery triage pipeline, an agent dashboard,
optional local LLM summaries, measured hardening and release documentation.

## Highlights

- Asynchronous, transactional intake with idempotency, per-key rate limiting and
  post-commit enqueue.
- BGE-small embeddings, a scikit-learn classifier, explainable priority rules,
  pgvector duplicate detection, least-loaded assignment and SLA clocks.
- Ack-late workers with CAS claims, retry/backoff, failed-job retry, a stale-claim
  sweeper and exactly-once `triaged` events.
- React dashboard with queue filters, score bars, reasons, duplicate links,
  timeline, overrides, admin screens and dark/mobile layouts.
- Optional Ollama/Gemini summaries that cannot affect triage.
- Request-size limits, CORS allow-list, security headers, hashed API keys, argon2
  passwords and clean dependency audits.
- One-command local demo, production-style Compose file, full CI workflow,
  architecture/API/deploy docs, screenshots and a 2:17 demo video.

## Verified results

| Check | Result |
| --- | --- |
| Classifier macro-F1 | 0.9929 on 280 synthetic test examples |
| Duplicate P/R at threshold 0.81 | 0.968 / 0.500 on 120 labelled pairs |
| Ingest p95 at 30 concurrent | 255 ms (1 worker) / 320 ms (2 workers) |
| Submit→triaged p95 | 12.10 s / 4.43 s (1 / 2 workers) |
| Throughput | 1,537 / 3,035 tickets/min (1 / 2 workers) |
| Chaos, two 200-ticket runs | 0 lost, 0 duplicate triage events; 144–170 s recovery |
| Quality gate | 253 pytest, 94.83% coverage, 15 Vitest, Playwright |

All values come from `ml/evaluate.py`, `scripts/loadtest.py` and
`scripts/chaos_test.py`; see `docs/eval.md`, `docs/performance.md` and
`docs/reliability.md`. Classifier and dedupe metrics use synthetic data.

## Upgrade and setup

```bash
cp .env.example .env
make up
make demo
```

For the production-style topology, replace the example secrets and use:

```bash
make prod-up
make prod-migrate
```

The demo password is local-only. Read `docs/deploy.md` before exposing the stack.

## Known limitations

- Single host, local deployment; no TLS, HA, off-host backup or hosted URL.
- Worker recovery is bounded at 2–3 minutes, not instantaneous.
- Synthetic ML metrics are not real-world accuracy.
- Concurrent dedupe can miss tickets processed at the same instant.
- The main frontend bundle is ~943 kB; route-level splitting is future work.
- CI is committed and locally validated but has not run on GitHub because this
  checkout has no remote. The `v1.0.0` tag and these notes are local; publish
  with `git push --tags` and `gh release create v1.0.0 --notes-file docs/release-notes.md`.
