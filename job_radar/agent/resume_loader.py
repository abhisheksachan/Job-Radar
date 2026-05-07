import os
import pdfplumber
import litellm
from job_radar.agent.state import JobSearchState
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)

RESUME_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "resume.pdf")


def _parse_pdf(path: str) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages).strip()


async def _embed_text(text: str, model: str) -> list[float]:
    response = await litellm.aembedding(model=model, input=[text])
    return response.data[0]["embedding"]


async def resume_loader_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()

    if not os.path.exists(RESUME_PATH):
        raise FileNotFoundError(
            f"resume.pdf not found at {RESUME_PATH}. "
            "Drop your resume as resume.pdf in the project root."
        )

    log.info("parsing_resume", path=RESUME_PATH)
    resume_text = _parse_pdf(RESUME_PATH)

    log.info("embedding_resume", chars=len(resume_text), model=settings.embedding_model)
    embedding = await _embed_text(resume_text, settings.embedding_model)

    return {
        **state,
        "resume_text": resume_text,
        "resume_embedding": embedding,
    }
