"""Entry point: `python -m bot`. Webhook when a public URL is known
(Railway sets RAILWAY_PUBLIC_DOMAIN), long polling otherwise."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats

from .config import Config
from .guard import Guard
from .handlers import channel, commands, panel, publish
from .storage import Store
from .access import install_private_access
from .icons import ic
from .monitor import Monitor
from .net import PriorityGate, SafeRequests

log = logging.getLogger("bot")

COMMANDS = {
    "ar": [("panel", "لوحة التحكم"), ("health", "فحص الصحة"), ("post", "نشر آمن عبر البوت"),
           ("test", "فحص نص قبل نشره"), ("scan", "فحص صورة/فيديو (إباحي)"), ("learn", "حفظ عينة كسرة"),
           ("emergency", "وضع الطوارئ"), ("perf", "الأداء والدقة"), ("status", "حالة السيرفر"),
           ("stats", "الإحصائيات"), ("logs", "السجلات"), ("backup", "نسخة احتياطية"), ("lang", "English"),
           ("help", "المساعدة")],
    "en": [("panel", "Control panel"), ("health", "Health check"), ("post", "Publish safely via the bot"),
           ("test", "Test a text"), ("scan", "Check a picture/video (porn)"), ("learn", "Save a raid sample"),
           ("emergency", "Emergency mode"), ("perf", "Speed & accuracy"), ("status", "Server status"),
           ("stats", "Statistics"), ("logs", "Logs"), ("backup", "Backup"), ("lang", "العربية"),
           ("help", "Help")],
}


async def _safe(coro, what: str) -> None:
    try:
        await coro
    except Exception:  # noqa: BLE001 - monitoring must never kill the loop
        log.exception("%s failed", what)


async def _maintenance(guard: Guard) -> None:
    """Every 5 minutes: housekeeping, rights watchdog, identity lock (description /
    username have no service message), admin renames, daily report, health score."""
    from . import health, scanner, sentinel

    await _safe(scanner.warm(), "Media worker start")  # models loaded before the first picture arrives
    await _safe(guard.validate_channels(), "Channel validation")
    await _safe(sentinel.watch_names(guard), "Name snapshot")
    while True:
        try:
            guard.health_score = await health.score(guard) if guard.channel_ids else None
        except Exception:  # noqa: BLE001
            log.exception("Health score failed")
        await asyncio.sleep(300)
        guard.rates.gc()
        guard.store.prune()
        await _safe(guard.watch_rights(), "Rights watchdog")
        await _safe(sentinel.check_identity(guard), "Identity check")
        await _safe(sentinel.watch_names(guard), "Rename watch")
        await _safe(sentinel.daily_report_if_due(guard), "Daily report")


async def main() -> None:
    cfg = Config.load()
    logging.basicConfig(
        level=cfg.log_level, stream=sys.stdout,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    store = Store(cfg.db_path)
    if store.is_empty() and cfg.seed_path.exists():
        store.import_seed(json.loads(cfg.seed_path.read_text("utf-8")))
        log.info("Imported seed data from %s", cfg.seed_path)
    await store.start()

    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True))
    gate = PriorityGate()
    bot.session.middleware(SafeRequests(gate))
    await ic.load(bot, store.settings.get("emoji_set") or cfg.custom_emoji_set)
    guard = Guard(bot, store, cfg)
    guard.gate = gate
    guard.monitor = Monitor(guard)
    dp = Dispatcher(storage=MemoryStorage())
    dp["guard"] = guard
    install_private_access(dp)
    dp.include_routers(channel.router, panel.router, publish.router, commands.router)
    updates = dp.resolve_used_update_types()

    for lang_code, cmds in (("ar", COMMANDS["ar"]), (None, COMMANDS["en"])):
        await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in cmds],
                                  scope=BotCommandScopeAllPrivateChats(), language_code=lang_code)
    maint = asyncio.create_task(_maintenance(guard))
    watch = asyncio.create_task(guard.monitor.run())
    log.info("Protecting channels %s | owners %s | %d admins | %d words",
             list(guard.channel_ids), sorted(cfg.owner_ids), len(store.admins), len(store.words))
    try:
        if cfg.use_webhook:
            await _run_webhook(bot, dp, cfg, updates)
        else:
            await bot.delete_webhook(drop_pending_updates=False)
            log.info("Mode: long polling")
            health = await _health_server(cfg.port) if os.environ.get("PORT") else None
            try:
                await dp.start_polling(bot, allowed_updates=updates, handle_signals=True)
            finally:
                if health:
                    await health.cleanup()
    finally:
        maint.cancel()
        watch.cancel()
        await guard.drain()
        from .workers import pool

        pool.shutdown()
        await store.close()
        await bot.session.close()


async def _health_server(port: int):
    """Keeps platform health checks green while polling."""
    from aiohttp import web

    app = web.Application()
    app.router.add_get("/health", lambda _: web.Response(text="ok"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    return runner


async def _run_webhook(bot: Bot, dp: Dispatcher, cfg: Config, updates: list[str]) -> None:
    from aiohttp import web
    from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

    app = web.Application()
    app.router.add_get("/health", lambda _: web.Response(text="ok"))
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=cfg.webhook_secret).register(app, path=cfg.webhook_path)
    setup_application(app, dp, bot=bot)

    runner = web.AppRunner(app, handle_signals=True)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    await bot.set_webhook(
        cfg.webhook_base + cfg.webhook_path, secret_token=cfg.webhook_secret,
        allowed_updates=updates, drop_pending_updates=False, max_connections=40,
    )
    log.info("Mode: webhook on port %s (%s/tg/…)", cfg.port, cfg.webhook_base)
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


def run() -> None:
    try:
        import uvloop  # type: ignore[import-not-found]

        uvloop.install()
    except ImportError:
        pass
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    run()
