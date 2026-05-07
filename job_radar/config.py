from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LinkedIn
    linkedin_email: str = ""
    linkedin_password: str = ""
    linkedin_search_keywords: str = "software engineer"
    linkedin_location: str = "Remote"

    # LLM / embeddings
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # Embedding model (LiteLLM format)
    embedding_model: str = "gemini/text-embedding-004"

    # Matching
    score_threshold: float = 0.70
    max_jobs_per_run: int = 20

    # Scheduler
    scrape_interval_hours: int = 6

    # Infrastructure
    database_url: str = "postgresql+asyncpg://job_radar:job_radar_dev@localhost:5432/job_radar"
    redis_url: str = "redis://localhost:6379/0"

    # App
    log_level: str = "INFO"

    @property
    def search_keywords_list(self) -> list[str]:
        return [k.strip() for k in self.linkedin_search_keywords.split(",") if k.strip()]

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        return self.redis_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
