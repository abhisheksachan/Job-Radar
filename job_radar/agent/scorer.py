import numpy as np
import litellm
from job_radar.agent.state import JobSearchState, RawJob
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    va, vb = np.array(a), np.array(b)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


async def _batch_embed(texts: list[str], model: str) -> list[list[float]]:
    if not texts:
        return []
    response = await litellm.aembedding(model=model, input=texts)
    return [item["embedding"] for item in response.data]


async def scorer_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    resume_embedding = state["resume_embedding"]

    # Only score jobs that haven't been scored yet (score == 0.0)
    unscored = [j for j in state["jobs_scraped"] if j["score"] == 0.0]
    already_scored = [j for j in state["jobs_scraped"] if j["score"] != 0.0]

    if not unscored:
        return state

    log.info("scorer_start", count=len(unscored), model=settings.embedding_model)

    # Batch embed all JDs in one API call
    texts = [f"{j['title']} at {j['company']}\n\n{j['description']}" for j in unscored]
    embeddings = await _batch_embed(texts, settings.embedding_model)

    scored: list[RawJob] = []
    for job, embedding in zip(unscored, embeddings):
        score = _cosine_similarity(resume_embedding, embedding)
        scored.append({**job, "score": round(score, 4)})

    log.info("scorer_done", scored=len(scored), avg_score=round(float(np.mean([j["score"] for j in scored])), 3))

    return {
        **state,
        "jobs_scraped": already_scored + scored,
    }
