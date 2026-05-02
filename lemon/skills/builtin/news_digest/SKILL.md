# news_digest

**Тип:** builtin  
**Версия:** 1.0.0  

## Что делает

Собирает публикации из Telegram-каналов и RSS/новостных сайтов, переводит на русский язык, создаёт краткое резюме каждого материала и отправляет дайджест по расписанию (12:00, 16:00, 20:00).

## Формат дайджеста

```
🐱 Lemon дайджест — 01.05.2026 12:00

1. Заголовок материала на русском
Краткое резюме в 2-3 предложения.
[Читать на русском] | [Оригинал]
Источник: название канала / сайта
```

## Настройка источников

В `~/.lemon/config.yaml`:

```yaml
news:
  telegram_channels:
    - "@channel_name"
    - "https://t.me/channel_name"
  rss_feeds:
    - "https://example.com/rss.xml"
  max_items_per_source: 5

scheduler:
  timezone: "Europe/Moscow"
  digest_times: ["12:00", "16:00", "20:00"]
```

## Telegram MTProto (для чтения каналов)

Для чтения публичных и приватных Telegram-каналов нужны `api_id` и `api_hash` от [my.telegram.org](https://my.telegram.org).

```yaml
telegram:
  api_id: 123456
  api_hash: "abc123..."
```

Первичная авторизация: `lemon setup telegram`

## Вызов вручную

```
lemon > отправь дайджест сейчас
```

или через CLI:

```bash
lemon digest --now
```
