import httpx
import numpy as np
import litellm
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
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


async def _ollama_embed(texts: list[str], model_name: str, api_base: str) -> list[list[float]]:
    """Direct Ollama /api/embeddings call — works with all Ollama versions."""
    embeddings = []
    async with httpx.AsyncClient(timeout=60.0) as client:
        for text in texts:
            r = await client.post(
                f"{api_base}/api/embeddings",
                json={"model": model_name, "prompt": text},
            )
            r.raise_for_status()
            embeddings.append(r.json()["embedding"])
    return embeddings


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
async def _batch_embed(texts: list[str], model: str, ollama_api_base: str) -> list[list[float]]:
    if not texts:
        return []
    if model.startswith("ollama/"):
        return await _ollama_embed(texts, model.removeprefix("ollama/"), ollama_api_base)
    response = await litellm.aembedding(model=model, input=texts)
    return [item["embedding"] for item in response.data]


async def scorer_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    settings.configure_litellm()
    resume_embedding = state["resume_embedding"]

    unscored = [j for j in state["jobs_scraped"] if j["score"] == 0.0]
    already_scored = [j for j in state["jobs_scraped"] if j["score"] != 0.0]

    if not unscored:
        return state

    log.info("scorer_start", count=len(unscored), model=settings.embedding_model)

    texts = [f"{j['title']} at {j['company']}\n\n{j['description']}" for j in unscored]
    embeddings = await _batch_embed(texts, settings.embedding_model, settings.ollama_api_base)

    scored: list[RawJob] = []
    for job, embedding in zip(unscored, embeddings):
        score = _cosine_similarity(resume_embedding, embedding)
        scored.append({**job, "score": round(score, 4)})

    log.info("scorer_done", scored=len(scored), avg_score=round(float(np.mean([j["score"] for j in scored])), 3))

    return {
        **state,
        "jobs_scraped": already_scored + scored,
    }
