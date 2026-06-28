"""
Celery app configuration for Circuit AI.

Usage:
    celery -A app.services.celery_app worker --loglevel=info

The broker defaults to redis://localhost:6379/0.
Override with CELERY_BROKER_URL and CELERY_RESULT_BACKEND env vars.
"""
import os
from celery import Celery
from celery.signals import worker_ready, worker_shutdown

BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery(
    "circuit_ai",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=3600,  # results expire after 1 hour
)


@worker_ready.connect
def on_worker_ready(sender, **kwargs):
    print(f"[Celery] Worker ready — {sender.hostname}")


@worker_shutdown.connect
def on_worker_shutdown(sender, **kwargs):
    print(f"[Celery] Worker shutting down — {sender.hostname}")


# Import tasks so they get registered
from app.services import tasks  # noqa: E402, F401
