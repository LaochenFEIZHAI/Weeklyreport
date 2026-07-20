from functools import lru_cache
from typing import Any

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "weeklyreport-backend"
    environment: str = "local"
    database_url: str | None = None
    postgres_user: str = "weeklyreport"
    postgres_password: str = "weeklyreport"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "weeklyreport"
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

    @property
    def sqlalchemy_url(self) -> URL:
        if self.database_url:
            return make_url(self.database_url)
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
