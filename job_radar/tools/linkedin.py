"""
LinkedIn Jobs scraper using the guest jobs API + httpx.

LinkedIn's guest API returns static HTML — no JavaScript execution, no headless
browser fingerprinting. The li_at session cookie authenticates the requests.
"""
import asyncio
import re
import httpx
from dataclasses import dataclass
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)

_JOBS_SEARCH_API = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
_JOB_DETAIL_API = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.linkedin.com/jobs/search/",
}


@dataclass
class ScrapedJob:
    id: str
    title: str
    company: str
    location: str
    url: str
    description: str


def _parse_job_cards(html: str) -> list[dict]:
    """Parse job cards from the search API HTML response."""
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.find_all("li"):
        job_id = card.get("data-entity-urn", "")
        if not job_id:
            # Try nested elements
            inner = card.find(attrs={"data-entity-urn": True})
            job_id = inner.get("data-entity-urn", "") if inner else ""
        job_id = job_id.split(":")[-1]  # strip urn: prefix

        title_el = card.find("h3") or card.find(class_=re.compile(r"title", re.I))
        title = title_el.get_text(strip=True) if title_el else ""

        company_el = card.find("h4") or card.find(class_=re.compile(r"company|subtitle", re.I))
        company = company_el.get_text(strip=True) if company_el else ""

        location_el = card.find(class_=re.compile(r"location|metadata", re.I))
        location = location_el.get_text(strip=True) if location_el else ""

        link_el = card.find("a", href=True)
        url = link_el["href"].split("?")[0] if link_el else f"https://www.linkedin.com/jobs/view/{job_id}/"

        if job_id and title:
            jobs.append({"id": job_id, "title": title, "company": company, "location": location, "url": url})

    return jobs


def _parse_description(html: str) -> str:
    """Extract job description text from a job detail API response."""
    soup = BeautifulSoup(html, "html.parser")
    # Remove script/style noise
    for tag in soup(["script", "style"]):
        tag.decompose()
    desc = soup.find(class_=re.compile(r"description|show-more", re.I))
    if desc:
        return desc.get_text(separator="\n", strip=True)
    return soup.get_text(separator="\n", strip=True)[:3000]


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=4, max=30),
    retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    reraise=True,
)
async def scrape_linkedin_jobs(
    keywords: list[str],
    location: str,
    page_number: int = 0,
) -> tuple[list[ScrapedJob], bool]:
    """
    Scrapes one page of LinkedIn Jobs via the guest API.
    Returns (jobs, has_next_page). page_number is 0-indexed (offset = page * 25).
    """
    settings = get_settings()
    keyword_query = " OR ".join(keywords)
    offset = page_number * 10  # guest API returns 10 results per page

    cookies = {}
    if settings.linkedin_li_at:
        cookies["li_at"] = settings.linkedin_li_at

    async with httpx.AsyncClient(headers=_HEADERS, cookies=cookies, timeout=30, follow_redirects=True) as client:
        # 1. Fetch job listing page
        resp = await client.get(
            _JOBS_SEARCH_API,
            params={"keywords": keyword_query, "location": location, "start": offset},
        )
        log.info("linkedin_search", status=resp.status_code, page=page_number, offset=offset)
        resp.raise_for_status()

        raw_jobs = _parse_job_cards(resp.text)
        log.info("linkedin_cards_found", count=len(raw_jobs), page=page_number)

        # 2. Fetch description for each job (with small delay to be polite)
        jobs: list[ScrapedJob] = []
        for raw in raw_jobs:
            try:
                await asyncio.sleep(0.8)
                detail_resp = await client.get(_JOB_DETAIL_API.format(job_id=raw["id"]))
                description = _parse_description(detail_resp.text) if detail_resp.status_code == 200 else ""
            except Exception as exc:
                log.warning("job_detail_failed", job_id=raw["id"], error=str(exc))
                description = ""

            jobs.append(ScrapedJob(
                id=raw["id"],
                title=raw["title"],
                company=raw["company"],
                location=raw["location"],
                url=raw["url"],
                description=description,
            ))

        # Guest API returns 10 per page; if we got 10, assume there's a next page
        has_next_page = len(raw_jobs) >= 10

    log.info("linkedin_page_done", jobs_extracted=len(jobs), has_next=has_next_page, page=page_number)
    return jobs, has_next_page
