from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://topicmesh:topicmesh@127.0.0.1:5433/topicmesh"
    anthropic_api_key: SecretStr | None = None

    ingest_request_interval_seconds: float = 0.25
    ingest_concurrency: int = 4
    chunk_max_tokens: int = 400
    chunk_min_tokens: int = 60
    chunk_overlap_tokens: int = 40


@lru_cache
def get_settings() -> Settings:
    return Settings()
