# Руководство разработчика

---

## Локальная разработка

```bash
git clone https://github.com/cyprusbot-coder/lemon.git
cd lemon
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Проверить установку
lemon doctor
```

---

## Структура кода

```
lemon/
├── lemon/
│   ├── __init__.py           # версия
│   ├── agent.py              # ядро: цикл tool-use и рефлексия
│   ├── config.py             # Pydantic-модели конфигурации
│   ├── memory.py             # SQLite: память, история, KV
│   ├── scheduler.py          # APScheduler: cron-задачи
│   ├── main.py               # Click CLI: все команды
│   ├── models/
│   │   └── adapter.py        # LiteLLM обёртка
│   ├── interfaces/
│   │   └── telegram_bot.py   # python-telegram-bot v21
│   └── skills/
│       ├── manager.py        # загрузка, установка, хаб
│       └── builtin/
│           └── news_digest/
│               ├── manifest.yaml
│               ├── skill.py
│               └── SKILL.md
```

---

## Цикл агента (agent.py)

```
User input
    │
    ▼
Build messages:
  [system: prompt + memory + skills]
  [user: input]
    │
    ▼
model.chat(messages, tools) ──► response
    │
    ├─ tool_calls? ──► execute_tool() ──► append result ──► loop
    │
    └─ no tool_calls ──► final_response
    │
    ▼
reflect() — если _tool_call_count >= 5
    │
    ▼
log_message() + append_short_term()
```

### Добавить новый встроенный инструмент

В `agent.py`, метод `_tools_schema()`:

```python
tools.append({
    "type": "function",
    "function": {
        "name": "my_new_tool",
        "description": "Описание для LLM",
        "parameters": {
            "type": "object",
            "properties": {
                "param": {"type": "string"}
            },
            "required": ["param"],
        },
    },
})
```

В `_execute_tool()`:

```python
if name == "my_new_tool":
    result = do_something(arguments.get("param"))
    return str(result)
```

---

## Конфигурация (config.py)

Конфиг — это Pydantic-модели. Добавить новый раздел:

```python
class MyFeatureConfig(BaseModel):
    enabled: bool = False
    some_param: str = "default"

class Config(BaseModel):
    ...
    my_feature: MyFeatureConfig = Field(default_factory=MyFeatureConfig)
```

После добавления параметра он автоматически подхватывается из `config.yaml`:

```yaml
my_feature:
  enabled: true
  some_param: "value"
```

---

## Память (memory.py)

### Схема базы данных

```sql
-- Ключ-значение для системных данных
CREATE TABLE memory (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- FTS5 для поиска по истории сессий
CREATE VIRTUAL TABLE sessions USING fts5(
    session_id,
    role,
    content,
    created_at UNINDEXED
);

-- Произвольный KV для скиллов
CREATE TABLE kv (
    namespace  TEXT NOT NULL,
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,  -- JSON
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (namespace, key)
);
```

### Работа с памятью из кода

```python
from lemon.memory import (
    get_short_term, set_short_term, append_short_term,
    get_user_profile, set_user_profile,
    log_message, search_sessions,
    kv_get, kv_set, kv_list,
)

# Краткосрочная память
append_short_term("Пользователь предпочитает краткие ответы.")

# Профиль
set_user_profile("Имя: Григорий. Часовой пояс: Москва.")

# Поиск по истории
results = search_sessions("новости OpenAI", limit=5)

# KV для скиллов
kv_set("my_skill", "last_digest_at", "2026-05-01T12:00:00")
last = kv_get("my_skill", "last_digest_at")
```

---

## Добавить новый интерфейс

Пример: Discord интерфейс.

Создайте `lemon/interfaces/discord_bot.py`:

```python
"""Discord interface for Lemon Agent."""
import discord
from ..agent import Agent
from ..config import Config


class DiscordInterface:
    def __init__(self, config: Config, agent: Agent) -> None:
        self.config = config
        self.agent = agent
        intents = discord.Intents.default()
        intents.message_content = True
        self.client = discord.Client(intents=intents)
        self.client.event(self.on_message)

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        response = await self.agent.run(message.content)
        await message.channel.send(response)

    async def run(self) -> None:
        await self.client.start(self.config.discord.bot_token)
```

Добавьте `DiscordConfig` в `config.py` и подключите в `main.py → daemon`.

---

## Тесты

```bash
# Запустить все тесты
pytest tests/

# С покрытием
pytest --cov=lemon tests/

# Только быстрые (без внешних запросов)
pytest tests/ -m "not integration"
```

### Структура тестов

```
tests/
├── test_agent.py
├── test_memory.py
├── test_config.py
├── test_skills_manager.py
└── test_news_digest.py
```

### Пример теста

```python
# tests/test_memory.py
import pytest
from lemon.memory import init_db, set_short_term, get_short_term

def test_short_term_memory(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMON_HOME", str(tmp_path))
    # перезагрузить модуль с новым путём
    import importlib
    import lemon.memory as mem
    importlib.reload(mem)
    
    mem.init_db()
    mem.set_short_term("тест")
    assert mem.get_short_term() == "тест"
    
    mem.set_short_term("x" * 3000)
    assert len(mem.get_short_term()) <= 2000
```

---

## Сборка и публикация

### Сборка пакета

```bash
pip install build twine
python -m build
# создаст dist/lemon_agent-0.1.0.tar.gz и .whl
```

### Публикация на PyPI

```bash
twine upload dist/*
# потребует логин/API-ключ от pypi.org
```

### Сборка Docker-образа

```bash
docker build -t lemon-agent:0.1.0 .
docker tag lemon-agent:0.1.0 lemon-agent:latest
```

---

## Переменные окружения для разработки

```bash
LEMON_HOME=/tmp/lemon-dev    # изолированная директория для тестов
LEMON_DEBUG=1                # подробные логи
```

---

## Зависимости

| Пакет | Версия | Для чего |
|-------|--------|---------|
| litellm | ≥1.40 | Универсальный адаптер LLM |
| click | ≥8.1 | CLI |
| rich | ≥13 | Красивый вывод в терминале |
| pydantic | ≥2.0 | Модели конфигурации |
| pyyaml | ≥6.0 | Парсинг config.yaml |
| apscheduler | ≥3.10 | Планировщик задач |
| python-telegram-bot | ≥21 | Telegram Bot API |
| telethon | ≥1.36 | Telegram MTProto (чтение каналов) |
| feedparser | ≥6.0 | Парсинг RSS/Atom |
| httpx | ≥0.27 | Async HTTP-клиент |
| beautifulsoup4 | ≥4.12 | Парсинг HTML |
| aiosqlite | ≥0.20 | Async SQLite |
| pytz | ≥2024 | Часовые пояса |
| python-dotenv | ≥1.0 | Загрузка .env файлов |

---

## Принятые решения

### Почему SQLite, а не Redis/PostgreSQL?
Цель — нулевые зависимости от внешних сервисов. SQLite работает везде, не требует отдельного процесса, данные — обычный файл, который легко бэкапить.

### Почему LiteLLM, а не прямые SDK?
Каждый провайдер — отдельный SDK с разным API. LiteLLM даёт единый интерфейс. Смена модели — одна строка в конфиге, без правки кода.

### Почему APScheduler, а не системный cron?
Cron — внешняя зависимость, требует прав. APScheduler — Python-библиотека, встроена в процесс, расписание управляется через `lemon`, данные хранятся в БД.

### Почему markdown-скиллы, а не только Python?
`SKILL.md` — человекочитаемая документация, которую видит и агент (в системном промпте) и пользователь. Агент понимает скилл по описанию и вызывает его как инструмент.
