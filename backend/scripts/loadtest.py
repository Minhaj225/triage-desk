"""Ingest and end-to-end load test for TriageDesk (Phase 7).

Examples:
    TRIAGEDESK_ADMIN_EMAIL=... TRIAGEDESK_ADMIN_PASSWORD=... make loadtest
    ... make loadtest LOADTEST_ARGS="--count 300 --concurrency 30 --workers 2"

The script creates short-lived API keys (or uses TRIAGEDESK_API_KEY for <=100
tickets), submits through the real API, then polls Postgres for submit-to-triaged
latency. It deliberately keeps the production rate limiter enabled.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path
from typing import cast

import httpx

from scripts.load_harness import (
    DEFAULT_DATABASE_URL,
    HarnessError,
    acquire_keys,
    as_dict,
    build_ticket_payload,
    delete_prefix,
    format_seconds,
    make_run_id,
    open_engine,
    submit_batch,
    submit_one,
    wait_for_states,
)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Measure TriageDesk ingest and triage")
    parser.add_argument(
        "--api-url", default=os.environ.get("TRIAGEDESK_API_URL", "http://localhost:8000")
    )
    parser.add_argument(
        "--database-url",
        default=os.environ.get("LOADTEST_DATABASE_URL", DEFAULT_DATABASE_URL),
    )
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--workers", default="2", help="Label for the worker topology")
    parser.add_argument("--label", default="loadtest")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--request-timeout", type=float, default=30.0)
    parser.add_argument("--no-warmup", action="store_true")
    parser.add_argument("--cleanup", action="store_true", help="Delete this run's tickets")
    parser.add_argument("--output", type=Path, help="Write the raw result as JSON")
    parser.add_argument("--api-key", default=os.environ.get("TRIAGEDESK_API_KEY", ""))
    parser.add_argument("--admin-email", default=os.environ.get("TRIAGEDESK_ADMIN_EMAIL", ""))
    parser.add_argument("--admin-password", default=os.environ.get("TRIAGEDESK_ADMIN_PASSWORD", ""))
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    if args.count <= 0:
        raise HarnessError("--count must be positive")
    if args.concurrency <= 0:
        raise HarnessError("--concurrency must be positive")

    run_id = make_run_id("load")
    prefix = f"{run_id}-"
    engine = open_engine(str(args.database_url))
    try:
        async with httpx.AsyncClient(
            base_url=str(args.api_url),
            timeout=args.request_timeout,
            limits=httpx.Limits(
                max_connections=max(20, args.concurrency * 2),
                max_keepalive_connections=max(10, args.concurrency),
            ),
        ) as client:
            pool = await acquire_keys(
                client,
                count=args.count,
                run_id=run_id,
                admin_email=str(args.admin_email),
                admin_password=str(args.admin_password),
                fallback_key=str(args.api_key),
            )
            try:
                if not args.no_warmup:
                    warmup_payload = build_ticket_payload(prefix, 0)
                    warmup_payload["external_id"] = f"{prefix}warmup"
                    warmup = await submit_one(client, pool.key_for(0), warmup_payload)
                    if warmup.error or warmup.ticket_id is None:
                        raise HarnessError(f"warm-up submission failed: {warmup.error}")
                    warm_states = await asyncio.to_thread(
                        wait_for_states, engine, [warmup.ticket_id], args.timeout
                    )
                    if warm_states[warmup.ticket_id].triaged_at is None:
                        raise HarnessError("warm-up ticket was not triaged before timeout")
                    warm_seconds = warm_states[warmup.ticket_id].e2e_seconds or 0
                    print(f"warm-up: {format_seconds(warm_seconds)}", flush=True)

                started = time.perf_counter()
                submissions = await submit_batch(
                    client,
                    run_id=run_id,
                    keys=pool,
                    count=args.count,
                    concurrency=args.concurrency,
                )
            finally:
                await pool.close(client)

        submitted_ids = [s.ticket_id for s in submissions if s.ticket_id is not None]
        states = await asyncio.to_thread(wait_for_states, engine, submitted_ids, args.timeout)
        elapsed = time.perf_counter() - started
        result = as_dict(
            run_id=run_id,
            label=str(args.label),
            workers=str(args.workers),
            count=args.count,
            concurrency=args.concurrency,
            key_count=len(pool.keys),
            submissions=submissions,
            states=states,
            elapsed=elapsed,
        )
        incomplete = args.count - int(result["completed"])
        exit_code = 1 if result["error_count"] or incomplete else 0
        return result, exit_code
    finally:
        if args.cleanup:
            removed = delete_prefix(engine, prefix)
            print(f"cleanup: removed {removed} tickets with prefix {prefix}", flush=True)
        engine.dispose()


def _print_result(result: dict[str, object]) -> None:
    ingest = cast(dict[str, float], result["ingest"])
    e2e = cast(dict[str, float], result["e2e"])
    print()
    print(f"run: {result['run_id']}")
    print(f"label: {result['label']}  workers: {result['workers']}")
    print(
        f"submitted: {result['submitted']}/{result['count']}  "
        f"completed: {result['completed']}/{result['count']}  "
        f"http: {result['http_statuses']}"
    )
    print(
        "ingest latency: "
        f"p50 {format_seconds(float(ingest['p50']))}  "
        f"p95 {format_seconds(float(ingest['p95']))}  "
        f"p99 {format_seconds(float(ingest['p99']))}  "
        f"max {format_seconds(float(ingest['max']))}"
    )
    print(
        "submit-to-triaged: "
        f"p50 {format_seconds(float(e2e['p50']))}  "
        f"p95 {format_seconds(float(e2e['p95']))}  "
        f"p99 {format_seconds(float(e2e['p99']))}  "
        f"max {format_seconds(float(e2e['max']))}"
    )
    throughput = cast(float, result["tickets_per_minute"])
    wall = cast(float, result["elapsed_seconds"])
    print(f"throughput: {throughput:.1f} tickets/min  wall: {format_seconds(wall)}")
    print(f"statuses: {result['statuses']}")
    errors = result["errors"]
    if errors:
        print(f"first errors: {errors}")
    print()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        result, exit_code = asyncio.run(_run(args))
    except HarnessError as exc:
        print(f"load test error: {exc}")
        return 2
    _print_result(result)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, default=str) + "\n")
        print(f"wrote {args.output}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
