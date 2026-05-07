from datetime import datetime, timezone
from celery.utils.log import get_task_logger
from job_radar.tasks.worker import app, run_async
from job_radar.db.models import ScrapingRun
from job_radar.db.session import get_session_factory
from job_radar.agent.graph import build_graph

logger = get_task_logger(__name__)


async def _run_scrape_async() -> dict:
    factory = get_session_factory()

    # Create a run record
    async with factory() as session:
        run = ScrapingRun(started_at=datetime.now(timezone.utc), status="running")
        session.add(run)
        await session.commit()
        await session.refresh(run)
        run_id = run.id

    logger.info(f"Started scraping run {run_id}")

    graph = build_graph()
    initial_state = {
        "resume_text": "",
        "resume_embedding": [],
        "run_id": run_id,
        "jobs_scraped": [],
        "jobs_qualified": 0,
        "current_page": 0,
        "has_next_page": True,
        "stop": False,
    }

    try:
        final_state = await graph.ainvoke(initial_state)
        jobs_found = final_state.get("jobs_qualified", 0)

        async with factory() as session:
            run = await session.get(ScrapingRun, run_id)
            if run:
                run.status = "completed"
                run.completed_at = datetime.now(timezone.utc)
                run.jobs_found = jobs_found
                await session.commit()

        logger.info(f"Run {run_id} completed. Jobs found: {jobs_found}")
        return {"run_id": run_id, "jobs_found": jobs_found, "status": "completed"}

    except Exception as exc:
        logger.error(f"Run {run_id} failed: {exc}", exc_info=True)
        async with factory() as session:
            run = await session.get(ScrapingRun, run_id)
            if run:
                run.status = "failed"
                run.completed_at = datetime.now(timezone.utc)
                run.error = str(exc)
                await session.commit()
        raise


@app.task(name="job_radar.tasks.scrape_task.run_scrape", bind=True, max_retries=2)
def run_scrape(self):
    """Celery task: runs the full job-matching agent graph."""
    try:
        return run_async(_run_scrape_async())
    except Exception as exc:
        logger.error(f"Task failed: {exc}", exc_info=True)
        raise self.retry(exc=exc, countdown=60)
