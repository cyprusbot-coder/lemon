"""Lemon Agent — main CLI entry point.

Commands:
  lemon              — interactive chat (default)
  lemon daemon       — run bot + scheduler as daemon
  lemon digest       — send digest now
  lemon setup        — interactive first-run setup
  lemon model        — change model
  lemon skills       — manage skills
  lemon memory       — view/edit memory
  lemon doctor       — health check
  lemon update       — self-update
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import sys
import time

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .config import Config, LEMON_DIR
from .memory import init_db

console = Console()
err_console = Console(stderr=True)

LOGO = """[bold yellow]
  /\\_/\\
 ( o.o )
  > ^ <   Lemon Agent v0.1.0
[/bold yellow]"""


# ── Helpers ────────────────────────────────────────────────────────────────

def _load_agent(config: Config):
    from .agent import Agent
    from .skills.manager import SkillsManager

    sm = SkillsManager(config.skills_hub_url)
    skills = sm.load_all()
    agent = Agent(config)
    agent.register_skills(skills)
    return agent, sm


# ── Main CLI group ─────────────────────────────────────────────────────────

@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """🐱 Lemon — персональный ИИ-агент с памятью и скиллами."""
    if ctx.invoked_subcommand is None:
        ctx.invoke(chat)


# ── chat (default interactive mode) ───────────────────────────────────────

@cli.command()
@click.option("--stream/--no-stream", default=True, help="Потоковый вывод")
def chat(stream: bool) -> None:
    """Интерактивный чат с агентом."""
    config = Config.load()
    init_db()

    console.print(LOGO)

    if not config.model.api_key and config.model.provider != "ollama":
        console.print("[yellow]Совет: API-ключ не задан. Запустите [bold]lemon setup[/bold] для настройки.[/yellow]")

    agent, _ = _load_agent(config)

    console.print("[dim]Введите задачу. Ctrl+C или 'exit' для выхода.[/dim]\n")

    while True:
        try:
            user_input = Prompt.ask("[bold cyan]Вы[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Пока! 🐱[/dim]")
            break

        if user_input.strip().lower() in ("exit", "quit", "выход"):
            console.print("[dim]Пока! 🐱[/dim]")
            break

        if not user_input.strip():
            continue

        console.print("[bold yellow]Lemon[/bold yellow]: ", end="")
        try:
            if stream:
                async def _stream():
                    async for token in agent.run_stream(user_input):
                        console.print(token, end="")
                    console.print()
                asyncio.run(_stream())
            else:
                response = asyncio.run(agent.run(user_input))
                console.print(Markdown(response))
        except Exception as e:
            err_console.print(f"[red]Ошибка: {e}[/red]")


# ── daemon ─────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--telegram/--no-telegram", "use_telegram", default=True)
def daemon(use_telegram: bool) -> None:
    """Запустить агента как демона (планировщик + Telegram)."""
    config = Config.load()
    init_db()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    agent, _ = _load_agent(config)

    async def main():
        from . import scheduler as sched

        if use_telegram and config.telegram.bot_token:
            from .interfaces.telegram_bot import TelegramInterface
            tg = TelegramInterface(config, agent)
            tg.build_app()
            sched.start(config, tg.send_news_items_to_all, text_delivery_fn=tg.send_text_to_all)
            console.print("[green]Демон запущен: Telegram + планировщик[/green]")
            await tg.run_polling()
        else:
            # headless: just run the scheduler
            sched.start(config, _print_delivery_items, text_delivery_fn=_print_text)
            console.print("[green]Демон запущен: только планировщик[/green]")
            try:
                while True:
                    await asyncio.sleep(60)
            except KeyboardInterrupt:
                sched.stop()

    asyncio.run(main())


async def _print_delivery_items(items: list) -> None:
    from .skills.builtin.news_digest.skill import _format_digest
    time_label = time.strftime("%d.%m.%Y %H:%M")
    text = _format_digest(items, time_label)
    console.print(Panel(text, title="Дайджест", border_style="yellow"))


async def _print_text(text: str) -> None:
    console.print(Panel(text, title="Аналитика", border_style="cyan"))


# ── digest ─────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--send/--no-send", default=False, help="Отправить в Telegram")
def digest(send: bool) -> None:
    """Запустить и показать дайджест прямо сейчас."""
    config = Config.load()
    init_db()

    async def run():
        from .skills.builtin.news_digest.skill import run as digest_run, _format_digest
        console.print("⏳ Собираю дайджест…")
        items = await digest_run({}, config)
        time_label = time.strftime("%d.%m.%Y %H:%M")
        text = _format_digest(items, time_label)

        console.print(Panel(text, title="🐱 Lemon Дайджест", border_style="yellow"))

        if send and config.telegram.bot_token and config.telegram.allowed_user_ids:
            from .interfaces.telegram_bot import TelegramInterface
            from .agent import Agent
            agent = Agent(config)
            tg = TelegramInterface(config, agent)
            tg.build_app()
            await tg.send_news_items_to_all(items)
            console.print("[green]Отправлено в Telegram ✓[/green]")

    asyncio.run(run())


# ── setup ──────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("component", required=False, default="all")
def setup(component: str) -> None:
    """Интерактивная настройка (all | model | telegram | news | mtproto)."""
    config = Config.load()

    if component in ("all", "model"):
        _setup_model(config)

    if component in ("all", "telegram"):
        _setup_telegram(config)

    if component in ("all", "news"):
        _setup_news(config)

    if component == "mtproto":
        asyncio.run(_setup_mtproto(config))

    config.save()
    console.print(f"[green]Настройки сохранены в {LEMON_DIR / 'config.yaml'} ✓[/green]")


def _setup_model(config: Config) -> None:
    from .models.adapter import ModelAdapter

    console.print("\n[bold]Настройка модели[/bold]")
    console.print("Популярные провайдеры:")

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("#"); table.add_column("Провайдер"); table.add_column("Модель"); table.add_column("Примечание")
    for i, m in enumerate(ModelAdapter.list_popular_models(), 1):
        table.add_row(str(i), m["provider"], m["model"], m["note"])
    console.print(table)

    choice = Prompt.ask("Выберите номер или введите провайдер вручную", default="1")
    models = ModelAdapter.list_popular_models()
    try:
        idx = int(choice) - 1
        selected = models[idx]
        config.model.provider = selected["provider"]
        config.model.model = selected["model"]
    except (ValueError, IndexError):
        config.model.provider = choice.strip()
        config.model.model = Prompt.ask("Название модели")

    if config.model.provider not in ("ollama", "lmstudio"):
        config.model.api_key = Prompt.ask("API-ключ", password=True)

    if config.model.provider in ("ollama", "lmstudio"):
        config.model.api_base = Prompt.ask(
            "Адрес сервера",
            default="http://localhost:11434/v1" if config.model.provider == "ollama" else "http://localhost:1234/v1",
        )

    console.print(f"[green]Модель: {config.model.provider}/{config.model.model} ✓[/green]")


def _setup_telegram(config: Config) -> None:
    console.print("\n[bold]Настройка Telegram[/bold]")
    config.telegram.bot_token = Prompt.ask("Токен бота от @BotFather")
    uid_str = Prompt.ask("Ваш числовой Telegram user ID (узнать у @userinfobot)")
    try:
        config.telegram.allowed_user_ids = [int(uid_str.strip())]
    except ValueError:
        console.print("[yellow]Неверный ID, пропущено.[/yellow]")

    if Confirm.ask("Настроить чтение Telegram-каналов (MTProto API)?", default=False):
        console.print("Получите api_id и api_hash на https://my.telegram.org")
        while True:
            try:
                config.telegram.api_id = int(Prompt.ask("api_id (только цифры)"))
                break
            except ValueError:
                console.print("[yellow]api_id должен быть числом, например: 1234567[/yellow]")
        config.telegram.api_hash = Prompt.ask("api_hash")

    console.print("[green]Telegram настроен ✓[/green]")


def _setup_news(config: Config) -> None:
    console.print("\n[bold]Настройка источников новостей[/bold]")
    console.print("Telegram-каналы (через запятую, например: @bbcrussian, @rt_russian):")
    channels_str = Prompt.ask("Каналы", default="")
    if channels_str.strip():
        config.news.telegram_channels = [c.strip() for c in channels_str.split(",") if c.strip()]

    console.print("RSS-ленты (через запятую):")
    rss_str = Prompt.ask("RSS", default="")
    if rss_str.strip():
        config.news.rss_feeds = [r.strip() for r in rss_str.split(",") if r.strip()]

    times_str = Prompt.ask("Время дайджестов (через запятую)", default="12:00,16:00,20:00")
    config.scheduler.digest_times = [t.strip() for t in times_str.split(",") if t.strip()]

    tz = Prompt.ask("Часовой пояс", default="Europe/Moscow")
    config.scheduler.timezone = tz

    console.print("[green]Источники новостей настроены ✓[/green]")


# ── model ──────────────────────────────────────────────────────────────────

@cli.command()
def model() -> None:
    """Показать / сменить модель."""
    config = Config.load()
    console.print(f"Текущая: [bold]{config.model.provider}/{config.model.model}[/bold]")
    if Confirm.ask("Изменить?", default=False):
        _setup_model(config)
        config.save()


# ── MTProto auth ──────────────────────────────────────────────────────────

async def _setup_mtproto(config: Config) -> None:
    """Interactive Telethon authorization — saves session_string to config."""
    if not config.telegram.api_id or not config.telegram.api_hash:
        console.print("[red]Сначала укажите api_id и api_hash: lemon setup telegram[/red]")
        return

    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError:
        console.print("[red]Установите telethon: pip install telethon[/red]")
        return

    console.print("\n[bold]Авторизация Telegram MTProto[/bold]")
    console.print("Telegram отправит код подтверждения на ваш номер телефона.\n")

    phone = Prompt.ask("Номер телефона (с кодом страны, например +79001234567)")

    client = TelegramClient(StringSession(), config.telegram.api_id, config.telegram.api_hash)
    await client.connect()

    await client.send_code_request(phone)
    code = Prompt.ask("Код из Telegram")

    try:
        await client.sign_in(phone, code)
    except Exception as e:
        if "two-steps" in str(e).lower() or "password" in str(e).lower():
            password = Prompt.ask("Введите пароль двухфакторной аутентификации", password=True)
            await client.sign_in(password=password)
        else:
            console.print(f"[red]Ошибка входа: {e}[/red]")
            await client.disconnect()
            return

    config.telegram.session_string = client.session.save()
    await client.disconnect()
    console.print("[green]MTProto авторизован ✓[/green]")


# ── skills ─────────────────────────────────────────────────────────────────

@cli.group()
def skills() -> None:
    """Управление скиллами."""


@skills.command("list")
def skills_list() -> None:
    """Список загруженных скиллов."""
    config = Config.load()
    from .skills.manager import SkillsManager
    sm = SkillsManager(config.skills_hub_url)
    loaded = sm.load_all()

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Имя"); table.add_column("Версия"); table.add_column("Доверие"); table.add_column("Описание")
    for name, meta in loaded.items():
        table.add_row(
            name,
            meta.get("version", "—"),
            meta.get("trust", "—"),
            meta.get("description", "")[:60],
        )
    console.print(table)


@skills.command("install")
@click.argument("name")
def skills_install(name: str) -> None:
    """Установить скилл из Hub."""
    config = Config.load()
    from .skills.manager import SkillsManager
    sm = SkillsManager(config.skills_hub_url)

    async def run():
        ok = await sm.hub_install(name)
        if ok:
            console.print(f"[green]Скилл '{name}' установлен ✓[/green]")
        else:
            console.print(f"[red]Не удалось установить скилл '{name}'[/red]")

    asyncio.run(run())


@skills.command("remove")
@click.argument("name")
def skills_remove(name: str) -> None:
    """Удалить скилл."""
    config = Config.load()
    from .skills.manager import SkillsManager
    sm = SkillsManager(config.skills_hub_url)
    if sm.remove(name):
        console.print(f"[green]Скилл '{name}' удалён ✓[/green]")
    else:
        console.print(f"[yellow]Скилл '{name}' не найден.[/yellow]")


@skills.command("browse")
def skills_browse() -> None:
    """Показать доступные скиллы в Hub."""
    config = Config.load()
    from .skills.manager import SkillsManager
    sm = SkillsManager(config.skills_hub_url)

    async def run():
        items = await sm.hub_list()
        if not items:
            console.print("[yellow]Hub пуст или недоступен.[/yellow]")
            return
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Имя"); table.add_column("Автор"); table.add_column("Описание")
        for item in items:
            table.add_row(item.get("name", ""), item.get("author", ""), item.get("description", "")[:70])
        console.print(table)

    asyncio.run(run())


# ── memory ─────────────────────────────────────────────────────────────────

@cli.group()
def memory() -> None:
    """Управление памятью агента."""


@memory.command("show")
def memory_show() -> None:
    """Показать текущую память."""
    from .memory import get_short_term, get_user_profile
    init_db()
    console.print(Panel(get_short_term() or "_пусто_", title="Краткосрочная память"))
    console.print(Panel(get_user_profile() or "_пусто_", title="Профиль пользователя"))


@memory.command("clear")
def memory_clear() -> None:
    """Очистить краткосрочную память."""
    from .memory import set_short_term
    init_db()
    if Confirm.ask("Очистить краткосрочную память?"):
        set_short_term("")
        console.print("[green]Память очищена ✓[/green]")


# ── doctor ─────────────────────────────────────────────────────────────────

@cli.command()
def doctor() -> None:
    """Проверка состояния агента."""
    config = Config.load()
    init_db()

    checks = [
        ("Конфиг", LEMON_DIR / "config.yaml", True),
        ("База памяти", LEMON_DIR / "memory.db", False),
        ("Директория скиллов", LEMON_DIR / "skills", False),
    ]

    all_ok = True
    for label, path, required in checks:
        exists = path.exists()
        status = "[green]✓[/green]" if exists else ("[red]✗[/red]" if required else "[yellow]—[/yellow]")
        console.print(f"  {status}  {label}: {path}")
        if required and not exists:
            all_ok = False

    model_ok = bool(config.model.api_key or config.model.api_base)
    console.print(f"  {'[green]✓[/green]' if model_ok else '[red]✗[/red]'}  Модель: {config.model.provider}/{config.model.model}")

    tg_ok = bool(config.telegram.bot_token)
    console.print(f"  {'[green]✓[/green]' if tg_ok else '[yellow]—[/yellow]'}  Telegram бот: {'настроен' if tg_ok else 'не настроен'}")

    if all_ok and model_ok:
        console.print("\n[bold green]Всё готово к работе! 🐱[/bold green]")
    else:
        console.print("\n[yellow]Запустите [bold]lemon setup[/bold] для завершения настройки.[/yellow]")


# ── web UI ─────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Адрес привязки")
@click.option("--port", default=8080, show_default=True, help="Порт")
@click.option("--reload", is_flag=True, default=False, help="Авторелоад (dev)")
def web(host: str, port: int, reload: bool) -> None:
    """Запустить веб-интерфейс управления агентом."""
    try:
        import uvicorn
    except ImportError:
        console.print("[red]Установите uvicorn: pip install uvicorn[standard][/red]")
        return

    # The UI reads and rewrites secrets (model api_key/api_base, Telegram bot
    # token) and can restart the service. Binding it to a non-loopback interface
    # without a token exposes all of that unauthenticated, so refuse that case.
    try:
        is_local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        is_local = host == "localhost"
    if not is_local and not os.getenv("LEMON_WEB_TOKEN"):
        console.print(
            "[red]Отказ: веб-интерфейс на внешнем адресе без аутентификации.[/red]\n"
            "UI читает и перезаписывает ключи и токен бота. Либо привяжите к localhost\n"
            "([bold]--host 127.0.0.1[/bold] + SSH-туннель), либо задайте [bold]LEMON_WEB_TOKEN=...[/bold]\n"
            "(тогда он нужен в каждом запросе: откройте UI как http://АДРЕС:ПОРТ/?token=...)."
        )
        return

    console.print(f"[bold yellow]🐱 Lemon Web UI[/bold yellow] → http://{host}:{port}")
    uvicorn.run(
        "lemon.interfaces.web_ui:app",
        host=host,
        port=port,
        reload=reload,
        log_level="warning",
    )


# ── update ─────────────────────────────────────────────────────────────────

@cli.command()
def update() -> None:
    """Обновить Lemon до последней версии."""
    import subprocess
    console.print("Обновляю через pip…")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "lemon-agent"],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        console.print("[green]Обновлено ✓[/green]")
    else:
        console.print(f"[red]Ошибка обновления:\n{result.stderr}[/red]")


if __name__ == "__main__":
    cli()
