from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from job_radar.agent.state import JobSearchState
from job_radar.config import get_settings
from job_radar.db.models import Job, ScrapingRun
from job_radar.db.session import get_session_factory
from job_radar.observability.logging import get_logger

log = get_logger(__name__)


async def filter_store_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    threshold = settings.score_threshold
    max_jobs = settings.max_jobs_per_run
    qualified_so_far = state.get("jobs_qualified", 0)

    # Only look at jobs that passed score threshold AND were approved by LLM filter
    candidates = [
        j for j in state["jobs_scraped"]
        if j["score"] >= threshold and j.get("llm_approved", True)
    ]
    log.info("filter_store_start", candidates=len(candidates), threshold=threshold, qualified_so_far=qualified_so_far)

    new_stored = 0
    factory = get_session_factory()

    async with factory() as session:
        # Fetch IDs already in DB to dedup
        existing_ids_result = await session.execute(
            select(Job.id).where(Job.id.in_([j["id"] for j in candidates]))
        )
        existing_ids = {row[0] for row in existing_ids_result.fetchall()}

        for job in candidates:
            if qualified_so_far + new_stored >= max_jobs:
                break
            if job["id"] in existing_ids:
                log.debug("job_already_exists", job_id=job["id"])
                continue

            session.add(Job(
                id=job["id"],
                run_id=state["run_id"],
                source="linkedin",
                title=job["title"],
                company=job["company"],
                location=job["location"],
                url=job["url"],
                description=job["description"],
                score=job["score"],
                status="new",
                found_at=datetime.now(timezone.utc),
                llm_reason=job.get("llm_reason") or None,
            ))
            new_stored += 1
            log.info("job_stored", job_id=job["id"], title=job["title"], score=job["score"])

        # Update run stats
        run = await session.get(ScrapingRun, state["run_id"])
        if run:
            run.jobs_found = qualified_so_far + new_stored

        await session.commit()

    total_qualified = qualified_so_far + new_stored
    should_stop = total_qualified >= max_jobs or not state.get("has_next_page", False)

    log.info("filter_store_done", new_stored=new_stored, total=total_qualified, stop=should_stop)

    return {
        **state,
        "jobs_qualified": total_qualified,
        "stop": should_stop,
    }
