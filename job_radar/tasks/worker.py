import asyncio
from celery import Celery
from celery.schedules import crontab
from job_radar.config import get_settings

settings = get_settings()

app = Celery("job_radar")
app.config_from_object({
    "broker_url": settings.celery_broker_url,
    "result_backend": settings.celery_result_backend,
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "timezone": "UTC",
    "enable_utc": True,
    "task_track_started": True,
    "worker_prefetch_multiplier": 1,  # one task at a time (browser automation)
    "task_acks_late": True,           # ack after task completes, not when received
})

# Auto-discover tasks in job_radar.tasks.*
app.autodiscover_tasks(["job_radar.tasks"])

# Beat schedule: run every N hours
app.conf.beat_schedule = {
    "scrape-linkedin-jobs": {
        "task": "job_radar.tasks.scrape_task.run_scrape",
        "schedule": crontab(minute=0, hour=f"*/{settings.scrape_interval_hours}"),
    },
}


def run_async(coro):
    """Run an async coroutine from a sync Celery task."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()
