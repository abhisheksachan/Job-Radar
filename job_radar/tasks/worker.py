import asyncio
from celery import Celery
from celery.schedules import crontab
from job_radar.config import get_settings

settings = get_settings()

app = Celery("job_radar")
_interval_secs = settings.scrape_interval_hours * 3600

app.config_from_object({
    "broker_url": settings.celery_broker_url,
    "result_backend": settings.celery_result_backend,
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "timezone": "UTC",
    "enable_utc": True,
    "task_track_started": True,
    "worker_prefetch_multiplier": 1,
    "task_acks_late": True,
    # Kill tasks that run longer than one full interval
    "task_soft_time_limit": _interval_secs - 1800,   # graceful SIGTERM 30 min before deadline
    "task_time_limit": _interval_secs - 600,          # hard SIGKILL 10 min before next fire
})

app.conf.include = ["job_radar.tasks.scrape_task"]

# Beat schedule: every N hours.
# expires = interval - 5 min: if the worker is still busy when the next fire
# is imminent, the queued task is discarded rather than stacking up.
app.conf.beat_schedule = {
    "scrape-linkedin-jobs": {
        "task": "job_radar.tasks.scrape_task.run_scrape",
        "schedule": crontab(minute=0, hour=f"*/{settings.scrape_interval_hours}"),
        "options": {"expires": _interval_secs - 300},
    },
}


def run_async(coro):
    """Run an async coroutine from a sync Celery task."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()
