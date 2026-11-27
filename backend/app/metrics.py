"""Prometheus metrics shared by the API and the workers.

A dedicated registry keeps the exposition limited to TriageDesk series and makes
tests independent of the process-wide default registry.
"""

from prometheus_client import CollectorRegistry, Counter, Histogram

REGISTRY = CollectorRegistry(auto_describe=True)

TRIAGE_TOTAL = Counter(
    "triagedesk_triage_total",
    "Tickets processed by the triage pipeline",
    ["outcome"],
    registry=REGISTRY,
)

TRIAGE_DURATION = Histogram(
    "triagedesk_triage_duration_seconds",
    "Wall-clock time spent running the triage pipeline for one ticket",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=REGISTRY,
)

FAILURES_TOTAL = Counter(
    "triagedesk_failures_total",
    "Tickets that ended in status=failed",
    ["task"],
    registry=REGISTRY,
)

SLA_BREACHES_TOTAL = Counter(
    "triagedesk_sla_breaches_total",
    "Tickets flagged as past their SLA due time",
    registry=REGISTRY,
)
