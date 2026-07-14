from functools import lru_cache
from typing import Any

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "weeklyreport-backend"
    environment: str = "local"
    database_url: str = "postgresql+psycopg://weeklyreport:weeklyreport@localhost:5432/weeklyreport"
    redis_url: str | None = "redis://localhost:6379/0"
    frontend_origin: str = "http://localhost:5173"

    jwt_secret: str = Field(default="change-me-before-production", min_length=12)
    jwt_expire_minutes: int = 720
    session_cookie_name: str = "weeklyreport_session"
    session_cookie_secure: bool = False

    llm_base_url: AnyHttpUrl | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_confidence_threshold: float = 0.75
    llm_timeout_seconds: float = 20

    admin_username: str = "admin"
    admin_password: str = "change-me"

    upload_dir: str = "./storage/uploads"
    upload_chunk_size: int = 1024 * 1024
    max_upload_size: int = 100 * 1024 * 1024
    upload_session_ttl_hours: int = 24

    @field_validator("redis_url", "llm_base_url", "llm_api_key", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
