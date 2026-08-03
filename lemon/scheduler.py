"""APScheduler-based task scheduler.

Manages:
  - News digest at 12:00, 16:00, 20:00 (configurable)
  - User-defined cron jobs stored in ~/.lemon/memory.db (kv store)
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import Config
from .memory import kv_get, kv_list, kv_set

logger = logging.getLogger("lemon.scheduler")

_scheduler: AsyncIOScheduler | None = None


def get_scheduler(config: Config) -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        tz = pytz.timezone(config.scheduler.timezone)
        _scheduler = AsyncIOScheduler(timezone=tz)
    return _scheduler


# ── News digest ────────────────────────────────────────────────────────────

def schedule_news_digest(config: Config, delivery_fn: Callable) -> None:
    """Register digest jobs for each time in scheduler.digest_times."""
    scheduler = get_scheduler(config)
    tz = pytz.timezone(config.scheduler.timezone)

    for time_str in config.scheduler.digest_times:
        hour, minute = map(int, time_str.split(":"))
        job_id = f"news_digest_{hour:02d}{minute:02d}"

        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)

        scheduler.add_job(
            _run_digest_job,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=tz),
            id=job_id,
            name=f"Дайджест {time_str}",
            kwargs={"config": config, "delivery_fn": delivery_fn},
            replace_existing=True,
            misfire_grace_time=300,
        )
        logger.info("Запланирован дайджест в %s (%s)", time_str, config.scheduler.timezone)


async def _run_digest_job(config: Config, delivery_fn: Callable) -> None:
    try:
        from .skills.builtin.news_digest.skill import run as digest_run
        items = await digest_run({}, config)
        if items:
            await delivery_fn(items)
        else:
            logger.info("Дайджест: новых материалов нет, отправляем уведомление")
            await _send_no_news(config)
    except Exception as e:
        logger.error("Ошибка дайджеста: %s", e)


async def _send_no_news(config: Config) -> None:
    """Send a 'no news' notification to all allowed users."""
    import time
    if not config.telegram.bot_token or not config.telegram.allowed_user_ids:
        return
    try:
        from telegram import Bot
        from telegram.constants import ParseMode
        bot = Bot(token=config.telegram.bot_token)
        time_label = time.strftime("%d.%m.%Y %H:%M")
        text = (
            f"🐱 *Lemon дайджест — {time_label}*\n\n"
            "Новостей пока нет. Слежу за источниками и сообщу как только появится что-то интересное!"
        )
        for uid in config.telegram.allowed_user_ids:
            try:
                await bot.send_message(chat_id=uid, text=text, parse_mode=ParseMode.MARKDOWN)
            except Exception as e:
                logger.warning("Не удалось отправить 'нет новостей' пользователю %s: %s", uid, e)
        await bot.close()
    except Exception as e:
        logger.warning("Ошибка отправки 'нет новостей': %s", e)


# ── User-defined cron jobs ─────────────────────────────────────────────────

def add_user_job(
    job_id: str,
    cron_expr: str,
    description: str,
    config: Config,
    handler: Callable,
) -> None:
    scheduler = get_scheduler(config)
    tz = pytz.timezone(config.scheduler.timezone)

    # Parse "5 args" cron: min hour dom month dow
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"Неверный cron: '{cron_expr}'. Нужно 5 полей: мин час день месяц день_недели")

    minute, hour, day, month, day_of_week = parts
    trigger = CronTrigger(
        minute=minute, hour=hour, day=day,
        month=month, day_of_week=day_of_week,
        timezone=tz,
    )

    scheduler.add_job(
        handler,
        trigger=trigger,
        id=job_id,
        name=description,
        replace_existing=True,
        misfire_grace_time=120,
    )

    kv_set("cron_jobs", job_id, {
        "cron": cron_expr,
        "description": description,
    })
    logger.info("Добавлена задача по cron '%s': %s", cron_expr, description)


def list_user_jobs() -> list[dict]:
    return [
        {"id": jid, **meta}
        for jid, meta in kv_list("cron_jobs").items()
    ]


def remove_user_job(job_id: str, config: Config) -> bool:
    scheduler = get_scheduler(config)
    job = scheduler.get_job(job_id)
    if job:
        scheduler.remove_job(job_id)
    kv_set("cron_jobs", job_id, None)
    return job is not None


# ── Analytics (weekly) ─────────────────────────────────────────────────────

def schedule_analytics(config: Config, delivery_fn: Callable) -> None:
    """Register weekly analytics report job."""
    scheduler = get_scheduler(config)
    tz = pytz.timezone(config.scheduler.timezone)
    hour, minute = map(int, config.scheduler.analytics_time.split(":"))

    scheduler.add_job(
        _run_analytics_job,
        trigger=CronTrigger(day_of_week=config.scheduler.analytics_day,
                            hour=hour, minute=minute, timezone=tz),
        id="weekly_analytics",
        name="Еженедельный анализ индустрии",
        kwargs={"config": config, "delivery_fn": delivery_fn},
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        "Запланирован еженедельный анализ: %s в %s (%s)",
        config.scheduler.analytics_day, config.scheduler.analytics_time, config.scheduler.timezone,
    )


async def _run_analytics_job(config: Config, delivery_fn: Callable) -> None:
    try:
        from .skills.builtin.analytics.skill import run as analytics_run
        report = await analytics_run({"days": 7}, config)
        if report:
            await delivery_fn(report)
    except Exception as e:
        logger.error("Ошибка еженедельного анализа: %s", e)


# ── Start / stop ───────────────────────────────────────────────────────────

def start(config: Config, delivery_fn: Callable, text_delivery_fn: Callable | None = None) -> None:
    scheduler = get_scheduler(config)
    schedule_news_digest(config, delivery_fn)
    if text_delivery_fn:
        schedule_analytics(config, text_delivery_fn)
    if not scheduler.running:
        scheduler.start()
        logger.info("Планировщик запущен.")


def stop() -> None:
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Планировщик остановлен.")
