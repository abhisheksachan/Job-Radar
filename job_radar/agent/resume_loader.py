import hashlib
import httpx
import json
import os
import pdfplumber
import litellm
from job_radar.agent.state import JobSearchState
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)

RESUME_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "resume", "resume.pdf")
CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "resume_embedding_cache.json")


def _file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_cache(model: str) -> list[float] | None:
    """Return cached embedding if resume hasn't changed and model matches."""
    if not os.path.exists(CACHE_PATH):
        return None
    try:
        with open(CACHE_PATH) as f:
            cache = json.load(f)
        if cache.get("resume_hash") == _file_hash(RESUME_PATH) and cache.get("model") == model:
            log.info("resume_embedding_cache_hit", model=model)
            return cache["embedding"]
    except Exception:
        pass
    return None


def _save_cache(embedding: list[float], model: str) -> None:
    cache = {
        "resume_hash": _file_hash(RESUME_PATH),
        "model": model,
        "embedding": embedding,
    }
    with open(CACHE_PATH, "w") as f:
        json.dump(cache, f)


def _parse_pdf(path: str) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages).strip()


async def _embed_text(text: str, model: str, ollama_api_base: str) -> list[float]:
    if model.startswith("ollama/"):
        model_name = model.removeprefix("ollama/")
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{ollama_api_base}/api/embeddings",
                json={"model": model_name, "prompt": text},
            )
            r.raise_for_status()
            return r.json()["embedding"]
    response = await litellm.aembedding(model=model, input=[text])
    return response.data[0]["embedding"]


async def resume_loader_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    settings.configure_litellm()

    if not os.path.exists(RESUME_PATH):
        raise FileNotFoundError(
            f"resume.pdf not found at {RESUME_PATH}. "
            "Drop your resume as resume/resume.pdf in the project root."
        )

    resume_text = _parse_pdf(RESUME_PATH)

    embedding = _load_cache(settings.embedding_model)
    if embedding is None:
        log.info("embedding_resume", chars=len(resume_text), model=settings.embedding_model)
        embedding = await _embed_text(resume_text, settings.embedding_model, settings.ollama_api_base)
        _save_cache(embedding, settings.embedding_model)
        log.info("resume_embedding_cached")

    return {
        **state,
        "resume_text": resume_text,
        "resume_embedding": embedding,
    }
