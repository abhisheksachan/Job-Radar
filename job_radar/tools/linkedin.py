"""
LinkedIn Jobs scraper using Playwright with stealth mode.

Each run creates a fresh browser context, logs in, searches for jobs,
and paginates until it has enough raw job dicts or runs out of pages.
"""
import asyncio
import random
from dataclasses import dataclass
from playwright.async_api import async_playwright, Page, Browser
from playwright_stealth import stealth_async
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)

LINKEDIN_LOGIN_URL = "https://www.linkedin.com/login"
LINKEDIN_JOBS_URL = "https://www.linkedin.com/jobs/search/"


@dataclass
class ScrapedJob:
    id: str
    title: str
    company: str
    location: str
    url: str
    description: str


async def _human_delay(min_s: float = 1.5, max_s: float = 3.5) -> None:
    await asyncio.sleep(random.uniform(min_s, max_s))


async def _login(page: Page, email: str, password: str) -> None:
    log.info("linkedin_login", email=email)
    await page.goto(LINKEDIN_LOGIN_URL, wait_until="networkidle")
    await _human_delay()
    await page.fill("#username", email)
    await _human_delay(0.5, 1.5)
    await page.fill("#password", password)
    await _human_delay(0.5, 1.5)
    await page.click('[type="submit"]')
    await page.wait_for_url("**/feed/**", timeout=15_000)
    log.info("linkedin_login_success")


async def _extract_job_from_card(page: Page, card) -> ScrapedJob | None:
    try:
        job_id = await card.get_attribute("data-job-id") or await card.get_attribute("data-entity-urn") or ""
        # Strip URN prefix if present: urn:li:jobPosting:12345
        job_id = job_id.split(":")[-1]

        title_el = card.locator(".job-card-list__title, .jobs-unified-top-card__job-title").first
        title = (await title_el.inner_text()).strip() if await title_el.count() > 0 else ""

        company_el = card.locator(".job-card-container__primary-description, .job-card-list__company-name").first
        company = (await company_el.inner_text()).strip() if await company_el.count() > 0 else ""

        location_el = card.locator(".job-card-container__metadata-wrapper li, .job-card-list__footer-wrapper li").first
        location = (await location_el.inner_text()).strip() if await location_el.count() > 0 else ""

        # Click card to load description in the detail panel
        await card.click()
        await _human_delay(1.5, 3.0)

        desc_el = page.locator(".jobs-description__content, .jobs-box__html-content").first
        description = ""
        if await desc_el.count() > 0:
            description = (await desc_el.inner_text()).strip()

        url_el = page.locator("a.jobs-apply-button, .jobs-unified-top-card__content--two-pane a").first
        url = ""
        if await url_el.count() > 0:
            url = await url_el.get_attribute("href") or ""
        if not url:
            url = f"https://www.linkedin.com/jobs/view/{job_id}/"

        if not job_id or not title:
            return None

        return ScrapedJob(
            id=job_id,
            title=title,
            company=company,
            location=location,
            url=url,
            description=description,
        )
    except Exception as exc:
        log.warning("job_extraction_failed", error=str(exc))
        return None


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=4, max=30),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
async def scrape_linkedin_jobs(
    keywords: list[str],
    location: str,
    page_number: int = 0,
) -> tuple[list[ScrapedJob], bool]:
    """
    Scrapes one page of LinkedIn Jobs results.
    Returns (jobs, has_next_page).
    page_number is 0-indexed; LinkedIn uses offset = page_number * 25.
    """
    settings = get_settings()
    keyword_query = " OR ".join(keywords)
    offset = page_number * 25

    jobs: list[ScrapedJob] = []
    has_next_page = False

    async with async_playwright() as pw:
        browser: Browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()
        await stealth_async(page)

        try:
            await _login(page, settings.linkedin_email, settings.linkedin_password)
            await _human_delay()

            search_url = (
                f"{LINKEDIN_JOBS_URL}?keywords={keyword_query}"
                f"&location={location}&start={offset}"
            )
            log.info("linkedin_search", url=search_url, page=page_number)
            await page.goto(search_url, wait_until="networkidle")
            await _human_delay(2.0, 4.0)

            cards = await page.locator(".job-card-container, .jobs-search-results__list-item").all()
            log.info("linkedin_cards_found", count=len(cards), page=page_number)

            for card in cards:
                job = await _extract_job_from_card(page, card)
                if job:
                    jobs.append(job)
                await _human_delay(0.8, 2.0)

            # Check if there's a next page button
            next_btn = page.locator('[aria-label="View next page"]')
            has_next_page = await next_btn.count() > 0 and await next_btn.is_enabled()

        finally:
            await browser.close()

    log.info("linkedin_page_done", jobs_extracted=len(jobs), has_next=has_next_page, page=page_number)
    return jobs, has_next_page
