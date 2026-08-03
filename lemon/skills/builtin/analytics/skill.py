"""Analytics skill — weekly gaming industry trend report.

Reads accumulated articles from SQLite, extracts structured metadata
via LLM (companies, event type, investments, sentiment), aggregates
into a report, and returns a Telegram-ready Markdown string.

Results are cached in kv["article_meta"] so articles are never
processed twice even across weekly runs.
"""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
from collections import Counter
from datetime import datetime
from typing import Any

from lemon.config import LEMON_DIR

DB_PATH = LEMON_DIR / "memory.db"

EVENT_LABELS = {
    "funding":      "💰 Инвестиции / Финансирование",
    "acquisition":  "🤝 Поглощения / M&A",
    "layoffs":      "📉 Сокращения / Увольнения",
    "release":      "🚀 Релизы / Анонсы",
    "revenue":      "💵 Выручка / Продажи",
    "market_trend": "📈 Рыночные тренды",
    "product":      "🎮 Продуктовые новости",
    "regulation":   "⚖️ Регулирование",
    "other":        "📰 Прочее",
}

EXTRACTION_PROMPT = """\
Ты аналитик игровой индустрии. Проанализируй новость и верни ТОЛЬКО валидный JSON без пояснений и без markdown-обёртки.

Статья:
{text}

Формат:
{{
  "companies": ["название1", "название2"],
  "event_type": "funding|acquisition|layoffs|release|revenue|market_trend|product|regulation|other",
  "investment_usd": null,
  "sentiment": "positive|negative|neutral",
  "key_fact": "главное событие в 10-15 словах на русском"
}}

Правила:
- companies: только реальные компании, студии, издатели (до 5), без НКО и госорганов
- investment_usd: число в долларах только если сумма явно указана в тексте, иначе null
- key_fact: конкретный факт, без воды"""


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _get_articles_since(since_ts: float) -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT key, value, updated_at FROM kv "
            "WHERE namespace='news_full_text' AND updated_at >= ? "
            "ORDER BY updated_at DESC",
            (int(since_ts),),
        ).fetchall()
    return [{"uid": r["key"], "text": json.loads(r["value"]), "ts": r["updated_at"]} for r in rows]


def _get_cached_meta(uid: str) -> dict | None:
    with _db() as conn:
        row = conn.execute(
            "SELECT value FROM kv WHERE namespace='article_meta' AND key=?", (uid,)
        ).fetchone()
    return json.loads(row["value"]) if row else None


def _save_meta(uid: str, meta: dict) -> None:
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO kv (namespace, key, value, updated_at) VALUES (?,?,?,?)",
            ("article_meta", uid, json.dumps(meta, ensure_ascii=False), int(time.time())),
        )


async def _extract_one(uid: str, text: str, config: Any) -> dict:
    cached = _get_cached_meta(uid)
    if cached:
        return cached

    from lemon.models.adapter import ModelAdapter

    adapter = ModelAdapter(config.model)
    prompt = EXTRACTION_PROMPT.format(text=text[:1800])

    try:
        resp = await adapter.chat([{"role": "user", "content": prompt}])
        content = (resp.choices[0].message.content or "").strip()

        # strip markdown fences if model wrapped the response
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content).strip()

        # find the first JSON object if there is surrounding text
        m = re.search(r"\{.*\}", content, re.DOTALL)
        raw = m.group() if m else content

        meta = json.loads(raw)
        meta.setdefault("companies", [])
        meta.setdefault("event_type", "other")
        meta.setdefault("investment_usd", None)
        meta.setdefault("sentiment", "neutral")
        meta.setdefault("key_fact", "")
        meta["companies"] = [str(c).strip() for c in meta["companies"] if c][:5]

        _save_meta(uid, meta)
        return meta

    except Exception as e:
        print(f"[analytics] Ошибка извлечения {uid}: {e}")
        return {"companies": [], "event_type": "other",
                "investment_usd": None, "sentiment": "neutral", "key_fact": ""}


def _format_report(metas: list[dict], days: int, n_articles: int) -> str:
    company_counter: Counter = Counter()
    event_counter: Counter = Counter()
    investments: list[float] = []
    key_facts: list[str] = []
    sentiments: Counter = Counter()

    for meta in metas:
        for c in meta.get("companies", []):
            if c:
                company_counter[c] += 1
        event_counter[meta.get("event_type", "other")] += 1
        amt = meta.get("investment_usd")
        if isinstance(amt, (int, float)) and amt > 0:
            investments.append(float(amt))
        fact = (meta.get("key_fact") or "").strip()
        if fact and fact not in key_facts:
            key_facts.append(fact)
        sentiments[meta.get("sentiment", "neutral")] += 1

    date_from = datetime.fromtimestamp(time.time() - days * 86400).strftime("%d.%m.%Y")
    date_to = datetime.now().strftime("%d.%m.%Y")

    lines = [
        "📊 *Анализ игровой индустрии*",
        f"_{date_from} — {date_to}_ · {n_articles} статей",
        "",
    ]

    top_companies = company_counter.most_common(8)
    if top_companies:
        lines.append("🏢 *Топ компаний:*")
        for name, cnt in top_companies:
            lines.append(f"• {name} — {cnt} упоминаний")
        lines.append("")

    if event_counter:
        lines.append("📋 *Типы событий:*")
        for etype, cnt in event_counter.most_common():
            label = EVENT_LABELS.get(etype, etype)
            lines.append(f"• {label} — {cnt}")
        lines.append("")

    if investments:
        total = sum(investments)
        fmt = f"${total / 1e9:.1f}B" if total >= 1e9 else f"${total / 1e6:.0f}M"
        lines.append("💰 *Инвестиции и сделки:*")
        lines.append(f"• Сделок с известной суммой: {len(investments)}")
        lines.append(f"• Суммарно: {fmt}")
        lines.append("")

    pos = sentiments.get("positive", 0)
    neg = sentiments.get("negative", 0)
    neu = sentiments.get("neutral", 0)
    total_s = pos + neg + neu or 1
    lines.append(
        f"💬 *Тональность:* "
        f"👍 {pos} ({pos * 100 // total_s}%) "
        f"👎 {neg} ({neg * 100 // total_s}%) "
        f"➖ {neu} ({neu * 100 // total_s}%)"
    )
    lines.append("")

    if key_facts:
        lines.append("🔍 *Ключевые события:*")
        for fact in key_facts[:7]:
            lines.append(f"• {fact}")

    return "\n".join(lines)


async def run(args: dict, config: Any) -> str:
    """Extract metadata, aggregate, and return a Markdown analytics report."""
    days = int(args.get("days", 7))
    cutoff = time.time() - days * 86400

    articles = _get_articles_since(cutoff)
    if not articles:
        return f"Нет статей за последние {days} дней."

    sem = asyncio.Semaphore(5)

    async def extract_limited(a: dict) -> dict:
        async with sem:
            return await _extract_one(a["uid"], a["text"], config)

    metas = list(await asyncio.gather(*[extract_limited(a) for a in articles]))
    return _format_report(metas, days, len(articles))
