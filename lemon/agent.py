"""Core agent runtime.

Loop:
  1. Build system prompt (memory + active skills)
  2. Send messages to model
  3. If model calls tools → execute → append results → loop
  4. After ~5 tool calls or task end → reflect (write skill if pattern found)
  5. Save session to memory
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from rich.console import Console

from .config import Config
from .memory import (
    append_short_term,
    get_short_term,
    get_user_profile,
    init_db,
    log_message,
    search_sessions,
)
from .models.adapter import ModelAdapter

console = Console()

REFLECTION_EVERY_N_TOOLS = 5

SYSTEM_PROMPT_TEMPLATE = """Ты — Lemon 🐱, умный ИИ-агент с постоянной памятью и навыками.
Ты работаешь автономно, учишься на задачах и становишься лучше со временем.

## Память (краткосрочная)
{short_term}

## Профиль пользователя
{user_profile}

## Доступные скиллы
{skills_list}

## Правила
- Всегда отвечай на том языке, на котором тебя спросили (по умолчанию — русский).
- Если задача повторяется — используй существующий скилл.
- После выполнения задачи кратко резюмируй результат.
- Сохраняй важную информацию о задаче в память.
"""


class Agent:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.model = ModelAdapter(config.model)
        self.session_id = str(uuid.uuid4())
        self._tool_call_count = 0
        self._skills: dict[str, Any] = {}
        init_db()

    def register_skills(self, skills: dict[str, Any]) -> None:
        self._skills = skills

    def _system_prompt(self) -> str:
        skills_list = "\n".join(
            f"- **{name}**: {meta.get('description', '')}"
            for name, meta in self._skills.items()
        ) or "Скиллы не загружены."

        return SYSTEM_PROMPT_TEMPLATE.format(
            short_term=get_short_term() or "пусто",
            user_profile=get_user_profile() or "пусто",
            skills_list=skills_list,
        )

    def _tools_schema(self) -> list[dict]:
        """Build tool definitions from registered skills."""
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "save_to_memory",
                    "description": "Сохранить важную информацию в краткосрочную память агента",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "Текст для сохранения"}
                        },
                        "required": ["text"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_memory",
                    "description": "Поиск в истории сессий по ключевым словам",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Поисковый запрос"}
                        },
                        "required": ["query"],
                    },
                },
            },
        ]

        for name, meta in self._skills.items():
            if "tool_schema" in meta:
                tools.append(meta["tool_schema"])

        return tools

    async def _execute_tool(self, name: str, arguments: dict) -> str:
        self._tool_call_count += 1

        if name == "save_to_memory":
            append_short_term(arguments.get("text", ""))
            return "Сохранено в память."

        if name == "search_memory":
            results = search_sessions(arguments.get("query", ""), limit=5)
            if not results:
                return "Ничего не найдено."
            return "\n".join(f"[{r['role']}] {r['content'][:200]}" for r in results)

        if name in self._skills:
            skill = self._skills[name]
            handler = skill.get("handler")
            if handler:
                try:
                    result = await handler(arguments, self.config)
                    return str(result)
                except Exception as e:
                    return f"Ошибка скилла {name}: {e}"

        return f"Инструмент '{name}' не найден."

    async def _reflect(self, messages: list[dict]) -> None:
        """After N tool calls, ask the model to reflect and optionally create a skill."""
        if self._tool_call_count < REFLECTION_EVERY_N_TOOLS:
            return

        self._tool_call_count = 0
        reflection_messages = messages + [
            {
                "role": "user",
                "content": (
                    "Коротко: что ты только что сделал, сработало ли, "
                    "и стоит ли из этого сделать переиспользуемый скилл? "
                    "Ответь в 2-3 предложениях."
                ),
            }
        ]
        try:
            resp = await self.model.chat(reflection_messages)
            reflection = resp.choices[0].message.content or ""
            if reflection:
                append_short_term(f"[Рефлексия] {reflection}")
                if self.config.debug:
                    console.print(f"[dim]Рефлексия: {reflection}[/dim]")
        except Exception:
            pass

    async def run(self, user_input: str) -> str:
        messages: list[dict] = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": user_input},
        ]

        log_message(self.session_id, "user", user_input)

        tools = self._tools_schema()
        max_iterations = 10
        final_response = ""

        for _ in range(max_iterations):
            response = await self.model.chat(messages, tools=tools)
            msg = response.choices[0].message

            if msg.tool_calls:
                messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in msg.tool_calls
                ]})

                for tc in msg.tool_calls:
                    args = json.loads(tc.function.arguments or "{}")
                    result = await self._execute_tool(tc.function.name, args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })

                await self._reflect(messages)

            else:
                final_response = msg.content or ""
                break

        log_message(self.session_id, "assistant", final_response)
        append_short_term(f"[{time.strftime('%H:%M')}] {user_input[:100]} → {final_response[:200]}")
        return final_response

    async def run_stream(self, user_input: str):
        """Yield response tokens one by one (for CLI streaming output)."""
        messages = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": user_input},
        ]
        log_message(self.session_id, "user", user_input)

        full = []
        async for token in self.model.stream_chat(messages):
            full.append(token)
            yield token

        final = "".join(full)
        log_message(self.session_id, "assistant", final)
        append_short_term(f"[{time.strftime('%H:%M')}] {user_input[:100]}")
