import json
from typing import Any

import redis

from app.core.config import get_settings


class DashboardCache:
    def __init__(self) -> None:
        settings = get_settings()
        self.client = redis.from_url(settings.redis_url, decode_responses=True) if settings.redis_url else None

    def get_json(self, key: str) -> dict[str, Any] | None:
        if not self.client:
            return None
        try:
            raw = self.client.get(key)
        except redis.RedisError:
            return None
        return json.loads(raw) if raw else None

    def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int = 3600) -> None:
        if not self.client:
            return
        try:
            self.client.setex(key, ttl_seconds, json.dumps(value, ensure_ascii=False))
        except redis.RedisError:
            return

    def delete(self, *keys: str) -> None:
        if not self.client or not keys:
            return
        try:
            self.client.delete(*keys)
        except redis.RedisError:
            return


def dashboard_cache_key(week_key: str) -> str:
    return f"dashboard:{week_key}:active"


def weeks_cache_key() -> str:
    return "dashboard:weeks"

