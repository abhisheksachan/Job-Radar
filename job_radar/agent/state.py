from typing import TypedDict


class RawJob(TypedDict):
    id: str           # LinkedIn job ID (used for dedup)
    title: str
    company: str
    location: str
    url: str
    description: str
    score: float      # filled in by scorer node (0.0 initially)


class JobSearchState(TypedDict):
    resume_text: str
    resume_embedding: list[float]
    run_id: int
    jobs_scraped: list[RawJob]   # grows each scraper pass; scorer annotates score in-place
    jobs_qualified: int          # count of jobs written to DB this run
    current_page: int            # which LinkedIn results page to fetch next
    has_next_page: bool          # set by scraper; False means no more LinkedIn pages
    stop: bool                   # True → graph routes to END
