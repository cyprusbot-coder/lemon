# Конфигурация

Все настройки хранятся в `~/.lemon/config.yaml`. Файл создаётся автоматически при первом запуске `lemon setup`.

Изменить директорию данных: `export LEMON_HOME=/path/to/dir`

---

## Полный пример config.yaml

```yaml
# ~/.lemon/config.yaml

# ── Модель ─────────────────────────────────────────────────────────────────
model:
  provider: anthropic           # провайдер (см. docs/05-models.md)
  model: claude-sonnet-4-6      # название модели
  api_key: "sk-ant-..."         # API-ключ (или задайте через env)
  api_base: null                # для Ollama/LM Studio: http://localhost:11434/v1
  temperature: 0.7              # 0.0 (детерминированный) – 1.0 (творческий)
  max_tokens: 4096              # максимум токенов в ответе

# ── Telegram ───────────────────────────────────────────────────────────────
telegram:
  bot_token: "123456:ABCdef..."      # токен от @BotFather
  allowed_user_ids:                  # числовые Telegram user ID
    - 123456789
    - 987654321
  # MTProto API (для чтения каналов) — получить на my.telegram.org
  api_id: null
  api_hash: null
  # Заполняется автоматически после: lemon setup mtproto
  session_string: null

# ── Расписание ─────────────────────────────────────────────────────────────
scheduler:
  timezone: "Europe/Moscow"     # часовой пояс (IANA: Europe/Moscow, UTC, Asia/Novosibirsk...)
  digest_times:                 # время отправки дайджестов
    - "12:00"
    - "16:00"
    - "20:00"

# ── Источники новостей ─────────────────────────────────────────────────────
news:
  telegram_channels:            # Telegram-каналы (требует MTProto API)
    - "@bbcrussian"
    - "@rt_russian"
    - "https://t.me/channel_name"
  rss_feeds:                    # RSS/Atom ленты
    - "https://lenta.ru/rss/news"
    - "https://ria.ru/export/rss2/archive/index.xml"
    - "https://tass.ru/rss/v2.xml"
  max_items_per_source: 5       # максимум материалов с каждого источника
  summary_language: "ru"        # язык резюме (ru, en, ...)

# ── Скиллы ─────────────────────────────────────────────────────────────────
skills_hub_url: "https://raw.githubusercontent.com/cyprusbot-coder/lemon-skills-hub/main"

# ── Отладка ────────────────────────────────────────────────────────────────
debug: false
```

---

## Описание каждого параметра

### model

| Параметр | Тип | По умолчанию | Описание |
|----------|-----|-------------|---------|
| `provider` | string | `anthropic` | Провайдер модели. Полный список: [docs/05-models.md](05-models.md) |
| `model` | string | `claude-sonnet-4-6` | Название модели у провайдера |
| `api_key` | string | null | API-ключ. Лучше задавать через env `ANTHROPIC_API_KEY` и т.п. |
| `api_base` | string | null | Кастомный URL. Для Ollama: `http://localhost:11434/v1` |
| `temperature` | float | 0.7 | Детерминированность ответов. 0 = точный, 1 = креативный |
| `max_tokens` | int | 4096 | Лимит токенов ответа. Уменьшите до 2048 на слабом железе |

### telegram

| Параметр | Тип | Описание |
|----------|-----|---------|
| `bot_token` | string | Токен бота из @BotFather |
| `allowed_user_ids` | list[int] | Числовые Telegram user ID, кому разрешён доступ. Пустой список = доступ для всех (только для тестов) |
| `api_id` | int | MTProto api_id из my.telegram.org (для чтения каналов) |
| `api_hash` | string | MTProto api_hash из my.telegram.org |

### scheduler

| Параметр | Тип | По умолчанию | Описание |
|----------|-----|-------------|---------|
| `timezone` | string | `Europe/Moscow` | IANA часовой пояс. Примеры: `UTC`, `Europe/Moscow`, `Asia/Novosibirsk`, `Asia/Almaty` |
| `digest_times` | list[str] | `["12:00","16:00","20:00"]` | Время отправки дайджестов в формате `HH:MM` |

### news

| Параметр | Тип | По умолчанию | Описание |
|----------|-----|-------------|---------|
| `telegram_channels` | list[str] | `[]` | Telegram-каналы в формате `@username` или `https://t.me/...`. Требует MTProto API |
| `rss_feeds` | list[str] | `[]` | URL RSS/Atom лент |
| `max_items_per_source` | int | 5 | Максимум материалов с каждого источника за один сбор |
| `summary_language` | string | `ru` | Язык резюме и перевода |

---

## Примеры конфигурации

### Минимальный — только дайджест, DeepSeek (дёшево)

```yaml
model:
  provider: deepseek
  model: deepseek-chat
  api_key: "sk-..."

telegram:
  bot_token: "123456:ABCdef..."
  allowed_user_ids: [123456789]

news:
  rss_feeds:
    - "https://lenta.ru/rss/news"
    - "https://ria.ru/export/rss2/archive/index.xml"

scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["12:00", "16:00", "20:00"]
```

---

### Полный — Telegram каналы + RSS + Claude

```yaml
model:
  provider: anthropic
  model: claude-sonnet-4-6
  api_key: "sk-ant-..."

telegram:
  bot_token: "123456:ABCdef..."
  allowed_user_ids: [123456789]
  api_id: 1234567
  api_hash: "abcdef1234567890abcdef1234567890"

news:
  telegram_channels:
    - "@bbcrussian"
    - "@reuters_ru"
    - "@techcrunch_ru"
  rss_feeds:
    - "https://lenta.ru/rss/news"
    - "https://habr.com/ru/rss/news/page1/"
  max_items_per_source: 7

scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["08:00", "13:00", "19:00"]
```

---

### Локальный офлайн — Ollama на Pi 5

```yaml
model:
  provider: ollama
  model: qwen2.5:7b
  api_base: "http://localhost:11434/v1"

telegram:
  bot_token: "123456:ABCdef..."
  allowed_user_ids: [123456789]

news:
  rss_feeds:
    - "https://lenta.ru/rss/news"
  max_items_per_source: 3

scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["12:00", "20:00"]

debug: false
```

---

## Переменные окружения

API-ключи лучше хранить в переменных окружения, а не в `config.yaml` — особенно если конфиг синхронизируется или виден другим.

```bash
# Добавьте в ~/.bashrc или ~/.zshrc
export ANTHROPIC_API_KEY="sk-ant-..."
export OPENAI_API_KEY="sk-..."
export TELEGRAM_BOT_TOKEN="123456:ABC..."
```

LiteLLM автоматически подхватывает стандартные переменные окружения провайдеров.

---

## Популярные часовые пояса

| Регион | IANA |
|--------|------|
| Москва | `Europe/Moscow` |
| Санкт-Петербург | `Europe/Moscow` |
| Екатеринбург | `Asia/Yekaterinburg` |
| Новосибирск | `Asia/Novosibirsk` |
| Красноярск | `Asia/Krasnoyarsk` |
| Алматы | `Asia/Almaty` |
| Киев | `Europe/Kyiv` |
| UTC | `UTC` |

Полный список: `python3 -c "import pytz; print('\n'.join(pytz.all_timezones))"`
