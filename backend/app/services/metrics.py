"""Application-level metrics used by `GET /api/v1/metrics/summary`."""

from datetime import datetime
from typing import cast

from sqlalchemy.orm import Session

import redis
from app.logging import get_logger
from app.schemas.ticket import MetricsSummary
from app.services import ticket_queries

QUEUE_NAME = "triage"

logger = get_logger("services.metrics")


def queue_depth(client: redis.Redis) -> int | None:
    """Messages waiting on the Celery queue; None when Redis is unavailable."""
    try:
        return cast(int, client.llen(QUEUE_NAME))
    except (redis.RedisError, OSError) as exc:
        logger.warning("queue_depth_unavailable", error_type=type(exc).__name__)
        return None


def summary(db: Session, client: redis.Redis, *, now: datetime | None = None) -> MetricsSummary:
    return ticket_queries.metrics_summary(db, queue_depth=queue_depth(client), now=now)
