import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from job_radar.agent.filter_store import filter_store_node


def _make_job(job_id: str, score: float) -> dict:
    return {"id": job_id, "title": "Dev", "company": "X", "location": "", "url": "", "description": "", "score": score}


def _base_state(**overrides) -> dict:
    base = {
        "run_id": 1,
        "jobs_scraped": [],
        "jobs_qualified": 0,
        "has_next_page": True,
        "stop": False,
    }
    return {**base, **overrides}


@pytest.mark.asyncio
async def test_filters_below_threshold(monkeypatch):
    """Jobs below threshold are not stored."""
    state = _base_state(jobs_scraped=[_make_job("1", 0.50)])

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=MagicMock(fetchall=lambda: []))
    mock_session.get = AsyncMock(return_value=None)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_factory = MagicMock(return_value=mock_session)

    with patch("job_radar.agent.filter_store.get_session_factory", return_value=mock_factory), \
         patch("job_radar.agent.filter_store.get_settings") as mock_cfg:
        mock_cfg.return_value.score_threshold = 0.70
        mock_cfg.return_value.max_jobs_per_run = 20
        result = await filter_store_node(state)

    assert result["jobs_qualified"] == 0
    mock_session.add.assert_not_called()


@pytest.mark.asyncio
async def test_stops_at_max_jobs(monkeypatch):
    """stop=True when max_jobs_per_run reached."""
    jobs = [_make_job(str(i), 0.85) for i in range(5)]
    state = _base_state(jobs_scraped=jobs, jobs_qualified=18)

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=MagicMock(fetchall=lambda: []))
    mock_session.get = AsyncMock(return_value=None)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    with patch("job_radar.agent.filter_store.get_session_factory", return_value=MagicMock(return_value=mock_session)), \
         patch("job_radar.agent.filter_store.get_settings") as mock_cfg:
        mock_cfg.return_value.score_threshold = 0.70
        mock_cfg.return_value.max_jobs_per_run = 20
        result = await filter_store_node(state)

    assert result["jobs_qualified"] == 20
    assert result["stop"] is True
