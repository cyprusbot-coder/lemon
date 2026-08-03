"""Configuration management — stored in ~/.lemon/config.yaml"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


LEMON_DIR = Path(os.environ.get("LEMON_HOME", Path.home() / ".lemon"))


class ModelConfig(BaseModel):
    provider: str = "anthropic"
    model: str = "claude-sonnet-4-6"
    api_key: str | None = None
    api_base: str | None = None  # for Ollama / custom OpenAI-compatible endpoints
    temperature: float = 0.7
    max_tokens: int = 4096


class TelegramConfig(BaseModel):
    bot_token: str | None = None
    allowed_user_ids: list[int] = Field(default_factory=list)
    # Telethon (MTProto) for reading channels
    api_id: int | None = None
    api_hash: str | None = None
    session_string: str | None = None  # saved after first auth


class SchedulerConfig(BaseModel):
    timezone: str = "Europe/Moscow"
    digest_times: list[str] = ["12:00", "16:00", "20:00"]
    analytics_day: str = "sun"   # day of week: mon|tue|wed|thu|fri|sat|sun
    analytics_time: str = "10:00"  # time of weekly analytics report


class NewsConfig(BaseModel):
    telegram_channels: list[str] = Field(default_factory=list)
    rss_feeds: list[str] = Field(default_factory=list)
    max_items_per_source: int = 5
    summary_language: str = "ru"


class Config(BaseModel):
    model: ModelConfig = Field(default_factory=ModelConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    news: NewsConfig = Field(default_factory=NewsConfig)
    skills_hub_url: str = "https://raw.githubusercontent.com/cyprusbot-coder/lemon-skills-hub/main"
    debug: bool = False

    @classmethod
    def load(cls) -> "Config":
        path = LEMON_DIR / "config.yaml"
        if path.exists():
            with open(path) as f:
                data = yaml.safe_load(f) or {}
            return cls.model_validate(data)
        return cls()

    def save(self) -> None:
        LEMON_DIR.mkdir(parents=True, exist_ok=True)
        path = LEMON_DIR / "config.yaml"
        with open(path, "w") as f:
            yaml.dump(self.model_dump(exclude_none=True), f, allow_unicode=True)

    def get(self, key: str, default: Any = None) -> Any:
        parts = key.split(".")
        obj: Any = self
        for part in parts:
            if hasattr(obj, part):
                obj = getattr(obj, part)
            elif isinstance(obj, dict):
                obj = obj.get(part, default)
            else:
                return default
        return obj
