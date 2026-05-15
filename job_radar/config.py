import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LinkedIn
    linkedin_email: str = ""
    linkedin_password: str = ""
    linkedin_li_at: str = ""          # session cookie — preferred over credentials
    linkedin_search_keywords: str = "software engineer"
    linkedin_location: str = "Remote"

    # API keys — at least one embedding provider is required
    # Option A (recommended): Voyage AI — voyage.ai, 50M free tokens/month
    voyage_api_key: str = ""
    # Option B: OpenAI — text-embedding-3-small is cheap and reliable
    openai_api_key: str = ""
    # Option C: Gemini (low free-tier limits)
    gemini_api_key: str = ""
    anthropic_api_key: str = ""

    # Free LLM options for job filtering
    groq_api_key: str = ""                                          # free at console.groq.com
    ollama_api_base: str = "http://host.docker.internal:11434"      # local Ollama on host Mac

    # Embedding model (LiteLLM format).
    # ollama/nomic-embed-text  →  local Ollama (recommended, free, no rate limits)
    # voyage/voyage-3          →  needs VOYAGE_API_KEY (3 RPM / 10K TPM free tier)
    # text-embedding-3-small   →  needs OPENAI_API_KEY
    embedding_model: str = "ollama/nomic-embed-text"

    # Matching
    score_threshold: float = 0.70
    max_jobs_per_run: int = 20

    # LLM filter model (reads job_criteria.json and approves/rejects each JD)
    # e.g. "anthropic/claude-haiku-4-5" or "gemini/gemini-1.5-flash"
    # Leave empty to disable LLM filtering (score-only mode)
    filter_model: str = ""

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

    def configure_litellm(self) -> None:
        """Push API keys into os.environ so LiteLLM can find them."""
        key_map = {
            "VOYAGE_API_KEY": self.voyage_api_key,
            "OPENAI_API_KEY": self.openai_api_key,
            "GEMINI_API_KEY": self.gemini_api_key,
            "ANTHROPIC_API_KEY": self.anthropic_api_key,
            "GROQ_API_KEY": self.groq_api_key,
            "OLLAMA_API_BASE": self.ollama_api_base,
        }
        for env_var, value in key_map.items():
            if value:
                os.environ.setdefault(env_var, value)

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        return self.redis_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
