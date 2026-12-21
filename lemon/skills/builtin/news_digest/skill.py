"""News Digest skill.

Collects items from:
  - Telegram channels (via Telethon MTProto)
  - RSS / Atom feeds
  - Plain HTML news pages (BeautifulSoup fallback)

For each item:
  1. Fetches full text
  2. Translates to Russian via the configured LLM
  3. Produces a 2-3 sentence summary
  4. Keeps original URL + translated title

Formats a digest message and delivers via Telegram bot / other channels.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urljoin, urlparse

import feedparser
import httpx
from bs4 import BeautifulSoup


# ── Data model ─────────────────────────────────────────────────────────────

@dataclass
class NewsItem:
    source: str
    title: str
    url: str
    text: str = ""
    published: float = field(default_factory=time.time)
    # filled after translation
    title_ru: str = ""
    summary_ru: str = ""
    full_text_ru: str = ""

    @property
    def uid(self) -> str:
        return hashlib.md5(self.url.encode()).hexdigest()[:8]


# ── SSRF protection for outbound fetches ────────────────────────────────────
#
# Feed URLs and article URLs are user-/content-supplied. Restrict outbound
# fetches to http(s) on standard web ports and reject any target that resolves
# to a private/reserved address, re-validating every redirect hop. This stops
# the fetchers from being used to probe arbitrary host:port targets (SSRF /
# outbound port scanning).
_FEED_ALLOWED_PORTS = {80, 443}
_FEED_MAX_REDIRECTS = 3
_FEED_TIMEOUT = 15.0


def _ip_is_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _validate_fetch_url(raw_url: str) -> str | None:
    """Return an error message if raw_url is not a safe public http(s) URL, else None."""
    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https"):
        return f"scheme not allowed ({parsed.scheme or 'none'})"
    host = parsed.hostname
    if not host:
        return "missing host"
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return "invalid port"
    if port not in _FEED_ALLOWED_PORTS:
        return f"port not allowed ({port})"
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return f"cannot resolve host ({host})"
    for info in infos:
        if _ip_is_blocked(info[4][0]):
            return f"resolves to blocked address ({info[4][0]})"
    return None


async def _safe_get(url: str, headers: dict | None = None) -> httpx.Response:
    """GET a URL with SSRF guards applied to the initial URL and every redirect hop."""
    err = _validate_fetch_url(url)
    if err:
        raise ValueError(err)
    async with httpx.AsyncClient(
        timeout=_FEED_TIMEOUT, follow_redirects=False, headers=headers or {}
    ) as client:
        current = url
        for _ in range(_FEED_MAX_REDIRECTS + 1):
            resp = await client.get(current)
            if resp.is_redirect:
                location = resp.headers.get("location", "")
                if not location:
                    raise ValueError("redirect without location")
                current = urljoin(current, location)
                err = _validate_fetch_url(current)
                if err:
                    raise ValueError(f"redirect blocked ({err})")
                continue
            resp.raise_for_status()
            return resp
    raise ValueError("too many redirects")


# ── Fetchers ───────────────────────────────────────────────────────────────

async def _fetch_rss(feed_url: str, max_items: int) -> list[NewsItem]:
    items: list[NewsItem] = []
    try:
        resp = await _safe_get(feed_url)
        parsed = feedparser.parse(resp.text)
        for entry in parsed.entries[:max_items]:
            text = entry.get("summary", "") or entry.get("content", [{}])[0].get("value", "")
            soup = BeautifulSoup(text, "lxml")
            items.append(NewsItem(
                source=parsed.feed.get("title", feed_url),
                title=entry.get("title", ""),
                url=entry.get("link", ""),
                text=soup.get_text(" ", strip=True)[:2000],
                published=time.mktime(entry.published_parsed) if hasattr(entry, "published_parsed") and entry.published_parsed else time.time(),
            ))
    except Exception as e:
        print(f"[news_digest] RSS ошибка {feed_url}: {e}")
    return items


async def _fetch_html_page(url: str) -> str:
    """Fallback: grab main article text from an HTML page."""
    try:
        resp = await _safe_get(url, headers={"User-Agent": "Mozilla/5.0 LemonBot/1.0"})
        soup = BeautifulSoup(resp.text, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        article = soup.find("article") or soup.find("main") or soup.body
        if article:
            return article.get_text(" ", strip=True)[:3000]
    except Exception:
        pass
    return ""


async def _fetch_all_telegram_channels(
    channels: list[str], max_items: int, config: Any
) -> list[NewsItem]:
    """Read all Telegram channels with a single Telethon client."""
    tg_cfg = config.telegram
    if not tg_cfg.api_id or not tg_cfg.api_hash:
        print("[news_digest] Telegram MTProto не настроен, пропускаем каналы")
        return []
    if not tg_cfg.session_string:
        print("[news_digest] Сессия не авторизована. Запустите: lemon setup mtproto")
        return []

    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError:
        print("[news_digest] Установите telethon: pip install telethon")
        return []

    all_items: list[NewsItem] = []
    client = TelegramClient(StringSession(tg_cfg.session_string), tg_cfg.api_id, tg_cfg.api_hash)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            print("[news_digest] Сессия истекла. Запустите: lemon setup mtproto")
            return []

        for channel in channels:
            try:
                entity = await client.get_entity(channel)
                async for msg in client.iter_messages(entity, limit=max_items):
                    if msg.text:
                        # extract username from URL or @handle
                        slug = channel.rstrip("/").split("/")[-1].lstrip("@")
                        all_items.append(NewsItem(
                            source=entity.title if hasattr(entity, "title") else channel,
                            title=msg.text[:80].replace("\n", " "),
                            url=f"https://t.me/{slug}/{msg.id}",
                            text=msg.text[:2000],
                            published=msg.date.timestamp() if msg.date else time.time(),
                        ))
                print(f"[news_digest] ✓ {channel}: загружено сообщений")
            except Exception as e:
                print(f"[news_digest] Ошибка канала {channel}: {e}")
    except Exception as e:
        print(f"[news_digest] Ошибка подключения Telegram: {e}")
    finally:
        await client.disconnect()

    return all_items


# ── Translation & summarization ────────────────────────────────────────────

async def _translate_and_summarize(item: NewsItem, config: Any) -> NewsItem:
    """Use the configured LLM to translate and summarize a news item."""
    from lemon.models.adapter import ModelAdapter

    adapter = ModelAdapter(config.model)
    source_text = f"Заголовок: {item.title}\n\nТекст: {item.text}"

    prompt = f"""Ты переводчик и редактор новостей.

Дан материал на иностранном языке (или уже на русском):

{source_text}

Сделай:
1. Переведи заголовок на русский (если уже русский — оставь).
2. Напиши краткое резюме на русском (2-3 предложения, самое важное).
3. Переведи полный текст на русский (если уже русский — оставь без изменений).

Ответь строго в формате:
ЗАГОЛОВОК: <перевод заголовка>
РЕЗЮМЕ: <2-3 предложения>
ПОЛНЫЙ_ТЕКСТ: <перевод текста>"""

    try:
        resp = await adapter.chat([{"role": "user", "content": prompt}])
        content = resp.choices[0].message.content or ""

        lines = content.strip().split("\n")
        title_ru = summary_ru = full_ru = ""
        full_lines: list[str] = []
        in_full = False

        for line in lines:
            if line.startswith("ЗАГОЛОВОК:"):
                title_ru = line.split(":", 1)[1].strip()
            elif line.startswith("РЕЗЮМЕ:"):
                summary_ru = line.split(":", 1)[1].strip()
            elif line.startswith("ПОЛНЫЙ_ТЕКСТ:"):
                in_full = True
                rest = line.split(":", 1)[1].strip()
                if rest:
                    full_lines.append(rest)
            elif in_full:
                full_lines.append(line)

        item.title_ru = title_ru or item.title
        item.summary_ru = summary_ru or item.text[:200]
        item.full_text_ru = "\n".join(full_lines) or item.text
    except Exception as e:
        print(f"[news_digest] Ошибка перевода: {e}")
        item.title_ru = item.title
        item.summary_ru = item.text[:200]
        item.full_text_ru = item.text

    return item


# ── Digest formatter ───────────────────────────────────────────────────────

def _format_digest(items: list[NewsItem], time_label: str) -> str:
    if not items:
        return f"🐱 *Lemon дайджест {time_label}*\n\nНовостей не найдено."

    lines = [f"🐱 *Lemon дайджест — {time_label}*\n"]
    for i, item in enumerate(items, 1):
        lines.append(
            f"*{i}. {item.title_ru}*\n"
            f"{item.summary_ru}\n"
            f"[Оригинал]({item.url})\n"
            f"_Источник: {item.source}_\n"
        )
    return "\n".join(lines)


# ── Main entry point ────────────────────────────────────────────────────────

async def run(args: dict, config: Any) -> list[NewsItem]:
    """Collect news, translate, summarize, return list of NewsItem."""
    news_cfg = config.news
    max_items = news_cfg.max_items_per_source

    # RSS feeds — параллельно
    rss_tasks = [_fetch_rss(feed_url, max_items) for feed_url in news_cfg.rss_feeds]
    rss_results = await asyncio.gather(*rss_tasks, return_exceptions=True)

    all_items: list[NewsItem] = []
    for r in rss_results:
        if isinstance(r, list):
            all_items.extend(r)

    # Telegram channels — один клиент на все каналы
    if news_cfg.telegram_channels:
        tg_items = await _fetch_all_telegram_channels(
            news_cfg.telegram_channels, max_items, config
        )
        all_items.extend(tg_items)

    # Deduplicate by URL
    seen: set[str] = set()
    unique: list[NewsItem] = []
    for item in sorted(all_items, key=lambda x: x.published, reverse=True):
        if item.url not in seen:
            seen.add(item.url)
            unique.append(item)

    # Filter: only items from the last 24 hours
    cutoff = time.time() - 86400
    unique = [item for item in unique if item.published >= cutoff]

    # Filter: skip already-sent items
    # An item is "already sent" if it was sent AFTER it was published.
    # This means each unique article is sent at most once, but new articles
    # published after the last digest will always appear in the next one.
    from lemon.memory import kv_get, kv_set, init_db
    init_db()

    new_items: list[NewsItem] = []
    for item in unique:
        sent_at = kv_get("sent_news", item.uid)
        # Include if never sent, or if published AFTER it was last sent
        # (shouldn't happen, but guards against clock drift)
        if sent_at is None or item.published > sent_at:
            new_items.append(item)

    if not new_items:
        print("[news_digest] Нет новых материалов для отправки")
        return []

    # Translate concurrently (but limit to avoid rate limits)
    semaphore = asyncio.Semaphore(3)

    async def translate_limited(item: NewsItem) -> NewsItem:
        async with semaphore:
            return await _translate_and_summarize(item, config)

    translated = await asyncio.gather(*[translate_limited(i) for i in new_items])

    # Mark items as sent
    for item in translated:
        kv_set("sent_news", item.uid, int(time.time()))

    return list(translated)
