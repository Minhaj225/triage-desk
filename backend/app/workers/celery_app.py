"""Celery application configuration and beat schedule."""

from celery import Celery
from celery.signals import worker_process_init

from app.config import get_settings

settings = get_settings()

celery_app = Celery("triagedesk", broker=settings.redis_url)

celery_app.conf.update(
    broker_connection_retry_on_startup=True,
    # Bound producer connection retries: an unavailable broker must not hold an
    # ingest request open. The sweeper recovers the pending ticket later.
    broker_transport_options={
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
        "max_retries": 0,
        "interval_start": 0,
        "interval_step": 0,
        "interval_max": 0,
        # A SIGKILLed worker may leave a task unacknowledged in Redis. Reclaim
        # it after three minutes instead of the one-hour default; the hard task
        # limit is 120 s, so a healthy task cannot be redelivered early.
        "visibility_timeout": 180,
    },
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    task_soft_time_limit=90,
    task_time_limit=120,
    task_default_queue="triage",
    beat_schedule={
        "sweep-stuck-tickets": {
            "task": "app.workers.tasks.sweep_stuck_tickets",
            "schedule": 60.0,
        },
        "scan-sla": {
            "task": "app.workers.tasks.scan_sla",
            "schedule": 60.0,
        },
    },
    timezone="UTC",
)

celery_app.autodiscover_tasks(["app.workers"], related_name="tasks")


@worker_process_init.connect
def _warm_models(**_kwargs: object) -> None:
    """Load the ONNX embedder and classifier once per worker process."""
    from app.logging import get_logger
    from app.services.classifier import get_classifier
    from app.services.embeddings import get_embedder

    logger = get_logger("workers.bootstrap")
    try:
        get_embedder().embed_one("warm up")
        _ = get_classifier().version
    except Exception as exc:
        logger.warning("model_warmup_failed", error_type=type(exc).__name__, error=str(exc))
    else:
        logger.info("models_warmed")


# The Celery CLI resolves a module and looks for an attribute named `app`.
app = celery_app
