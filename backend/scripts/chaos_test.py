"""Worker-crash chaos test for TriageDesk (Phase 7).

Examples:
    TRIAGEDESK_ADMIN_EMAIL=... TRIAGEDESK_ADMIN_PASSWORD=... make chaos
    ... make chaos CHAOS_ARGS="--runs 2 --count 200"

The script submits tickets through the API, kills the Celery worker mid-run,
restarts it, and verifies every ticket exists exactly once in the triaged state
with exactly one triaged event.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shlex
import subprocess
import time
from pathlib import Path

import httpx
from sqlalchemy import Engine

from scripts.load_harness import (
    DEFAULT_DATABASE_URL,
    HarnessError,
    acquire_keys,
    build_ticket_payload,
    delete_prefix,
    format_seconds,
    make_run_id,
    open_engine,
    processing_count,
    status_counts,
    submit_batch,
    submit_one,
    triaged_event_counts,
    wait_for_states,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Kill a worker during a ticket run")
    parser.add_argument(
        "--api-url", default=os.environ.get("TRIAGEDESK_API_URL", "http://localhost:8000")
    )
    parser.add_argument(
        "--database-url",
        default=os.environ.get("LOADTEST_DATABASE_URL", DEFAULT_DATABASE_URL),
    )
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=360.0)
    parser.add_argument("--request-timeout", type=float, default=30.0)
    parser.add_argument(
        "--kill-after",
        type=float,
        default=10.0,
        help="Maximum seconds to wait for a processing ticket before killing",
    )
    parser.add_argument("--compose-dir", type=Path, default=REPO_ROOT)
    parser.add_argument("--no-warmup", action="store_true")
    parser.add_argument("--cleanup", action="store_true")
    parser.add_argument("--api-key", default=os.environ.get("TRIAGEDESK_API_KEY", ""))
    parser.add_argument("--admin-email", default=os.environ.get("TRIAGEDESK_ADMIN_EMAIL", ""))
    parser.add_argument("--admin-password", default=os.environ.get("TRIAGEDESK_ADMIN_PASSWORD", ""))
    return parser.parse_args(argv)


def _compose_command() -> list[str]:
    return shlex.split(os.environ.get("COMPOSE", "docker compose"))


def _compose(args: argparse.Namespace, *command: str) -> None:
    cmd = [*_compose_command(), *command]
    result = subprocess.run(
        cmd,
        cwd=args.compose_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        extra = (result.stderr or result.stdout).strip()[-500:]
        raise HarnessError(f"{' '.join(cmd)} failed: {extra}")


async def _wait_for_processing(engine: Engine, prefix: str, timeout: float) -> tuple[int, float]:
    """Wait until the worker is actively processing, or the deadline expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        count = await asyncio.to_thread(processing_count, engine, prefix)
        if count > 0:
            return count, 0.0
        await asyncio.sleep(0.01)
    return 0, max(0.0, timeout)


async def _one_run(args: argparse.Namespace, run_number: int) -> bool:
    run_id = make_run_id(f"chaos{run_number}")
    prefix = f"{run_id}-"
    engine = open_engine(str(args.database_url))
    killed = False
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
                    warm = await submit_one(
                        client,
                        pool.key_for(0),
                        {
                            **build_ticket_payload(prefix, 0),
                            "external_id": f"{prefix}warmup",
                        },
                    )
                    if warm.error or warm.ticket_id is None:
                        raise HarnessError(f"warm-up failed: {warm.error}")
                    warm_state = await asyncio.to_thread(
                        wait_for_states, engine, [warm.ticket_id], args.timeout
                    )
                    if warm_state[warm.ticket_id].triaged_at is None:
                        raise HarnessError("warm-up ticket did not finish before timeout")

                submission_task = asyncio.create_task(
                    submit_batch(
                        client,
                        run_id=run_id,
                        keys=pool,
                        count=args.count,
                        concurrency=args.concurrency,
                    )
                )
                processing_at_kill, wait_for_processing = await _wait_for_processing(
                    engine, prefix, args.kill_after
                )
                print(
                    f"run {run_number}: processing at kill={processing_at_kill}, "
                    f"waited {wait_for_processing:.2f}s",
                    flush=True,
                )
                _compose(args, "kill", "worker")
                killed = True
                try:
                    submissions = await submission_task
                finally:
                    _compose(args, "start", "worker")
            finally:
                await pool.close(client)

        submitted_ids = [s.ticket_id for s in submissions if s.ticket_id is not None]
        states = await asyncio.to_thread(wait_for_states, engine, submitted_ids, args.timeout)
        event_counts = await asyncio.to_thread(triaged_event_counts, engine, submitted_ids)
        completed = [state for state in states.values() if state.triaged_at is not None]
        lost = [
            ticket_id
            for ticket_id in submitted_ids
            if ticket_id not in states or states[ticket_id].triaged_at is None
        ]
        duplicate_events = {
            str(ticket_id): count for ticket_id, count in event_counts.items() if count != 1
        }
        missing_events = [
            str(ticket_id) for ticket_id in submitted_ids if ticket_id not in event_counts
        ]
        statuses = status_counts(engine, submitted_ids)
        elapsed = max(
            (state.e2e_seconds or 0.0 for state in completed),
            default=0.0,
        )
        error_count = sum(1 for submission in submissions if submission.error)
        ok = (
            len(submitted_ids) == args.count
            and error_count == 0
            and not lost
            and not duplicate_events
            and not missing_events
            and len(completed) == args.count
        )
        print(
            f"run {run_number}: submitted={len(submitted_ids)}/{args.count} "
            f"completed={len(completed)} statuses={statuses} "
            f"lost={len(lost)} missing_triaged_events={len(missing_events)} "
            f"duplicate_triaged_events={duplicate_events} "
            f"max_e2e={format_seconds(elapsed)}",
            flush=True,
        )
        if error_count:
            print(
                "first submission errors: " + str([s.error for s in submissions if s.error][:5]),
                flush=True,
            )
        if lost:
            print(f"lost ids: {[str(ticket_id) for ticket_id in lost[:5]]}", flush=True)
        if missing_events:
            print(f"missing event ids: {missing_events[:5]}", flush=True)
        return bool(ok)
    finally:
        if killed:
            # Best effort: if the script is interrupted after kill, do not leave
            # the stack without a worker.
            try:
                _compose(args, "start", "worker")
            except HarnessError:
                pass
        if args.cleanup:
            removed = delete_prefix(engine, prefix)
            print(f"cleanup: removed {removed} tickets from {run_id}", flush=True)
        engine.dispose()


async def _run(args: argparse.Namespace) -> int:
    if args.count <= 0 or args.runs <= 0 or args.concurrency <= 0:
        raise HarnessError("--count, --runs and --concurrency must be positive")
    failures: list[int] = []
    for run_number in range(1, args.runs + 1):
        try:
            ok = await _one_run(args, run_number)
        except HarnessError as exc:
            print(f"run {run_number}: harness error: {exc}", flush=True)
            return 2
        if not ok:
            failures.append(run_number)
    if failures:
        print(f"chaos FAILED for runs {failures}")
        return 1
    print(f"chaos PASSED for {args.runs} run(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except HarnessError as exc:
        print(f"chaos test error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
