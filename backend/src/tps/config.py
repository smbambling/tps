from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    database_url: str = "postgresql+psycopg://tps:tps@db:5432/tps"

    # Evidence providers (all optional; O-3: configured by env vars).
    github_token: str | None = None
    gitlab_url: str = "https://gitlab.com"
    gitlab_token: str | None = None
    evidence_timeout_seconds: float = 20.0
    evidence_concurrency: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
