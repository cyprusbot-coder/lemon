# Поддерживаемые модели и провайдеры

Lemon использует [LiteLLM](https://github.com/BerriAI/litellm) — универсальный адаптер для 100+ провайдеров. Переключение модели — один параметр в конфиге.

---

## Рекомендации по выбору

| Задача | Рекомендация | Почему |
|--------|-------------|--------|
| Продакшн агент, дайджест | `anthropic/claude-sonnet-4-6` | Лучшее качество tool-use |
| Экономия бюджета | `deepseek/deepseek-chat` | Отличный tool-use, цена в 10× ниже |
| Максимальные возможности | `anthropic/claude-opus-4-7` | Флагман, дороже |
| Офлайн на Pi 5 | `ollama/qwen2.5:7b` | Работает без интернета |
| Тесты и разработка | `ollama/llama3.1:8b` | Бесплатно, быстро |

---

## Облачные провайдеры

### Anthropic (Claude)

```yaml
model:
  provider: anthropic
  model: claude-sonnet-4-6     # или claude-opus-4-7, claude-haiku-4-5
  api_key: "sk-ant-..."
```

Получить ключ: [console.anthropic.com](https://console.anthropic.com)

| Модель | Контекст | Качество tool-use | Скорость | Цена |
|--------|----------|------------------|---------|------|
| claude-haiku-4-5 | 200k | Хорошо | Быстро | $ |
| claude-sonnet-4-6 | 200k | Отлично | Быстро | $$ |
| claude-opus-4-7 | 200k | Отлично | Среднее | $$$$ |

---

### OpenAI (GPT)

```yaml
model:
  provider: openai
  model: gpt-4o                # или gpt-4.1, gpt-4o-mini
  api_key: "sk-..."
```

Получить ключ: [platform.openai.com](https://platform.openai.com)

---

### DeepSeek (рекомендуется для экономии)

```yaml
model:
  provider: deepseek
  model: deepseek-chat
  api_key: "sk-..."
```

Получить ключ: [platform.deepseek.com](https://platform.deepseek.com)

Цена примерно в 10–15× ниже Claude при сопоставимом качестве для большинства задач.

---

### Google Gemini

```yaml
model:
  provider: gemini
  model: gemini-2.0-flash      # или gemini-2.0-pro
  api_key: "AIza..."
```

Получить ключ: [aistudio.google.com](https://aistudio.google.com)

---

### Mistral AI

```yaml
model:
  provider: mistral
  model: mistral-large-latest  # или mistral-small-latest
  api_key: "..."
```

---

### OpenRouter (маршрутизация между провайдерами)

```yaml
model:
  provider: openrouter
  model: openrouter/auto        # или конкретная модель
  api_key: "sk-or-..."
```

OpenRouter позволяет использовать один ключ для доступа ко многим провайдерам. Получить ключ: [openrouter.ai](https://openrouter.ai)

---

## Локальные модели

### Ollama

Ollama — самый простой способ запустить локальную модель.

**Установка Ollama:**
```bash
# macOS / Linux
curl -fsSL https://ollama.ai/install.sh | sh

# macOS через brew
brew install ollama
```

**Скачать модель:**
```bash
ollama pull qwen2.5:7b          # 4.7 ГБ, рекомендуется
ollama pull qwen2.5-coder:7b    # специализация на коде
ollama pull llama3.1:8b         # альтернатива
ollama pull llama3.2:3b         # лёгкая, для Pi 4
```

**Конфигурация Lemon:**
```yaml
model:
  provider: ollama
  model: qwen2.5:7b
  api_base: "http://localhost:11434/v1"
```

**Запуск:**
```bash
ollama serve          # если не запущен как сервис
lemon
```

---

### LM Studio

LM Studio — удобный GUI для запуска моделей на Mac/Windows.

1. Скачайте [LM Studio](https://lmstudio.ai)
2. Загрузите модель в интерфейсе
3. Запустите локальный сервер (кнопка ▶ в левом меню)

**Конфигурация:**
```yaml
model:
  provider: lmstudio
  model: local-model             # название не важно при local
  api_base: "http://localhost:1234/v1"
```

---

### Любой OpenAI-совместимый сервер

Подходит для vLLM, llama.cpp server, TabbyAPI и других:

```yaml
model:
  provider: openai
  model: имя-модели
  api_key: "any-string"          # часто можно "nokey"
  api_base: "http://your-server:8000/v1"
```

---

## Ограничения локальных моделей

Для агентских задач (многошаговые tool-use, перевод, дайджест) важно:

| Задача | Облачная | Ollama 7B | Ollama 3B |
|--------|---------|-----------|-----------|
| Вызов инструментов | ✅ Надёжно | ⚠️ Нестабильно | ❌ Плохо |
| Перевод новостей | ✅ Отлично | ✅ Хорошо | ⚠️ Посредственно |
| Резюмирование | ✅ Отлично | ✅ Хорошо | ⚠️ Базово |
| Многошаговые задачи | ✅ Надёжно | ⚠️ Нестабильно | ❌ Не рекомендуется |
| Интерактивный чат | ✅ | ✅ | ✅ |

**Вывод:** для новостного дайджеста с переводом локальная модель 7B+ даёт приемлемый результат, но облачная даст значительно лучше.

---

## Смена модели

```bash
# Интерактивно
lemon model

# Или вручную в конфиге
nano ~/.lemon/config.yaml
```

Модель применяется сразу — перезапускать Lemon не нужно (при следующем запросе).

---

## Оценка стоимости (примерная)

Новостной дайджест 3× в день, 5 источников по 5 материалов, перевод + резюме:

| Провайдер | Модель | ~Стоимость/месяц |
|-----------|--------|-----------------|
| Anthropic | claude-sonnet-4-6 | $15–30 |
| Anthropic | claude-haiku-4-5 | $2–5 |
| DeepSeek | deepseek-chat | $1–3 |
| Google | gemini-2.0-flash | $1–2 |
| Ollama | любая | $0 (своё железо) |

*Оценка приблизительная, зависит от объёма материалов.*
