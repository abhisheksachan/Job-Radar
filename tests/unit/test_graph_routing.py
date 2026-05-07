import pytest
from job_radar.agent.graph import _route_after_filter
from langgraph.graph import END


def _state(**overrides) -> dict:
    base = {
        "resume_text": "",
        "resume_embedding": [],
        "run_id": 1,
        "jobs_scraped": [],
        "jobs_qualified": 0,
        "current_page": 0,
        "has_next_page": True,
        "stop": False,
    }
    return {**base, **overrides}


def test_route_continues_when_not_stopped():
    assert _route_after_filter(_state(stop=False)) == "scraper"


def test_route_ends_when_stopped():
    assert _route_after_filter(_state(stop=True)) == END


def test_route_ends_when_max_jobs_reached():
    # stop=True is set by filter_store when max reached; routing just reads stop flag
    assert _route_after_filter(_state(stop=True, jobs_qualified=20)) == END


def test_route_ends_when_no_next_page():
    assert _route_after_filter(_state(stop=True, has_next_page=False)) == END
