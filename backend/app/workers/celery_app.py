"""Celery application configuration and beat schedule."""

from celery import Celery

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
    },
    timezone="UTC",
)

celery_app.autodiscover_tasks(["app.workers"], related_name="tasks")

# The Celery CLI resolves a module and looks for an attribute named `app`.
app = celery_app
