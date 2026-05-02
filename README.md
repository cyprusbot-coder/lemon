# 🐱 Lemon Agent

```
  /\_/\
 ( o.o )   Персональный ИИ-агент с памятью и скиллами
  > ^ <
```

**Lemon** — самообучающийся агент, который живёт на вашем компьютере или Raspberry Pi,
помнит всё между сессиями и доступен через Telegram в любое время.

---

## Быстрый старт

```bash
# Установка
curl -fsSL https://your-domain.com/install.sh | sh

# Настройка (интерактивный мастер)
lemon setup

# Запуск
lemon
```

---

## Возможности

| Функция | Описание |
|---------|---------|
| 🧠 **Постоянная память** | Помнит контекст между сессиями (SQLite) |
| 📰 **Новостной дайджест** | Telegram-каналы + RSS → перевод → резюме → 12/16/20 |
| 🤖 **100+ моделей** | Claude, GPT, Gemini, DeepSeek, Ollama и другие |
| 📱 **Telegram бот** | Пишите с телефона, получайте ответы |
| ⏰ **Планировщик** | Задачи по расписанию без настройки cron |
| 🎯 **Скиллы** | Переиспользуемые процедуры, устанавливаются из Hub |

---

## Поддерживаемые модели

| Провайдер | Пример | Описание |
|-----------|--------|---------|
| **Anthropic** | `claude-sonnet-4-6` | Рекомендуется для продакшна |
| **OpenAI** | `gpt-4o` | Альтернатива |
| **DeepSeek** | `deepseek-chat` | Лучшая цена/качество |
| **Google** | `gemini-2.0-flash` | Быстрый и дешёвый |
| **Ollama** | `qwen2.5:7b` | Локально, без интернета |
| **LM Studio** | любая | Локально на Mac/Windows |

---

## Команды

```bash
lemon                    # интерактивный чат
lemon daemon             # демон: Telegram бот + планировщик
lemon digest             # дайджест прямо сейчас
lemon digest --send      # дайджест + отправить в Telegram
lemon setup              # первичная настройка
lemon setup telegram     # только Telegram
lemon setup news         # только источники новостей
lemon model              # сменить модель
lemon skills list        # список скиллов
lemon skills install <n> # установить скилл из Hub
lemon skills browse      # все скиллы в Hub
lemon memory show        # показать память
lemon memory clear       # очистить краткосрочную память
lemon doctor             # проверка состояния
lemon update             # обновить Lemon
```

---

## Деплой на Raspberry Pi

```bash
# На Pi
bash <(curl -fsSL https://your-domain.com/deploy/setup-pi.sh)
lemon setup
sudo systemctl enable lemon && sudo systemctl start lemon
```

Подробно: [docs/03-raspberry-pi.md](docs/03-raspberry-pi.md)

---

## Структура проекта

```
lemon/
├── lemon/              # Python-пакет
│   ├── agent.py        # ядро агента
│   ├── config.py       # конфигурация
│   ├── memory.py       # SQLite память
│   ├── scheduler.py    # планировщик
│   ├── main.py         # CLI
│   ├── models/         # LiteLLM адаптер
│   ├── interfaces/     # Telegram и др.
│   └── skills/         # встроенные скиллы
├── skills-hub/         # хаб скиллов
├── docs/               # документация
├── deploy/             # файлы деплоя (Pi, Docker)
├── Dockerfile
├── docker-compose.yml
└── install.sh
```

---

## Документация

| Документ | |
|----------|--|
| [Обзор проекта](docs/01-overview.md) | Архитектура, как устроен Lemon |
| [Установка](docs/02-installation.md) | pip, curl, Docker, из исходников |
| [Raspberry Pi](docs/03-raspberry-pi.md) | Деплой на Pi, systemd, советы |
| [Конфигурация](docs/04-configuration.md) | Все параметры config.yaml |
| [Модели](docs/05-models.md) | Облачные и локальные провайдеры |
| [Telegram](docs/06-telegram.md) | Бот и MTProto для каналов |
| [Дайджест](docs/07-news-digest.md) | Новостной скилл, источники |
| [Скиллы](docs/08-skills.md) | Создание и публикация скиллов |
| [Разработка](docs/09-development.md) | Для контрибьюторов |

---

## Лицензия

MIT © 2026
