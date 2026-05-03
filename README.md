# 🐱 Lemon Agent

```
  /\_/\
 ( o.o )   Персональный ИИ-агент с памятью и скиллами
  > ^ <
```

**Lemon** — агент на основе LLM, который живёт на вашем сервере или Raspberry Pi,
помнит всё между сессиями и доступен через Telegram 24/7.

- Собирает новости из Telegram-каналов и RSS
- Переводит на русский и присылает дайджест в 12:00 / 16:00 / 20:00
- Работает с 100+ моделями: Claude, GPT, DeepSeek, Gemini, Ollama и другими
- Легко расширяется скиллами

---

## Быстрая установка

### На Raspberry Pi (рекомендуется)

```bash
git clone https://github.com/cyprusbot-coder/lemon.git ~/lemon
bash ~/lemon/deploy/setup-pi.sh
source ~/.bashrc
lemon setup
sudo systemctl enable lemon && sudo systemctl start lemon
```

### На любом Linux / macOS

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/cyprusbot-coder/lemon/main/install.sh)
source ~/.bashrc
lemon setup
lemon daemon
```

### Из исходников (для разработчиков)

```bash
git clone https://github.com/cyprusbot-coder/lemon.git
cd lemon
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
lemon setup
```

---

## Настройка

Запустите интерактивный мастер настройки:

```bash
lemon setup
```

Мастер по шагам спросит:
1. **Модель** — выберите провайдера и вставьте API-ключ
2. **Telegram бот** — токен от [@BotFather](https://t.me/BotFather) + ваш user ID (узнать у [@userinfobot](https://t.me/userinfobot))
3. **Источники новостей** — Telegram-каналы, RSS-ленты, время дайджестов
4. **MTProto** (опционально) — для чтения Telegram-каналов: `lemon setup mtproto`

Настройки сохраняются в `~/.lemon/config.yaml`. Шаблон: [`config.yaml.example`](config.yaml.example).

---

## Поддерживаемые модели

| Провайдер | Модель | Примечание |
|-----------|--------|-----------|
| **Anthropic** | `claude-sonnet-4-6` | Лучшее качество |
| **DeepSeek** | `deepseek-chat` | Лучшая цена/качество |
| **OpenAI** | `gpt-4o` | Популярная альтернатива |
| **Google** | `gemini-2.0-flash` | Быстрый и дешёвый |
| **Ollama** | `qwen2.5:7b`, `llama3.2` | Локально, без интернета |
| **OpenRouter** | любая | Агрегатор 200+ моделей |

Полный список: [docs/05-models.md](docs/05-models.md)

---

## Команды

```bash
lemon                      # интерактивный чат
lemon daemon               # демон: Telegram бот + планировщик
lemon digest               # показать дайджест прямо сейчас
lemon digest --send        # дайджест + отправить в Telegram
lemon setup                # первичная настройка (все шаги)
lemon setup model          # сменить модель/ключ
lemon setup telegram       # настроить Telegram бот
lemon setup news           # источники новостей и расписание
lemon setup mtproto        # авторизация Telegram MTProto (для каналов)
lemon model                # быстро сменить модель
lemon skills list          # список загруженных скиллов
lemon skills install <имя> # установить скилл из Hub
lemon memory show          # показать память
lemon memory clear         # очистить краткосрочную память
lemon doctor               # проверка состояния
```

---

## Как работает дайджест

1. В 12:00 / 16:00 / 20:00 Lemon собирает новости из всех источников
2. Каждый материал переводится на русский и резюмируется через LLM
3. В Telegram приходит карточка с анонсом на русском и двумя кнопками:
   - **📖 Читать полностью** — разворачивает полный перевод прямо в чате
   - **🔗 Оригинал** — ссылка на источник

---

## Структура проекта

```
lemon/
├── lemon/                  # Python-пакет
│   ├── agent.py            # ядро агента
│   ├── config.py           # конфигурация (Pydantic)
│   ├── memory.py           # постоянная память (SQLite)
│   ├── scheduler.py        # планировщик (APScheduler)
│   ├── main.py             # CLI (Click)
│   ├── models/             # LiteLLM адаптер (100+ провайдеров)
│   ├── interfaces/         # Telegram бот
│   └── skills/             # встроенные скиллы
│       └── builtin/
│           └── news_digest/ # скилл новостного дайджеста
├── deploy/
│   ├── setup-pi.sh         # скрипт установки на Raspberry Pi
│   └── lemon.service       # systemd-сервис (шаблон)
├── docs/                   # документация
├── config.yaml.example     # шаблон конфигурации
├── install.sh              # однострочный установщик
├── Dockerfile
└── docker-compose.yml
```

---

## Требования

| | Минимум | Рекомендуется |
|--|---------|---------------|
| Python | 3.10 | 3.12 |
| ОЗУ | 256 МБ | 512 МБ+ |
| ОС | Linux, macOS | Linux / Raspberry Pi OS |

---

## Документация

| | |
|--|--|
| [Обзор и архитектура](docs/01-overview.md) | Как устроен Lemon |
| [Установка](docs/02-installation.md) | Все способы установки |
| [Raspberry Pi](docs/03-raspberry-pi.md) | Деплой на Pi, systemd |
| [Конфигурация](docs/04-configuration.md) | Все параметры config.yaml |
| [Модели](docs/05-models.md) | Облачные и локальные провайдеры |
| [Telegram](docs/06-telegram.md) | Бот и MTProto для каналов |
| [Дайджест](docs/07-news-digest.md) | Новостной скилл |
| [Скиллы](docs/08-skills.md) | Создание своих скиллов |
| [Разработка](docs/09-development.md) | Для контрибьюторов |

---

## Лицензия

MIT
