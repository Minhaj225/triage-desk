from typing import Annotated

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

import redis
from app.api.responses import UNAUTHORIZED_RESPONSES
from app.deps import CurrentUser, DatabaseSession
from app.metrics import QUEUE_DEPTH, REGISTRY
from app.redis import get_redis
from app.schemas.ticket import MetricsSummary
from app.services import metrics as metrics_service

router = APIRouter(prefix="/metrics", tags=["metrics"])
prometheus_router = APIRouter(tags=["metrics"])

RedisClient = Annotated[redis.Redis, Depends(get_redis)]


@router.get(
    "/summary",
    response_model=MetricsSummary,
    responses=UNAUTHORIZED_RESPONSES,
    summary="Counts, triage latency, duplicate rate, queue depth and SLA breaches",
)
def metrics_summary(
    db: DatabaseSession,
    _user: CurrentUser,
    redis_client: RedisClient,
) -> MetricsSummary:
    return metrics_service.summary(db, redis_client)


@prometheus_router.get(
    "/metrics",
    include_in_schema=False,
    summary="Prometheus exposition",
)
def prometheus_metrics(redis_client: RedisClient) -> Response:
    depth = metrics_service.queue_depth(redis_client)
    if depth is not None:
        QUEUE_DEPTH.set(depth)
    return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)
