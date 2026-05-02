"""Telegram bot interface.

Features:
  - Receives messages from allowed user IDs
  - Passes them to the agent and replies
  - Sends scheduled digests
  - /start, /digest, /memory, /skills commands
"""
from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ..agent import Agent
from ..config import Config

logger = logging.getLogger("lemon.telegram")


class TelegramInterface:
    def __init__(self, config: Config, agent: Agent) -> None:
        self.config = config
        self.agent = agent
        self.app: Application | None = None

    def _is_allowed(self, user_id: int) -> bool:
        allowed = self.config.telegram.allowed_user_ids
        if not allowed:
            return True  # if no allowlist set — allow all (dev mode)
        return user_id in allowed

    async def _check_access(self, update: Update) -> bool:
        if not update.effective_user:
            return False
        if not self._is_allowed(update.effective_user.id):
            await update.message.reply_text(
                "⛔ Доступ запрещён. Ваш ID не в allowlist."
            )
            return False
        return True

    # ── Commands ───────────────────────────────────────────────────────────

    async def cmd_start(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        user = update.effective_user
        await update.message.reply_text(
            f"🐱 Привет, {user.first_name}! Я Lemon — ваш персональный агент.\n\n"
            "Просто напишите мне что нужно сделать.\n\n"
            "Команды:\n"
            "/digest — получить дайджест сейчас\n"
            "/memory — показать краткосрочную память\n"
            "/skills — список загруженных скиллов\n"
            "/help — справка"
        )

    async def cmd_digest(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        await update.message.reply_text("⏳ Собираю дайджест…")
        try:
            from ..skills.builtin.news_digest.skill import run as digest_run
            text = await digest_run({}, self.config)
            await self._send_long(update, text)
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка: {e}")

    async def cmd_memory(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        from ..memory import get_short_term, get_user_profile
        st = get_short_term() or "_пусто_"
        up = get_user_profile() or "_пусто_"
        await update.message.reply_text(
            f"*Краткосрочная память:*\n{st}\n\n*Профиль:*\n{up}",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_skills(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        skills = self.agent._skills
        if not skills:
            await update.message.reply_text("Скиллы не загружены.")
            return
        lines = [f"• *{n}* — {m.get('description', '')}" for n, m in skills.items()]
        await update.message.reply_text(
            "*Загруженные скиллы:*\n" + "\n".join(lines),
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_help(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        await update.message.reply_text(
            "🐱 *Lemon Agent*\n\n"
            "Просто пишите задачу в свободной форме.\n\n"
            "*Команды:*\n"
            "/start — приветствие\n"
            "/digest — дайджест прямо сейчас\n"
            "/memory — показать память\n"
            "/skills — список скиллов\n"
            "/help — эта справка",
            parse_mode=ParseMode.MARKDOWN,
        )

    # ── Message handler ────────────────────────────────────────────────────

    async def handle_message(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        text = update.message.text or ""
        if not text.strip():
            return

        await update.message.chat.send_action("typing")
        try:
            response = await self.agent.run(text)
            await self._send_long(update, response)
        except Exception as e:
            logger.error("Ошибка агента: %s", e)
            await update.message.reply_text(f"❌ Ошибка: {e}")

    # ── Delivery function (used by scheduler) ─────────────────────────────

    async def send_to_all_allowed(self, text: str) -> None:
        """Send a message to all users in the allowlist."""
        if not self.app:
            return
        for uid in self.config.telegram.allowed_user_ids:
            try:
                chunks = _split_message(text)
                for chunk in chunks:
                    await self.app.bot.send_message(
                        chat_id=uid,
                        text=chunk,
                        parse_mode=ParseMode.MARKDOWN,
                    )
            except Exception as e:
                logger.warning("Не удалось отправить пользователю %s: %s", uid, e)

    # ── Helpers ────────────────────────────────────────────────────────────

    async def _send_long(self, update: Update, text: str) -> None:
        for chunk in _split_message(text):
            try:
                await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN)
            except Exception:
                await update.message.reply_text(chunk)

    # ── Start bot ──────────────────────────────────────────────────────────

    def build_app(self) -> Application:
        token = self.config.telegram.bot_token
        if not token:
            raise ValueError("Токен Telegram бота не настроен. Укажите telegram.bot_token в config.yaml")

        self.app = (
            Application.builder()
            .token(token)
            .build()
        )

        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("digest", self.cmd_digest))
        self.app.add_handler(CommandHandler("memory", self.cmd_memory))
        self.app.add_handler(CommandHandler("skills", self.cmd_skills))
        self.app.add_handler(CommandHandler("help", self.cmd_help))
        self.app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
        )
        return self.app

    async def run_polling(self) -> None:
        app = self.build_app()
        logger.info("Telegram бот запущен (polling).")
        await app.run_polling(drop_pending_updates=True)


def _split_message(text: str, limit: int = 4096) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:limit])
        text = text[limit:]
    return chunks
