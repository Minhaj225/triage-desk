# Reliability — measured chaos results

The Phase 7 chaos test submits 200 real tickets, kills the Celery worker while a
ticket is in `processing`, restarts it, and verifies the database. These results
are from 2026-12-06 on the machine described in
[performance.md](performance.md), with two worker processes.

## What the test asserts

For every submitted ticket id, after recovery:

1. the ticket row exists (zero lost);
2. `triaged_at` is set and the status is terminal (`assigned` or `triaged`);
3. there is exactly one `ticket_events` row of type `triaged` (zero duplicate
   processing);
4. no submission failed and all 200 ids were returned by the API.

The test kills the worker with `docker compose kill worker` as soon as the
database reports at least one ticket in `processing`, then runs
`docker compose start worker`. It waits for every ticket, then queries the
events table directly.

## Final results — two independent runs

| Run | Submitted | Completed | Lost | Missing triaged events | Duplicate triaged events | Max submit→triaged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 200 | 200 | **0** | **0** | **0** | 144.17 s |
| 2 | 200 | 200 | **0** | **0** | **0** | 170.21 s |

Both runs reported `processing at kill=1` and all 200 tickets ended `assigned`.
The slowest ticket in each run is the one that had to be recovered; the other
199 completed while the worker was alive or from queued redelivery. A recovery
time of roughly 2.5–3 minutes is expected because the stale-claim scan runs on
a 60-second beat and uses a 120-second processing threshold.

Raw output:

```text
run 1: processing at kill=1, waited 0.00s
run 1: submitted=200/200 completed=200 statuses={'assigned': 200} lost=0 missing_triaged_events=0 duplicate_triaged_events={} max_e2e=144.17 s
chaos PASSED for 1 run(s)

run 1: processing at kill=1, waited 0.00s
run 1: submitted=200/200 completed=200 statuses={'assigned': 200} lost=0 missing_triaged_events=0 duplicate_triaged_events={} max_e2e=170.21 s
chaos PASSED for 1 run(s)
```

## Bug found and fixed

The first chaos run after the stack rebuild failed with 199 completed and one
ticket stuck in `processing` (no `triaged` event). The visibility timeout
redelivered the task, but `claim_ticket` only accepts `pending -> processing`, so
the worker logged `ticket_not_claimable`; the sweeper also only re-enqueued the
stale row, which still could not be claimed. This was a real recovery bug, not a
test artefact. The failed run timed out with 199/200 completed and one missing
`triaged` event.

The fix is `triage.reclaim_stuck_tickets`: one transaction atomically resets
stale `processing` rows to `pending` (bounded batch) and returns them along with
genuinely old pending tickets. The sweeper then enqueues those ids and the normal
CAS claim succeeds. A regression test checks the reset and both age thresholds.

Two supporting changes came from the measured recovery:

- Celery Redis `visibility_timeout` is 180 s instead of the one-hour default, so
  an unacknowledged task is redelivered after a hard kill. The task hard limit is
  120 s, so a healthy task cannot be prematurely redelivered.
- `SWEEPER_PROCESSING_AFTER_SECONDS` default is 120 s (was 300 s): a healthy task
  cannot exceed the 120 s hard limit, so an older `processing` row is definitely
  abandoned. The first successful run after the claim reset used the old
  300-second threshold and recovered the killed ticket after **346.92 s**; with
  the 120-second threshold, recovery fell to **144–170 s**.

Only the two final runs with the tightened threshold are counted as the Phase 7
acceptance evidence. The earlier run is recorded here to show why the threshold
changed, not as a passing result.

## Reproduce

```bash
export DOCKER_HOST=unix:///run/user/1000/podman/podman.sock  # rootless Podman only
WORKER_CONCURRENCY=2 docker compose up -d --force-recreate worker

TRIAGEDESK_ADMIN_EMAIL=admin@example.com \
TRIAGEDESK_ADMIN_PASSWORD='…' \
make chaos CHAOS_ARGS="--runs 2 --count 200 --concurrency 20 --kill-after 10 --timeout 240 --cleanup"
```

`--cleanup` deletes only the run's prefixed tickets and the script revokes its
temporary API keys. The script refuses to run a 200-ticket batch with a single
key because the production 120/minute limiter would otherwise produce 429s.

## Residual risks

- The hard-kill path can lose one in-flight task; recovery is bounded by the
  sweeper (about 2–3 minutes), not instantaneous. The task that was killed is
  retried once, and the CAS/finalisation path prevents a second `triaged` event.
- The chaos harness kills the single Compose `worker` service. It does not test a
  network partition, Redis loss, Postgres failover, or a worker killed during the
  final database commit. Those are future chaos scenarios.
- The 200-ticket batch is small enough to fit in Redis and Postgres easily; no
  queue-depth or backpressure limit is stressed here.
- The current demo volume has one active admin, so assignment has one candidate.
  The crash-safety properties do not depend on agent count.
