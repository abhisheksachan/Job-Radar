from job_radar.agent.state import JobSearchState, RawJob
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger
from job_radar.tools.linkedin import scrape_linkedin_jobs

log = get_logger(__name__)


async def scraper_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    page = state.get("current_page", 0)

    log.info("scraper_start", page=page)
    scraped, has_next = await scrape_linkedin_jobs(
        keywords=settings.search_keywords_list,
        location=settings.linkedin_location,
        page_number=page,
    )

    new_jobs: list[RawJob] = [
        {
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "url": j.url,
            "description": j.description,
            "score": 0.0,
        }
        for j in scraped
    ]

    existing = state.get("jobs_scraped", [])
    log.info("scraper_done", new=len(new_jobs), total=len(existing) + len(new_jobs))

    return {
        **state,
        "jobs_scraped": existing + new_jobs,
        "current_page": page + 1,
        "has_next_page": has_next,
    }
