"""LiteLLM adapter — uniform interface to 100+ model providers.

Supported out of the box:
  anthropic  → claude-sonnet-4-6, claude-opus-4-8, ...
  openai     → gpt-4o, gpt-4.1, ...
  ollama     → ollama/qwen2.5-coder:32b, ollama/llama3.1:8b, ...
  openrouter → openrouter/...
  gemini     → gemini/gemini-2.0-flash, ...
  deepseek   → deepseek/deepseek-chat, ...
  mistral    → mistral/mistral-large-latest, ...
  custom     → any OpenAI-compatible endpoint via api_base
"""
from __future__ import annotations

import os
from typing import Any, AsyncIterator

import litellm
from litellm import acompletion

from ..config import ModelConfig

litellm.drop_params = True  # ignore unsupported params per provider


class ModelAdapter:
    def __init__(self, cfg: ModelConfig) -> None:
        self.cfg = cfg
        if cfg.api_key:
            os.environ[f"{cfg.provider.upper()}_API_KEY"] = cfg.api_key

    def _build_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self._resolve_model(),
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_tokens,
        }
        if self.cfg.api_base:
            kwargs["api_base"] = self.cfg.api_base
        if self.cfg.api_key:
            kwargs["api_key"] = self.cfg.api_key
        return kwargs

    def _resolve_model(self) -> str:
        model = self.cfg.model
        provider = self.cfg.provider.lower()

        # Ollama / LM Studio: prefix with "ollama/" or "openai/" if not already prefixed
        if provider == "ollama" and not model.startswith("ollama/"):
            return f"ollama/{model}"
        if provider in ("lmstudio", "lm_studio") and not model.startswith("openai/"):
            return f"openai/{model}"
        # openrouter, gemini, deepseek, mistral etc. — prefix if missing
        if provider not in ("anthropic", "openai", "azure") and "/" not in model:
            return f"{provider}/{model}"
        return model

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        stream: bool = False,
    ) -> Any:
        kwargs = self._build_kwargs()
        kwargs["messages"] = messages
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if stream:
            kwargs["stream"] = True
        return await acompletion(**kwargs)

    async def stream_chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> AsyncIterator[str]:
        kwargs = self._build_kwargs()
        kwargs["messages"] = messages
        kwargs["stream"] = True
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        response = await acompletion(**kwargs)
        async for chunk in response:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content

    @staticmethod
    def list_popular_models() -> list[dict]:
        return [
            {"provider": "anthropic", "model": "claude-sonnet-4-6", "note": "Рекомендуется"},
            {"provider": "anthropic", "model": "claude-opus-4-8", "note": "Максимальные возможности"},
            {"provider": "openai", "model": "gpt-4o", "note": "GPT от OpenAI"},
            {"provider": "deepseek", "model": "deepseek-chat", "note": "Экономичный"},
            {"provider": "gemini", "model": "gemini-2.0-flash", "note": "Google, быстрый"},
            {"provider": "mistral", "model": "mistral-large-latest", "note": "Mistral AI"},
            {"provider": "openrouter", "model": "openrouter/auto", "note": "Авто-роутинг"},
            {"provider": "ollama", "model": "qwen2.5-coder:32b", "note": "Локально (нужен GPU)"},
            {"provider": "ollama", "model": "llama3.1:8b", "note": "Локально, лёгкая"},
            {"provider": "lmstudio", "model": "local-model", "note": "LM Studio (localhost)"},
        ]
