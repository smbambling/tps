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
    evidence_per_host_concurrency: int = 2  # endoflife.date drops bursts of connections
    evidence_retries: int = 1  # for dropped connections only, never HTTP errors
    # D-85: distro reads stop while Docker Hub's remaining requests are at or under this
    # count, kept for tag lists and version reads.
    evidence_dockerhub_reserve: int = 40
    # D-89: NVD's CVE pages (2,000 CVEs each) are large and slow to serve.
    nvd_timeout_seconds: float = 90.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
