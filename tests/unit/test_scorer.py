import pytest
import numpy as np
from unittest.mock import AsyncMock, patch
from job_radar.agent.scorer import _cosine_similarity, scorer_node


def test_cosine_similarity_identical():
    v = [1.0, 0.0, 0.5]
    assert _cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal():
    assert _cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_similarity_zero_vector():
    assert _cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


@pytest.mark.asyncio
async def test_scorer_node_skips_already_scored():
    state = {
        "resume_embedding": [1.0, 0.0],
        "jobs_scraped": [
            {"id": "1", "title": "Eng", "company": "A", "location": "", "url": "", "description": "", "score": 0.85},
        ],
    }
    # If all jobs already have scores, no embedding call should be made
    with patch("job_radar.agent.scorer.litellm.aembedding") as mock_embed:
        result = await scorer_node(state)
        mock_embed.assert_not_called()
    assert result["jobs_scraped"][0]["score"] == 0.85


@pytest.mark.asyncio
async def test_scorer_node_scores_unscored_jobs():
    resume_emb = [1.0, 0.0]
    jd_emb = [0.8, 0.6]  # not identical — will get a cosine < 1.0

    mock_response = AsyncMock()
    mock_response.data = [{"embedding": jd_emb}]

    state = {
        "resume_embedding": resume_emb,
        "jobs_scraped": [
            {"id": "42", "title": "Dev", "company": "B", "location": "", "url": "", "description": "text", "score": 0.0},
        ],
    }

    with patch("job_radar.agent.scorer.litellm.aembedding", return_value=mock_response):
        result = await scorer_node(state)

    scored_job = result["jobs_scraped"][0]
    expected = float(np.dot([1.0, 0.0], [0.8, 0.6]) / (np.linalg.norm([1.0, 0.0]) * np.linalg.norm([0.8, 0.6])))
    assert scored_job["score"] == pytest.approx(expected, abs=0.001)
