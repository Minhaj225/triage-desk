# Query plans

Measured on the local Compose database (PostgreSQL 16 + pgvector, HNSW index) on
2026-11-27 with **167 tickets and 160 embeddings**, using
`EXPLAIN (ANALYZE, BUFFERS)` against the `triagedesk` database. Timings are from
that run and are only meaningful at this data size.

## `GET /tickets` — no filters

```
Limit  (actual time=0.208..0.211 rows=26)
  ->  Sort  (Sort Key: created_at DESC, id DESC, top-N heapsort)
        ->  Seq Scan on tickets  (actual time=0.010..0.152 rows=167)
Execution Time: 0.240 ms
```

The only `created_at` index is `ix_tickets_status_created (status, created_at)`,
which cannot provide a global `created_at DESC, id DESC` ordering, so the planner
scans and top-N sorts. That is optimal for 167 rows, but keyset pagination still
reads the whole table per page. A `(created_at DESC, id DESC)` index is the
obvious fix once load tests (Phase 7) show it matters; adding it now would only
slow writes.

## `GET /tickets?status=assigned`

```
Limit  (actual time=0.064..0.066 rows=26)
  ->  Incremental Sort  (Presorted Key: created_at)
        ->  Index Scan Backward using ix_tickets_status_created
              Index Cond: ((status)::text = 'assigned'::text)
Execution Time: 0.076 ms
```

The intended `ix_tickets_status_created` index is used; only the `id` tie-break
needs a small incremental sort.

## `GET /tickets?status=assigned&cursor=…`

```
->  Index Scan Backward using ix_tickets_status_created
      Index Cond: (status = 'assigned' AND created_at < now())
      Filter: (ROW(created_at, id) < ROW(now(), '…'::uuid))
Execution Time: 0.172 ms
```

The keyset predicate stays on the index and the page does not grow with the
number of already-seen rows.

## `GET /tickets/{id}/similar`

Default plan at this size:

```
Limit  (actual time=0.425..0.426 rows=5)
  ->  Sort  (Sort Key: (embedding <=> '<vector>'::vector))
        ->  Seq Scan on tickets  (actual time=0.036..0.387 rows=160)
Execution Time: 0.451 ms
```

The 160 vectors fit in 44 shared buffers, so the planner prefers an exact scan.
With `SET enable_seqscan = off` it picks the intended index:

```
->  Index Scan using ix_tickets_embedding on tickets
      Order By: (embedding <=> '<vector>'::vector)
Execution Time: 0.301 ms
```

So `ix_tickets_embedding` (HNSW, `vector_cosine_ops`) serves the cosine ordering
as designed; it becomes the planner's choice as the table grows. Note that the
index can only be used when the query vector is a constant/parameter. A query
that pulls the target embedding through a CTE/join cannot use HNSW — the API
passes it as a bind parameter.

## Findings

- Status-filtered and cursor-paginated list queries use
  `ix_tickets_status_created` as intended.
- The unfiltered list has no ordering index yet; noted for Phase 7 hardening.
- The similarity query uses the HNSW index when the planner considers it cheaper;
  this was verified by disabling sequential scans.
