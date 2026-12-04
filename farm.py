from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable

from bots.gmail_bot import GmailBot
from bots.google_review_bot import GoogleReviewBot
from bots.reddit_bot import RedditBot
from bots.trustpilot_bot import TrustpilotBot
from config import settings, DATA_DIR
from octo_session import OctoError, OctoSession
from personas import Persona, load_or_create_personas
from playwright.async_api import Page

log = logging.getLogger("farm")

PROFILES_FILE = DATA_DIR / "profiles.json"
FARM_LOG = DATA_DIR / "farm.log"


@dataclass
class ProfileRecord:
    uuid: str
    label: str
    note: str = ""
    email: str | None = None


def load_profile_registry(path: Path | None = None) -> list[ProfileRecord]:
    path = path or PROFILES_FILE
    if not path.exists():
        return []
    raw: list[dict[str, Any]] = json.loads(path.read_text())
    return [ProfileRecord(uuid=p["uuid"], label=p.get("label", p["uuid"][:8]),
                          note=p.get("note", ""), email=p.get("email")) for p in raw]


def build_bots(personas: list[Persona], profiles: list[ProfileRecord]) -> list[Any]:
    bot_classes = [RedditBot, GmailBot, TrustpilotBot, GoogleReviewBot]
    bots = []
    for i, (persona, profile) in enumerate(zip(personas, profiles)):
        cls = bot_classes[i % len(bot_classes)]
        bots.append(cls(persona, profile.uuid, username=profile.email))
    return bots


async def run_bot_task(uuid: str, coro_fn: Callable[[Page], Awaitable[Any]],
                       *, keep_running: bool = True) -> Any:
    async with OctoSession(uuid, keep_running=keep_running) as ses:
        page = await ses.new_page()
        try:
            return await coro_fn(page)
        finally:
            try:
                await page.close()
            except Exception:
                pass


async def _queue_loop(queue: asyncio.Queue, worker_id: int, sem: asyncio.Semaphore) -> None:
    while True:
        bot, task_name, coro_fn = await queue.get()
        async with sem:
            try:
                log.info("worker%d running %s task=%s", worker_id, bot.persona.id, task_name)
                await run_bot_task(bot.profile_uuid, coro_fn)
                log.info("worker%d done %s task=%s", worker_id, bot.persona.id, task_name)
            except Exception as exc:
                log.exception("worker%d bot %s task=%s failed: %s",
                              worker_id, bot.persona.id, task_name, exc)
        queue.task_done()


def next_run_delay(bot: Any, rng: random.Random) -> float:
    if bot.persona.posting_hours:
        now_hour = random.randint(0, 23)
        candidates = bot.persona.posting_hours
        hour = rng.choice(candidates)
        offset = (hour - now_hour) % 24
        return offset * 3600.0 + rng.uniform(0, 900)
    return rng.uniform(settings.action_interval_min_s, settings.action_interval_max_s)


async def run(run_once: bool = False, max_bots: int | None = None,
              max_concurrent: int | None = None) -> None:
    profiles = load_profile_registry()
    if not profiles:
        log.error("no profiles in %s", PROFILES_FILE)
        return
    personas = load_or_create_personas(count=len(profiles))
    bots = build_bots(personas, profiles)
    if max_bots:
        bots = bots[:max_bots]

    from warmup import tick as warmup_tick
    warm_ran = await warmup_tick(bots)
    if warm_ran:
        log.info("warmup executed %d task(s) this cycle", warm_ran)

    tasks: list[tuple[Any, str, Callable[[Page], Awaitable[Any]]]] = []
    for bot in bots:
        if isinstance(bot, GmailBot):
            tasks.append((bot, "gmail_check", bot.check_login))
        elif isinstance(bot, RedditBot):
            tasks.append((bot, "reddit_login_check", lambda p, b=bot: b.is_logged_in(p)))
        elif isinstance(bot, TrustpilotBot):
            tasks.append((bot, "trustpilot_status", bot.check_login_status))
        else:
            tasks.append((bot, "google_status", bot.check_login))

    if run_once:
        sem = asyncio.Semaphore(max_concurrent or settings.max_concurrent_bots)
        for bot, name, fn in tasks:
            try:
                await run_bot_task(bot.profile_uuid, fn)
                log.info("PASS %s task=%s", bot.persona.id, name)
            except Exception as exc:
                log.error("FAIL %s task=%s: %s", bot.persona.id, name, exc)
        return

    queue: asyncio.Queue = asyncio.Queue()
    for bot, name, fn in tasks:
        queue.put_nowait((bot, name, fn))
    sem = asyncio.Semaphore(max_concurrent or settings.max_concurrent_bots)
    workers = [asyncio.create_task(_queue_loop(queue, i, sem))
               for i in range(min(len(bots), settings.max_concurrent_bots))]
    await queue.join()
    for w in workers:
        w.cancel()


async def serve() -> None:
    import uvicorn
    from server import app

    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info")
    server = uvicorn.Server(config)
    uvicorn_task = asyncio.create_task(server.serve())
    try:
        while server.should_exit is False:
            try:
                await run(run_once=True)
            except Exception:
                log.exception("farm pass failed")
            for _ in range(60):
                if server.should_exit:
                    break
                await asyncio.sleep(1)
    finally:
        server.should_exit = True
        await uvicorn_task


def setup_logging() -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        handlers.append(logging.FileHandler(FARM_LOG))
    except OSError:
        pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=handlers)


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="botfarm orchestrator")
    parser.add_argument("--once", action="store_true", help="run one pass then exit")
    parser.add_argument("--max-bots", type=int, default=None)
    parser.add_argument("--serve", action="store_true",
                        help="run the farm loop and the dashboard server in one process")
    args = parser.parse_args()
    try:
        if args.serve:
            asyncio.run(serve())
        else:
            asyncio.run(run(run_once=args.once, max_bots=args.max_bots))
    except OctoError as exc:
        log.error("octo error: %s", exc)


if __name__ == "__main__":
    main()
