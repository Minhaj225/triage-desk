# Security pass — Phase 7

Run on 2026-12-06 against the current working tree. Commands are reproducible
with `make audit` for dependency checks and the curl examples below for the
running stack.

## Dependency audits

### Python

`pip-audit 2.10.1` initially reported two advisories against `pytest 8.4.2`
(PYSEC-2026-1845, reported twice). `pytest` was raised to **9.2.0** (dev
dependency) and the audit was rerun:

```text
No known vulnerabilities found
Name               Skip Reason
------------------ ---------------------------------------------------------------------------------
triagedesk-backend Dependency not found on PyPI and could not be audited: triagedesk-backend (0.1.0)
```

The editable project itself is skipped because it is not a published package;
its third-party dependencies are audited.

### npm

The first `npm audit` reported **10 vulnerabilities: 3 critical, 2 high,
4 moderate, 1 low**. The actionable findings were React Router (high, open
redirect/ReDoS) in the production bundle and Vitest/Tinypool/Vite-node chain
(critical) in development.

Fixes applied with the smallest compatible upgrade:

- `react-router-dom` 6.28.0 → **7.18.7**; the router APIs used by the SPA are
  unchanged and the build, Vitest suite and Playwright flow pass.
- `vitest` 2.1.8 → **5.1.2**; requires Node 22.12+, so `engines`, the frontend
  CI job and the README now use Node 22. The Docker builder was already Node 22.
- `npm audit fix` updated the remaining transitive `cross-spawn` and `minimatch`
  advisories.

Final result:

```text
found 0 vulnerabilities
```

`npm audit --omit=dev` also reports zero production vulnerabilities. `make audit`
runs both audits and requires network access, so it is intentionally not part of
the offline `make check`.

## Request size limit

`MAX_REQUEST_BYTES` is 1,048,576 by default. `BodySizeLimitMiddleware` rejects a
declared larger body before authentication or validation and returns the normal
error envelope:

```text
$ curl ... --data-binary @oversized.json
413 98
{"error":{"code":"payload_too_large","message":"Request body exceeds 1048576 bytes","details":[]}}
```

nginx also has `client_max_body_size 1m;`, so the same limit applies through
`http://localhost:8080`. The FastAPI limit is what protects direct API access on
port 8000; the nginx limit protects the public web entry point.

## Headers, CORS and errors

The API now adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and
`Referrer-Policy: strict-origin-when-cross-origin`; nginx adds those plus
`Permissions-Policy` and a restrictive CSP. Live checks:

```text
API /healthz:   x-content-type-options: nosniff
                x-frame-options: DENY
                referrer-policy: strict-origin-when-cross-origin

Web /:          X-Content-Type-Options: nosniff
                X-Frame-Options: DENY
                Referrer-Policy: strict-origin-when-cross-origin
                Permissions-Policy: camera=(), microphone=(), geolocation=()
                Content-Security-Policy: default-src 'self'; ...; connect-src 'self'
```

CORS uses the explicit `CORS_ORIGINS` allow-list (Compose defaults to the two
local origins). A request with `Origin: http://localhost:8080` gets the matching
`Access-Control-Allow-Origin`; `Origin: http://evil.test` gets no
`Access-Control-Allow-Origin`. Automated tests assert both the allowed and
denied cases.

Unhandled exceptions are logged with a type only and return
`{"error":{"code":"internal_error","message":"Internal server error"}}`; no
traceback or exception message is returned. Validation errors use the documented
envelope. The existing error handlers were reviewed as part of this pass.

## Secrets

No `.env` file is tracked. A scan of the current tree and all commit patches for
API-key, Google-key and private-key patterns found only the deliberately fake
`PLAN.html` example `td_live_ab12cd34_xxxxxxxx...`. `.env.example` contains only
insecure development placeholders and blank optional keys. Docker build contexts
exclude `.env`.

## Container and credential hygiene

- API/worker/beat images run as UID 10001 (`appuser`), not root.
- API keys are stored as SHA-256 hashes; only the prefix is listed; the full key
  is returned once.
- Harness keys are named with the run id, revoked in a `finally` block, and never
  printed. Test cleanup deletes only run-prefixed tickets.
- nginx no longer caches the API container address at startup; it resolves
  `api:8000` through the container DNS with a 10-second validity. A forced API
  recreate while web stays up still returns a successful proxied login.

## Residual risks

- JWT is stored in `sessionStorage` (the plan's explicit trade-off); an XSS bug
  could read it. The CSP limits script sources to self and the app has no
  `dangerouslySetInnerHTML`.
- The CSP permits inline styles because Tailwind/React style attributes need
  them; it does not permit inline scripts.
- Local Compose exposes the API directly on port 8000 and web on 8080 over HTTP.
  TLS termination, reverse-proxy access logs and a login-specific rate limit are
  deployment work, not local demo requirements.
- Rate limiting is per API key (120/min). The user-facing login endpoint is not
  rate-limited separately; add an auth-specific limiter before an internet
  deployment.
- Python dependencies use compatible version ranges, not hash-pinned wheels.
  `pip-audit` must be run regularly; the lock is the installed environment
  captured by CI.
- The audit skips the editable local package by design; it is not a supply-chain
  dependency.
