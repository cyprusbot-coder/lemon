# Установка Lemon Agent

## Требования

| Компонент | Минимум | Рекомендуется |
|-----------|---------|---------------|
| Python | 3.10 | 3.12 |
| ОЗУ | 256 МБ | 512 МБ+ |
| Диск | 300 МБ | 1 ГБ+ |
| ОС | Linux, macOS, Windows (WSL2) | Linux |

---

## Способ 1: pip (рекомендуется)

```bash
pip install lemon-agent
lemon setup
lemon
```

Если команда `lemon` не найдена после установки:

```bash
# Найти директорию pip-скриптов
python3 -m site --user-base

# Добавить в PATH (добавьте в ~/.bashrc или ~/.zshrc)
export PATH="$HOME/.local/bin:$PATH"
source ~/.bashrc
```

---

## Способ 2: curl-установщик (один файл)

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/cyprusbot-coder/lemon/main/install.sh)
```

Установщик:
1. Проверяет Python 3.10+
2. Устанавливает `lemon-agent` через pip
3. Создаёт `~/.lemon/` с нужными папками
4. Выводит что делать дальше

---

## Способ 3: из исходников (для разработчиков)

```bash
git clone https://github.com/cyprusbot-coder/lemon.git
cd lemon
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
lemon doctor
```

---

## Способ 4: Docker

```bash
# Из docker-compose (рекомендуется для Pi)
docker-compose up -d

# Или запуск вручную
docker run -d \
  -v lemon_data:/data \
  -e ANTHROPIC_API_KEY=your-key \
  -e TELEGRAM_BOT_TOKEN=your-token \
  --name lemon \
  --restart unless-stopped \
  lemon-agent:latest
```

---

## Первичная настройка

После установки запустите интерактивный мастер:

```bash
lemon setup
```

Мастер спросит:
1. **Провайдер и модель** — выберите из списка или введите вручную
2. **API-ключ** — для облачных провайдеров (Anthropic, OpenAI и т.д.)
3. **Telegram** — токен бота и ваш user ID
4. **Источники новостей** — Telegram-каналы и RSS-ленты
5. **Расписание** — время отправки дайджестов

Настройки сохраняются в `~/.lemon/config.yaml`. Их можно редактировать вручную.

---

## Проверка установки

```bash
lemon doctor
```

Пример вывода:

```
  ✓  Конфиг: /Users/you/.lemon/config.yaml
  ✓  База памяти: /Users/you/.lemon/memory.db
  ✓  Директория скиллов: /Users/you/.lemon/skills
  ✓  Модель: anthropic/claude-sonnet-4-6
  ✓  Telegram бот: настроен

Всё готово к работе! 🐱
```

---

## Обновление

```bash
lemon update
# или
pip install --upgrade lemon-agent
```

---

## Удаление

```bash
pip uninstall lemon-agent
rm -rf ~/.lemon          # удалить все данные (память, скиллы, конфиг)
```

> **Осторожно:** `rm -rf ~/.lemon` удалит всю память и скиллы без возможности восстановления.

---

## Переменные окружения

Все настройки можно задавать через переменные окружения — они перекрывают значения из `config.yaml`:

| Переменная | Что задаёт |
|------------|-----------|
| `LEMON_HOME` | Путь к директории данных (по умолчанию `~/.lemon`) |
| `ANTHROPIC_API_KEY` | API-ключ Anthropic |
| `OPENAI_API_KEY` | API-ключ OpenAI |
| `TELEGRAM_BOT_TOKEN` | Токен Telegram бота |

Пример `.env` файла в корне проекта (для docker-compose):

```env
ANTHROPIC_API_KEY=sk-ant-...
TELEGRAM_BOT_TOKEN=123456:ABC...
```

---

## Устранение типичных ошибок

### `command not found: lemon`
Команда не в PATH. Решение выше в секции pip.

### `Provider error: invalid key`
В API-ключе лишний пробел. Запустите `lemon model`, вставьте ключ заново.

### `ModuleNotFoundError: No module named 'litellm'`
Установка прошла в другой Python. Проверьте: `which python3` и `which lemon` — должны быть из одной директории.

### Windows: `bad interpreter`
Нужен WSL2. Установите: `wsl --install` в PowerShell, затем повторите установку внутри WSL.

### Ollama: `Connection refused`
Ollama не запущен. Запустите: `ollama serve` (или `brew services start ollama` на Mac).
