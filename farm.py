from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import time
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
from scheduler import PRIORITY_CAMPAIGN, PRIORITY_IDLE, gate

log = logging.getLogger("farm")

PROFILES_FILE = DATA_DIR / "profiles.json"
FARM_LOG = DATA_DIR / "farm.log"


@dataclass
class ProfileRecord:
    uuid: str
    label: str
    note: str = ""
    email: str | None = None
    reddit: str | None = None


def load_profile_registry(path: Path | None = None) -> list[ProfileRecord]:
    path = path or PROFILES_FILE
    if not path.exists():
        return []
    raw: list[dict[str, Any]] = json.loads(path.read_text())
    return [ProfileRecord(uuid=p["uuid"], label=p.get("label", p["uuid"][:8]),
                          note=p.get("note", ""), email=p.get("email"),
                          reddit=p.get("reddit")) for p in raw]


def log_action(bot: str, persona: str, action: str, target: str, result: str,
               detail: str = "") -> None:
    """Append one structured single-line event to data/farm.log for /api/live."""
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = (f"{ts} | bot={bot or '-'} persona={persona or '-'} action={action} "
            f"target={target or '-'} result={result} detail={(detail or '')[:200]}")
    try:
        with FARM_LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def bot_label(bot: Any) -> str:
    return getattr(bot, "username", None) or getattr(bot, "profile_uuid", "-")[:8]


def build_bots(personas: list[Persona], profiles: list[ProfileRecord]) -> list[Any]:
    bot_classes = [RedditBot, GmailBot, TrustpilotBot, GoogleReviewBot]
    bots = []
    for i, (persona, profile) in enumerate(zip(personas, profiles)):
        cls = bot_classes[i % len(bot_classes)]
        bots.append(cls(persona, profile.uuid, username=profile.reddit or profile.email))
    return bots


_platform_bot_cache: dict[tuple[str, str], Any] = {}


def bot_for_platform(uuid: str, persona: Persona, platform: str,
                     username: str | None = None) -> Any:
    """Return a cached bot of the class matching `platform` for this profile."""
    from bots.instagram_bot import InstagramBot
    from bots.tiktok_bot import TikTokBot
    from bots.youtube_bot import YouTubeBot

    key = (uuid, platform)
    cached = _platform_bot_cache.get(key)
    if cached is not None:
        return cached
    cls_map = {"reddit": RedditBot, "gmail": GmailBot, "trustpilot": TrustpilotBot,
               "google": GoogleReviewBot, "instagram": InstagramBot,
               "tiktok": TikTokBot, "youtube": YouTubeBot}
    cls = cls_map.get(platform, RedditBot)
    bot = cls(persona, uuid, username=username)
    _platform_bot_cache[key] = bot
    return bot


async def run_bot_task(uuid: str, coro_fn: Callable[[Page], Awaitable[Any]],
                       *, keep_running: bool | None = None,
                       priority: int = PRIORITY_IDLE) -> Any:
    if keep_running is None:
        keep_running = uuid in settings.demo_uuids
    await gate.acquire(uuid, priority=priority, timeout=settings.gate_timeout_s)
    try:
        async with OctoSession(uuid, keep_running=keep_running) as ses:
            page = await ses.new_page()
            try:
                return await coro_fn(page)
            finally:
                try:
                    await page.close()
                except Exception:
                    pass
    finally:
        gate.release(uuid)


async def _queue_loop(queue: asyncio.Queue, worker_id: int,
                      sem: asyncio.Semaphore | None = None) -> None:
    while True:
        bot, task_name, coro_fn = await queue.get()
        try:
            log.info("worker%d running %s task=%s", worker_id, bot.persona.id, task_name)
            await run_bot_task(bot.profile_uuid, coro_fn)
            log.info("worker%d done %s task=%s", worker_id, bot.persona.id, task_name)
            log_action(bot_label(bot), bot.persona.name, task_name, "-",
                       "ok", "worker task complete")
        except Exception as exc:
            log.exception("worker%d bot %s task=%s failed: %s",
                          worker_id, bot.persona.id, task_name, exc)
            log_action(bot_label(bot), bot.persona.name, task_name, "-",
                       "fail", f"{type(exc).__name__}: {exc}")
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
        for bot, name, fn in tasks:
            try:
                await run_bot_task(bot.profile_uuid, fn)
                log.info("PASS %s task=%s", bot.persona.id, name)
                log_action(bot_label(bot), bot.persona.name, name, "-", "ok", "pass")
            except Exception as exc:
                log.error("FAIL %s task=%s: %s", bot.persona.id, name, exc)
                log_action(bot_label(bot), bot.persona.name, name, "-", "fail",
                           f"{type(exc).__name__}: {exc}")
        return

    queue: asyncio.Queue = asyncio.Queue()
    for bot, name, fn in tasks:
        queue.put_nowait((bot, name, fn))
    workers = [asyncio.create_task(_queue_loop(queue, i))
               for i in range(min(len(bots), settings.max_concurrent_browsers))]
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


async def _pick_reddit_thread(bot: Any, subreddit: str) -> str | None:
    rb = bot if isinstance(bot, RedditBot) else RedditBot(bot.persona, bot.profile_uuid,
                                                          username=bot.username)
    async with rb.page(keep_running=True) as page:
        await page.goto(f"https://old.reddit.com/r/{subreddit}/new/",
                        wait_until="domcontentloaded", timeout=60000)
        await bot.human_pause_long()
        links = await page.query_selector_all("a.comments")
        for link in links[:10]:
            href = await link.get_attribute("href")
            if href:
                return href
    return None


async def _execute_campaign_task_inner(bot: Any, task: dict[str, Any],
                                       campaign: Any) -> dict[str, Any]:
    from llm import compose

    action = task.get("action")
    platform = task.get("platform", "reddit")
    persona = bot.persona
    topic = campaign.target_company or campaign.prompt or "everyday UK life"
    if platform == "reddit":
        rb = bot if isinstance(bot, RedditBot) else RedditBot(bot.persona, bot.profile_uuid,
                                                              username=bot.username)
        if action == "post":
            title = compose(persona, f"a natural reddit post title about {topic}",
                            kind="post title", stance=task.get("stance", "neutral"),
                            extra=f"for r/{task.get('subreddit', 'AskUK')}")
            body = compose(persona, topic, kind="post", stance=task.get("stance", "neutral"),
                           extra=f"for r/{task.get('subreddit', 'AskUK')}")
            return await rb.run_task(lambda p: rb.create_post(p, task.get("subreddit", "AskUK"),
                                                              title, body))
        if action == "comment":
            opener = next((t for t in campaign.tasks
                           if t["task_id"] == task.get("reply_to_task")), None)
            permalink = (opener or {}).get("permalink")
            if not permalink:
                permalink = await _pick_reddit_thread(rb, task.get("subreddit", "AskUK"))
            if not permalink:
                return {"ok": False, "detail": "no thread found to comment on"}
            text = compose(persona, topic, kind="comment", stance=task.get("stance", "neutral"))
            return await rb.run_task(lambda p: rb.post_comment(p, permalink, text))
        return {"ok": False, "detail": f"unsupported reddit action {action}"}
    if platform == "trustpilot":
        from bots.trustpilot_bot import TrustpilotBot
        tp = bot if isinstance(bot, TrustpilotBot) else TrustpilotBot(persona, bot.profile_uuid,
                                                                      username=bot.username)
        text = compose(persona, f"a {task.get('stance', 'neutral')} review of {topic}",
                       kind="review", stance=task.get("stance", "neutral"))
        return await tp.run_task(lambda p: tp.write_review(p, campaign.target_company,
                                                           rating=5 if task.get("stance") != "trash" else 2,
                                                           text=text))
    if platform == "google":
        from bots.google_review_bot import GoogleReviewBot
        gb = bot if isinstance(bot, GoogleReviewBot) else GoogleReviewBot(persona, bot.profile_uuid,
                                                                          username=bot.username)
        text = compose(persona, f"a {task.get('stance', 'neutral')} review of {topic}",
                       kind="review", stance=task.get("stance", "neutral"))
        return await gb.run_task(lambda p: gb.write_review(p, campaign.target_company,
                                                           rating=5 if task.get("stance") != "trash" else 2,
                                                           text=text))
    if platform in ("instagram", "tiktok", "youtube"):
        cls = {"instagram": ("bots.instagram_bot", "InstagramBot"),
               "tiktok": ("bots.tiktok_bot", "TikTokBot"),
               "youtube": ("bots.youtube_bot", "YouTubeBot")}[platform]
        import importlib
        mod = importlib.import_module(cls[0])
        pb = getattr(mod, cls[1])(persona, bot.profile_uuid, username=bot.username)
        if action == "comment" and task.get("target_url"):
            text = compose(persona, topic, kind="comment", stance=task.get("stance", "neutral"))
            return await pb.run_task(lambda p: pb.post_comment(p, task["target_url"], text))
        if action == "follow" and task.get("target_url"):
            return await pb.run_task(lambda p: pb.follow(p, task["target_url"]))
        if action == "like" and task.get("target_url"):
            fn = pb.like_post if platform == "instagram" else pb.like_video
            return await pb.run_task(lambda p: fn(p, task["target_url"]))
        return {"ok": False, "detail": f"missing target_url for {platform} {action}"}
    return {"ok": False, "detail": f"unsupported platform {platform}"}


async def execute_campaign_task(bot: Any, task: dict[str, Any], campaign: Any) -> dict[str, Any]:
    """Run one campaign task through the bot's real profile, log it in the
    structured farm.log format, and return {ok, detail, ...}."""
    target = task.get("subreddit") or task.get("target_url") or campaign.target_company or "-"
    await gate.acquire(bot.profile_uuid, priority=PRIORITY_CAMPAIGN,
                       timeout=settings.gate_timeout_s)
    try:
        result = await _execute_campaign_task_inner(bot, task, campaign)
    except Exception as exc:
        result = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}
    finally:
        gate.release(bot.profile_uuid)
    try:
        result = await _execute_campaign_task_inner(bot, task, campaign)
    except Exception as exc:
        result = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}
    result.setdefault("ok", False)
    log_action(bot_label(bot), bot.persona.name, task.get("action", "task"), target,
               "ok" if result["ok"] else "fail", result.get("detail", ""))
    return result
