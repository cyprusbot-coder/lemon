# Скилл: Новостной дайджест

Встроенный скилл `news_digest` — главная функция Lemon.

---

## Что делает

1. **Собирает** материалы из Telegram-каналов и RSS-лент
2. **Дедуплицирует** — убирает повторы по URL
3. **Переводит** каждый материал на русский язык через LLM
4. **Резюмирует** — 2–3 предложения о главном
5. **Форматирует** дайджест с ссылками
6. **Отправляет** по расписанию в Telegram

---

## Формат дайджеста

```
🐱 Lemon дайджест — 01.05.2026 12:00

1. Заголовок материала на русском
Краткое резюме в 2-3 предложения о самом важном.
[Читать на русском] | [Оригинал]
Источник: BBC Russian

2. Второй материал
...
```

---

## Настройка источников

### RSS-ленты (простой способ)

Добавьте URL RSS-лент в `~/.lemon/config.yaml`:

```yaml
news:
  rss_feeds:
    - "https://lenta.ru/rss/news"
    - "https://ria.ru/export/rss2/archive/index.xml"
    - "https://tass.ru/rss/v2.xml"
    - "https://habr.com/ru/rss/articles/page1/"
    - "https://techcrunch.com/feed/"
    - "https://www.theverge.com/rss/index.xml"
```

Как найти RSS у сайта:
- Попробуйте `/rss`, `/feed`, `/rss.xml`, `/atom.xml` в конце URL
- Расширения браузера: RSS Feed Detector
- Сервис: [rss.app](https://rss.app)

### Telegram-каналы (требует MTProto)

```yaml
news:
  telegram_channels:
    - "@bbcrussian"
    - "@rt_russian"
    - "@tass_agency"
    - "@kommersant"
    - "@vedomosti"
    - "@fontanka_spb"
```

Необходимо настроить MTProto API — см. [06-telegram.md](06-telegram.md#часть-2-mtproto-api-чтение-каналов).

---

## Расписание

По умолчанию дайджест отправляется в **12:00, 16:00 и 20:00** по московскому времени.

Изменить:
```yaml
scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["09:00", "14:00", "19:00"]
```

---

## Запуск вручную

```bash
# Показать в терминале
lemon digest

# Показать и отправить в Telegram
lemon digest --send
```

Или через Telegram бота:
```
/digest
```

Или через чат:
```
Lemon, отправь дайджест сейчас
```

---

## Рекомендуемые источники

### Новости (русскоязычные RSS)

| Источник | RSS |
|---------|-----|
| Лента.ру | `https://lenta.ru/rss/news` |
| РИА Новости | `https://ria.ru/export/rss2/archive/index.xml` |
| ТАСС | `https://tass.ru/rss/v2.xml` |
| Коммерсантъ | `https://www.kommersant.ru/RSS/news.xml` |
| Meduza | `https://meduza.io/rss/all` |

### Технологии (англоязычные)

| Источник | RSS |
|---------|-----|
| TechCrunch | `https://techcrunch.com/feed/` |
| The Verge | `https://www.theverge.com/rss/index.xml` |
| Hacker News (топ) | `https://hnrss.org/frontpage` |
| Ars Technica | `https://feeds.arstechnica.com/arstechnica/index` |
| Wired | `https://www.wired.com/feed/rss` |

### AI / ML

| Источник | RSS |
|---------|-----|
| Anthropic Blog | `https://www.anthropic.com/rss.xml` |
| OpenAI Blog | `https://openai.com/blog/rss.xml` |
| AI News | `https://artificialintelligence-news.com/feed/` |

### Telegram-каналы (рекомендации)

| Канал | Тематика |
|-------|---------|
| @bbcrussian | Новости BBC на русском |
| @rt_russian | RT на русском |
| @tass_agency | ТАСС |
| @kommersant | Коммерсантъ |
| @techcrunch_ru | Технологии |
| @ai_newz | ИИ-новости |

---

## Настройка количества материалов

```yaml
news:
  max_items_per_source: 5    # 3-10, больше = длиннее дайджест = дороже перевод
```

Рекомендации:
- Для быстрого обзора: 3
- Для полного дайджеста: 5–7
- Не больше 10 — дайджест станет слишком длинным

---

## Технические детали

### Как работает скилл

```
Источники
    │
    ▼
Параллельная загрузка (asyncio.gather)
  ├─ RSS: feedparser + httpx
  └─ Telegram: Telethon MTProto
    │
    ▼
Дедупликация по URL
    │
    ▼
Сортировка по дате (новейшие первыми)
    │
    ▼
Параллельный перевод (Semaphore=3)
  LLM prompt → ЗАГОЛОВОК / РЕЗЮМЕ / ПОЛНЫЙ_ТЕКСТ
    │
    ▼
Форматирование markdown
    │
    ▼
Отправка в Telegram
```

### Ограничение параллельных запросов

По умолчанию переводы идут параллельно, но не более 3 одновременно (`asyncio.Semaphore(3)`) — чтобы не превышать rate limit провайдера.

Если у вас дорогой провайдер или медленный API — уменьшите в `skill.py`:
```python
semaphore = asyncio.Semaphore(1)  # строго по одному
```

---

## Устранение проблем

### Дайджест пустой
- Проверьте, что RSS-ленты доступны: `curl -I https://lenta.ru/rss/news`
- Если используете Telegram-каналы — настроена ли MTProto сессия?
- Запустите с отладкой: `debug: true` в config.yaml

### Перевод некачественный
- Попробуйте более мощную модель (claude-sonnet или claude-opus вместо haiku/deepseek)
- Увеличьте `max_tokens` до 4096 или 8192

### Дайджест не приходит по расписанию
- Проверьте, что демон запущен: `sudo systemctl status lemon`
- Проверьте часовой пояс в config.yaml
- Посмотрите логи: `journalctl -u lemon -n 50`

### Telegram канал не читается
- Убедитесь, что вы подписаны на канал
- Проверьте авторизацию MTProto: удалите сессию и авторизуйтесь заново
- Приватные каналы: вы должны быть их участником
