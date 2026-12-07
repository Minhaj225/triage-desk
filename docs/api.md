# API guide

Base path: `/api/v1` (health and Prometheus endpoints are outside it).
Interactive docs: <http://localhost:8000/docs>; generated JSON:
[`docs/openapi.json`](openapi.json). The frontend types in
`frontend/src/api/schema.ts` are generated from that JSON.

## Authentication

| Type | Header | Used by |
| --- | --- | --- |
| API key | `X-API-Key: td_live_<prefix>_<secret>` | Integrators submitting tickets |
| JWT | `Authorization: Bearer <token>` | Agents and admins |
| HMAC | `X-Timestamp`, `X-Signature` | Signed generic webhook |

Create an API key as an admin. The full key is returned once; only the prefix is
listed afterwards. Keys are stored as SHA-256 hashes. JWTs expire after 60
minutes by default (`JWT_EXPIRE_MINUTES`).

```bash
TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"triagedesk-demo-123456"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

KEY=$(curl -s -X POST "$API/api/v1/api-keys" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"integration"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["key"])')
```

Never paste a real key into a screenshot, issue or committed file.

## Ingest a ticket

```http
POST /api/v1/tickets
X-API-Key: td_live_...
Idempotency-Key: 7f3c...
Content-Type: application/json

{
  "external_id": "ZD-10492",
  "subject": "Charged twice for March invoice",
  "body": "I see two charges for the same invoice...",
  "requester_email": "jane@example.com",
  "customer_tier": "pro"
}
```

`202 Accepted` means the ticket/event transaction committed and was enqueued.
A repeat of the same `(source, external_id)` or Idempotency-Key returns `200`
with the original ticket. If the broker is down the ticket remains `pending` and
the sweeper recovers it. Subject is at most 200 characters; body at most 10,000.

```json
{"id": "0b8f...", "status": "pending"}
```

## Signed webhook

```http
POST /api/v1/webhooks/generic
X-Timestamp: 1780000000
X-Signature: sha256=<hex>
```

The signature is `HMAC-SHA256(WEBHOOK_SECRET, timestamp + "." + raw_body)`.
Requests with a timestamp more than 300 seconds from server time or a mismatched
signature are rejected. The payload and response are the same as API-key ingest.

## Read and update

| Method and path | Auth | Notes |
| --- | --- | --- |
| `GET /auth/me` | JWT | Current user |
| `GET /tickets` | JWT | `status`, `priority`, `category`, `assignee_id`, `cluster_id`, `q`, `cursor`, `limit` |
| `GET /tickets/{id}` | JWT | Scores, reasons, duplicate/cluster, SLA and summary |
| `GET /tickets/{id}/events` | JWT | Append-only timeline |
| `GET /tickets/{id}/similar?limit=5` | JWT | Nearest tickets; requires an embedding |
| `PATCH /tickets/{id}` | JWT | Status, assignee, category or priority |
| `POST /tickets/{id}/retry` | admin JWT | Requeue a `failed` ticket |
| `GET /api/v1/metrics/summary` | JWT | Counts, latency, duplicate rate, queue depth, SLA |
| `GET/POST/DELETE /api-keys` | admin JWT | List, create (shown once), revoke |
| `GET /users/assignable` | JWT | Active users for filters/reassignment |
| `GET/POST/PATCH /users` | admin JWT | Manage role, skills and active flag |

Queue pagination is keyset-based on `(created_at, id)`: pass the returned
`next_cursor` back as `cursor`. The default page size is 25 and the maximum is
100. `q` is a case-insensitive substring match on the subject.

Valid status transitions are:

```text
pending → processing → triaged | assigned
triaged | assigned → in_progress → resolved → closed
processing → failed → pending (retry only)
resolved → in_progress (reopen)
assigned/triaged/closed → closed (duplicate close)
```

A category override sets `category_source=agent`; both category and priority
overrides write an event with the previous value and model confidence.

## Errors and limits

Every error uses:

```json
{"error": {"code": "validation_error", "message": "Request validation failed", "details": []}}
```

| Status | Meaning |
| --- | --- |
| 400 | Malformed request |
| 401 | Missing/invalid key, JWT or webhook signature |
| 403 | Authenticated but insufficient role |
| 404 | Unknown ticket/user/key |
| 409 | Invalid status transition or no embedding for similarity |
| 413 | Body over `MAX_REQUEST_BYTES` (1 MiB) |
| 422 | Validation failure (including unknown category) |
| 429 | Per-key rate limit; retry after `Retry-After` |

Rate limiting is a fixed window of 120 requests/minute per API key, stored in
Redis. `X-Request-ID` is returned and included in structured logs. There is no
separate login-specific limiter in this release; add one before exposing the API
to the internet.

## Health and metrics

| Path | Purpose |
| --- | --- |
| `GET /healthz` | Process liveness |
| `GET /readyz` | Postgres and Redis dependency check |
| `GET /metrics` | Prometheus text exposition |
| `GET /api/v1/metrics/summary` | Product metrics for the dashboard |

The generated document is refreshed with:

```bash
make openapi
cd frontend && npm run generate:api
```
