# Система скиллов

Скиллы — это переиспользуемые процедуры, которые расширяют возможности Lemon. Каждый скилл — это папка с тремя файлами.

---

## Структура скилла

```
~/.lemon/skills/<name>/
├── manifest.yaml   — метаданные и схема инструмента
├── skill.py        — Python-код обработчика
└── SKILL.md        — документация (для пользователя)
```

---

## manifest.yaml

```yaml
name: my_skill               # уникальное имя (snake_case)
version: "1.0.0"
description: "Краткое описание — что делает скилл"
author: your-name
trust: community             # builtin | official | trusted | community

# Делает скилл доступным как инструмент для агента
tool_schema:
  type: function
  function:
    name: my_skill           # должно совпадать с name
    description: "Описание для агента — когда вызывать этот инструмент"
    parameters:
      type: object
      properties:
        query:
          type: string
          description: "Поисковый запрос"
        limit:
          type: integer
          description: "Максимум результатов"
          default: 5
      required: [query]

entry: run                   # имя функции в skill.py (по умолчанию "run")
```

---

## skill.py

```python
"""Шаблон скилла."""
from __future__ import annotations
from typing import Any


async def run(args: dict, config: Any) -> str:
    """
    args    — аргументы от агента (согласно tool_schema)
    config  — объект Config с доступом к модели, telegram и т.д.
    
    Должна вернуть строку — результат для агента.
    """
    query = args.get("query", "")
    limit = args.get("limit", 5)
    
    # Ваша логика здесь
    result = f"Результат для: {query}"
    
    return result
```

---

## Примеры скиллов

### Скилл погоды

**manifest.yaml:**
```yaml
name: weather
version: "1.0.0"
description: "Прогноз погоды по городу (Open-Meteo, бесплатно)"
author: lemon-community
trust: community

tool_schema:
  type: function
  function:
    name: weather
    description: "Получить прогноз погоды для города"
    parameters:
      type: object
      properties:
        city:
          type: string
          description: "Название города на английском"
        days:
          type: integer
          description: "Прогноз на N дней (1-7)"
          default: 3
      required: [city]
```

**skill.py:**
```python
from __future__ import annotations
from typing import Any
import httpx


async def run(args: dict, config: Any) -> str:
    city = args.get("city", "Moscow")
    days = args.get("days", 3)
    
    # Геокодирование
    async with httpx.AsyncClient() as client:
        geo = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "ru"}
        )
        geo.raise_for_status()
        results = geo.json().get("results", [])
        if not results:
            return f"Город '{city}' не найден."
        
        lat = results[0]["latitude"]
        lon = results[0]["longitude"]
        city_ru = results[0].get("name", city)
        
        # Прогноз
        weather = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat, "longitude": lon,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
                "forecast_days": days,
                "timezone": "auto",
            }
        )
        weather.raise_for_status()
        data = weather.json()
    
    daily = data.get("daily", {})
    dates = daily.get("time", [])
    t_max = daily.get("temperature_2m_max", [])
    t_min = daily.get("temperature_2m_min", [])
    
    lines = [f"🌤 Погода в {city_ru} на {days} дн.:"]
    for i, date in enumerate(dates):
        lines.append(f"  {date}: {t_min[i]}…{t_max[i]}°C")
    
    return "\n".join(lines)
```

---

### Скилл мониторинга сайта

**manifest.yaml:**
```yaml
name: web_monitor
version: "1.0.0"
description: "Следить за изменениями на веб-странице"
author: lemon-community
trust: community

tool_schema:
  type: function
  function:
    name: web_monitor
    description: "Проверить, изменилась ли страница с последнего визита"
    parameters:
      type: object
      properties:
        url:
          type: string
          description: "URL страницы для мониторинга"
        selector:
          type: string
          description: "CSS-селектор элемента (необязательно)"
      required: [url]
```

**skill.py:**
```python
from __future__ import annotations
from typing import Any
import hashlib
import httpx
from bs4 import BeautifulSoup


async def run(args: dict, config: Any) -> str:
    from lemon.memory import kv_get, kv_set
    
    url = args.get("url", "")
    selector = args.get("selector")
    
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        resp = await client.get(url, headers={"User-Agent": "LemonBot/1.0"})
        resp.raise_for_status()
    
    soup = BeautifulSoup(resp.text, "lxml")
    if selector:
        el = soup.select_one(selector)
        content = el.get_text(strip=True) if el else ""
    else:
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        content = soup.get_text(" ", strip=True)[:5000]
    
    current_hash = hashlib.md5(content.encode()).hexdigest()
    prev_hash = kv_get("web_monitor", url)
    
    if prev_hash is None:
        kv_set("web_monitor", url, current_hash)
        return f"✅ Страница {url} добавлена в мониторинг."
    
    if current_hash != prev_hash:
        kv_set("web_monitor", url, current_hash)
        return f"🔔 Страница изменилась: {url}\n\nФрагмент:\n{content[:500]}"
    
    return f"Без изменений: {url}"
```

---

## Уровни доверия

| Уровень | Кто может публиковать | Рекомендации |
|---------|----------------------|-------------|
| `builtin` | Только ядро Lemon | Устанавливается автоматически |
| `official` | Команда Lemon | Проверен командой |
| `trusted` | Верифицированные авторы | Проверен сообществом |
| `community` | Любой | **Проверяйте код перед установкой** |

---

## Управление скиллами

```bash
# Список загруженных скиллов
lemon skills list

# Установить из Hub
lemon skills install weather

# Просмотр всех доступных в Hub
lemon skills browse

# Поиск в Hub
lemon skills search telegram

# Удалить скилл
lemon skills remove weather
```

---

## Создание своего скилла

1. Создайте папку:
```bash
mkdir -p ~/.lemon/skills/my_skill
```

2. Создайте `manifest.yaml` и `skill.py` по шаблону выше

3. Проверьте загрузку:
```bash
lemon skills list   # скилл должен появиться в списке
```

4. Протестируйте через чат:
```
lemon > [используйте скилл по его описанию]
```

---

## Публикация скилла в Hub

1. Форкните репозиторий `lemon-skills-hub`
2. Создайте папку `skills/my_skill/`
3. Добавьте три файла: `manifest.yaml`, `skill.py`, `SKILL.md`
4. Добавьте запись в `index.yaml`
5. Создайте Pull Request

Перед публикацией скиллов уровня `community` убедитесь:
- Нет жёстко прописанных API-ключей
- Нет выполнения произвольного кода
- Есть проверка входных данных
- Написана понятная документация в `SKILL.md`

---

## KV-хранилище для скиллов

Скиллы могут хранить данные между вызовами через встроенное KV-хранилище:

```python
from lemon.memory import kv_get, kv_set, kv_list, kv_delete

# Сохранить
kv_set("my_skill", "last_run", "2026-05-01T12:00:00")
kv_set("my_skill", "counter", 42)

# Прочитать
value = kv_get("my_skill", "counter", default=0)

# Все ключи namespace
all_data = kv_list("my_skill")

# Удалить
kv_delete("my_skill", "counter")
```

Пространства имён изолированы — скиллы не могут читать данные друг друга случайно.
