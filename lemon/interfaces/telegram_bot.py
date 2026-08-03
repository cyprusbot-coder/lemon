"""Telegram bot interface."""
from __future__ import annotations

import asyncio
import logging
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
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
        self._news_cache: dict[str, str] = {}  # uid -> full_text_ru

    def _is_allowed(self, user_id: int) -> bool:
        allowed = self.config.telegram.allowed_user_ids
        if not allowed:
            return True
        return user_id in allowed

    async def _check_access(self, update: Update) -> bool:
        if not update.effective_user:
            return False
        if not self._is_allowed(update.effective_user.id):
            await update.message.reply_text("⛔ Доступ запрещён. Ваш ID не в allowlist.")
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
            "/analytics — анализ трендов за 7 дней\n"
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
            items = await digest_run({}, self.config)
            if not items:
                await update.message.reply_text("🐱 Новых материалов пока нет.")
                return
            await self.send_news_items_to_user(update.effective_chat.id, items)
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

    async def cmd_analytics(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        await update.message.reply_text("📊 Анализирую статьи за 7 дней, подождите пару минут…")
        try:
            from ..skills.builtin.analytics.skill import run as analytics_run
            report = await analytics_run({"days": 7}, self.config)
            await self._send_long(update, report)
        except Exception as e:
            logger.error("Ошибка команды /analytics: %s", e)
            await update.message.reply_text(f"❌ Ошибка анализа: {e}")

    async def cmd_help(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._check_access(update):
            return
        await update.message.reply_text(
            "🐱 *Lemon Agent*\n\n"
            "Просто пишите задачу в свободной форме.\n\n"
            "*Команды:*\n"
            "/start — приветствие\n"
            "/digest — дайджест прямо сейчас\n"
            "/analytics — анализ трендов за 7 дней\n"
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

    # ── News delivery ──────────────────────────────────────────────────────

    async def send_news_items_to_user(self, chat_id: int, items: list) -> None:
        """Send each news item as a short preview with inline expand button."""
        if not self.app:
            return

        from ..memory import kv_set, init_db
        init_db()

        time_label = time.strftime("%d.%m.%Y %H:%M")
        try:
            await self.app.bot.send_message(
                chat_id=chat_id,
                text=f"🐱 *Lemon дайджест — {time_label}*\n_{len(items)} новостей_",
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            logger.warning("Ошибка отправки заголовка дайджеста: %s", e)

        for item in items:
            full_text = (item.full_text_ru or item.text)[:4000]
            title = item.title_ru or item.title
            summary = item.summary_ru or item.text[:200]
            preview = f"*{_escape_md(title)}*\n\n{summary}\n\n_Источник: {item.source}_"

            # Persist both full text and preview to SQLite for toggle
            self._news_cache[item.uid] = full_text
            kv_set("news_full_text", item.uid, full_text)
            kv_set("news_preview", item.uid, preview)

            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton("📖 Читать полностью", callback_data=f"expand:{item.uid}"),
                InlineKeyboardButton("🔗 Оригинал", url=item.url),
            ]])

            try:
                await self.app.bot.send_message(
                    chat_id=chat_id,
                    text=preview,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard,
                )
            except Exception:
                try:
                    plain = f"{title}\n\n{summary}\n\nИсточник: {item.source}"
                    await self.app.bot.send_message(
                        chat_id=chat_id,
                        text=plain,
                        reply_markup=keyboard,
                    )
                except Exception as e2:
                    logger.warning("Ошибка отправки новости %s: %s", item.uid, e2)

    async def send_news_items_to_all(self, items: list) -> None:
        """Send news items to all users in the allowlist."""
        if not self.app:
            return
        for uid in self.config.telegram.allowed_user_ids:
            try:
                await self.send_news_items_to_user(uid, items)
            except Exception as e:
                logger.warning("Не удалось отправить пользователю %s: %s", uid, e)

    async def send_text_to_all(self, text: str) -> None:
        """Send a plain text (Markdown) message to all users — used by the analytics scheduler."""
        if not self.app:
            return
        for uid in self.config.telegram.allowed_user_ids:
            try:
                for chunk in _split_message(text):
                    try:
                        await self.app.bot.send_message(
                            chat_id=uid, text=chunk, parse_mode=ParseMode.MARKDOWN
                        )
                    except Exception:
                        await self.app.bot.send_message(chat_id=uid, text=chunk)
            except Exception as e:
                logger.warning("Не удалось отправить аналитику пользователю %s: %s", uid, e)

    # ── Expand / Collapse callbacks ────────────────────────────────────────

    async def callback_expand(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        uid = query.data.split(":", 1)[1]

        full_text = self._news_cache.get(uid)
        if not full_text:
            from ..memory import kv_get, init_db
            init_db()
            full_text = kv_get("news_full_text", uid)

        if not full_text:
            await query.answer("Текст недоступен — запустите /digest заново", show_alert=True)
            return

        await query.answer()

        original_url = _extract_url(query.message)
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔼 Свернуть", callback_data=f"collapse:{uid}"),
            InlineKeyboardButton("🔗 Оригинал", url=original_url) if original_url else
            InlineKeyboardButton("🔗 Оригинал", callback_data="noop"),
        ]])

        full_message = full_text[:4000]
        try:
            await query.edit_message_text(full_message, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
        except Exception:
            try:
                await query.edit_message_text(full_message, reply_markup=keyboard)
            except Exception as e:
                logger.warning("Ошибка раскрытия новости: %s", e)

    async def callback_collapse(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        uid = query.data.split(":", 1)[1]

        from ..memory import kv_get, init_db
        init_db()
        preview = kv_get("news_preview", uid)

        # Fallback: rebuild preview from full text if not stored
        if not preview:
            full_text = self._news_cache.get(uid) or kv_get("news_full_text", uid)
            if full_text:
                preview = full_text[:300] + "…"
            else:
                await query.answer("Запустите /digest чтобы обновить новости", show_alert=True)
                return

        await query.answer()

        original_url = _extract_url(query.message)
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("📖 Читать полностью", callback_data=f"expand:{uid}"),
            InlineKeyboardButton("🔗 Оригинал", url=original_url) if original_url else
            InlineKeyboardButton("🔗 Оригинал", callback_data="noop"),
        ]])

        try:
            await query.edit_message_text(preview, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
        except Exception:
            try:
                await query.edit_message_text(preview, reply_markup=keyboard)
            except Exception as e:
                logger.warning("Ошибка сворачивания новости: %s", e)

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
            raise ValueError("Токен Telegram бота не настроен.")

        self.app = Application.builder().token(token).build()

        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("digest", self.cmd_digest))
        self.app.add_handler(CommandHandler("analytics", self.cmd_analytics))
        self.app.add_handler(CommandHandler("memory", self.cmd_memory))
        self.app.add_handler(CommandHandler("skills", self.cmd_skills))
        self.app.add_handler(CommandHandler("help", self.cmd_help))
        self.app.add_handler(CallbackQueryHandler(self.callback_expand, pattern=r"^expand:"))
        self.app.add_handler(CallbackQueryHandler(self.callback_collapse, pattern=r"^collapse:"))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        return self.app

    async def run_polling(self) -> None:
        if not self.app:
            self.build_app()
        app = self.app
        logger.info("Telegram бот запущен (polling).")
        await app.initialize()
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        try:
            while True:
                await asyncio.sleep(3600)
        except (KeyboardInterrupt, SystemExit):
            pass
        finally:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()


def _extract_url(message) -> str | None:
    """Extract the URL button from an inline keyboard."""
    if not message or not message.reply_markup:
        return None
    for row in message.reply_markup.inline_keyboard:
        for btn in row:
            if btn.url:
                return btn.url
    return None


def _escape_md(text: str) -> str:
    """Escape characters that break Telegram Markdown v1."""
    for ch in ("*", "_", "`", "["):
        text = text.replace(ch, f"\\{ch}")
    return text


def _split_message(text: str, limit: int = 4096) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:limit])
        text = text[limit:]
    return chunks
