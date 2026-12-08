from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import time
from typing import Any

from bots.base import BaseBot
from bots.gmail_bot import GmailBot
from bots.instagram_bot import InstagramBot
from bots.reddit_bot import RedditBot
from bots.tiktok_bot import TikTokBot
from bots.youtube_bot import YouTubeBot
from accounts import imap_check, imap_daily_touch, load_accounts
from config import DATA_DIR, settings
from farm import load_profile_registry
from personas import Persona, load_or_create_personas
from playwright.async_api import Page

log = logging.getLogger("warmup")

WARMUP_FILE = DATA_DIR / "warmup.json"
READY_DAY = 14
MAX_RETRIES = 2
SAFE_SITES = ["https://www.bbc.co.uk", "https://en.wikipedia.org", "https://www.reddit.com"]
STAGES = ("settle", "seed", "soft", "ready")
GENERIC_COMMENTS = [
    "yeah this is spot on tbh",
    "fair point, never thought of it like that",
    "same here, happened to me last month",
    "this needs to be higher up",
    "agree with this completely",
    "honestly this is the right answer",
]
INTEREST_SUBS = {
    "football": "soccer", "cooking": "cooking", "gardening": "gardening",
    "runing": "running", "running": "running", "history podcasts": "history",
    "DIY": "DIY", "gaming": "gaming", "wild swimming": "swimming",
    "baking": "Baking", "birdwatching": "birding", "motorbikes": "motorcycles",
    "knitting": "knitting", "photography": "photography", "pub quizzes": "quiztime",
    "car boot sales": "AskUK", "true crime": "TrueCrime", "fishing": "Fishing",
    "real ale": "realale",
}


def stage_for_day(day: int) -> str:
    if day <= 2:
        return "settle"
    if day <= 7:
        return "seed"
    if day <= 13:
        return "soft"
    return "ready"


def load_state(path: Any = None) -> dict[str, dict[str, Any]]:
    p = path or WARMUP_FILE
    if not p.exists():
        return {}
    return json.loads(p.read_text())


def save_state(state: dict[str, dict[str, Any]], path: Any = None) -> None:
    p = path or WARMUP_FILE
    p.write_text(json.dumps(state, indent=2))


def get_warm_state(uuid: str) -> dict[str, Any]:
    st = load_state().get(uuid, {})
    day = _current_day(st)
    stage = stage_for_day(day)
    return {
        "uuid": uuid,
        "started": bool(st),
        "day": day,
        "stage": stage,
        "warm": stage == "ready",
        "progress_pct": min(100, round(day / READY_DAY * 100)),
        "history_tail": st.get("history", [])[-5:],
    }


def _current_day(st: dict[str, Any], now: float | None = None) -> int:
    start = st.get("start_ts")
    if not start:
        return 0
    return int(((now or time.time()) - start) // 86400)


def _record(st: dict[str, Any], event: str, detail: str = "") -> None:
    st.setdefault("history", []).append(
        {"ts": round(time.time(), 1), "event": event, "detail": detail[:200]})


class WarmupPlanner:
    def __init__(self, bots: list[tuple[str, Persona]], state: dict[str, dict[str, Any]] | None = None,
                 rng: random.Random | None = None) -> None:
        self.bots = bots
        self.state = state if state is not None else load_state()
        self.rng = rng or random.Random()

    def _ensure_account(self, uuid: str, persona: Persona, now: float | None = None) -> dict[str, Any]:
        st = self.state.setdefault(uuid, {})
        if not st.get("start_ts"):
            st["start_ts"] = now or time.time()
            st["persona"] = persona.id
            _record(st, "warmup_started", persona.id)
        return st

    def _today_windows(self, st: dict[str, Any], persona: Persona,
                       day: int) -> list[float]:
        key = f"day{day}"
        windows = st.get("windows", {}).get(key)
        if windows:
            return windows
        hours = persona.posting_hours or [9, 13, 19]
        n = self.rng.randint(2, 4)
        picks = self.rng.sample(hours, min(n, len(hours)))
        windows = sorted(h * 3600.0 + self.rng.uniform(0, 3300) for h in picks)
        st.setdefault("windows", {})[key] = [round(w, 1) for w in windows]
        return windows

    def _actions_for_stage(self, stage: str, persona: Persona) -> list[str]:
        if stage == "settle":
            acts = ["gmail_login_check", "gmail_read_mail", "light_browse"]
            if self.rng.random() < 0.4:
                acts.append("instagram_browse")
            if self.rng.random() < 0.4:
                acts.append("tiktok_watch")
            if self.rng.random() < 0.5:
                acts.append("youtube_watch")
        elif stage == "seed":
            acts = ["gmail_activity", "reddit_browse"]
            if self.rng.random() < 0.7:
                acts.append("reddit_upvote")
            if self.rng.random() < 0.5:
                acts.append("instagram_like")
            if self.rng.random() < 0.5:
                acts.append("tiktok_like")
            if self.rng.random() < 0.5:
                acts.append("youtube_like")
        elif stage == "soft":
            acts = ["reddit_browse"]
            if self.rng.random() < 0.8:
                acts.append("reddit_comment")
            acts.append("gmail_soft")
            if self.rng.random() < 0.6:
                acts.append("instagram_follow")
            if self.rng.random() < 0.2:
                acts.append("instagram_comment")
            if self.rng.random() < 0.6:
                acts.append("tiktok_follow")
            if self.rng.random() < 0.6:
                acts.append("youtube_subscribe")
        else:
            acts = []
        return acts

    def plan(self, now: float | None = None) -> list[dict[str, Any]]:
        now = now or time.time()
        midnight = now - (now % 86400)
        tasks: list[dict[str, Any]] = []
        for uuid, persona in self.bots:
            st = self._ensure_account(uuid, persona, now)
            day = _current_day(st, now)
            if st.get("last_day") != day:
                st["last_day"] = day
                st["done_today"] = []
                st["windows"] = {}
                st["fails"] = {}
            prev_stage = st.get("stage")
            stage = stage_for_day(day)
            if prev_stage != stage:
                st["stage"] = stage
                _record(st, "stage_transition", f"{prev_stage}->{stage} day={day}")
            if stage == "ready":
                st["warm"] = True
                continue
            done_keys = {d["key"] for d in st.get("done_today", []) if d.get("day") == day}
            for w_idx, w_off in enumerate(self._today_windows(st, persona, day)):
                due_at = midnight + w_off
                if due_at > now:
                    continue
                for act in self._actions_for_stage(stage, persona):
                    key = f"day{day}:w{w_idx}:{act}"
                    if key in done_keys or st.get("fails", {}).get(key, 0) > MAX_RETRIES:
                        continue
                    mode = settings.gmail_mode if act.startswith("gmail") else "browser"
                    tasks.append({"uuid": uuid, "persona_id": persona.id, "action": act,
                                  "mode": mode, "platform": _platform_for_action(act),
                                  "day": day, "window": w_idx, "key": key,
                                  "scheduled_at": due_at, "stage": stage})
        tasks.sort(key=lambda t: t["scheduled_at"])
        return tasks

    def mark_done(self, uuid: str, task: dict[str, Any], ok: bool, detail: str = "") -> None:
        st = self.state.setdefault(uuid, {})
        st.setdefault("done_today", []).append({"day": task["day"], "key": task["key"]})
        if not ok:
            fails = st.setdefault("fails", {})
            fails[task["key"]] = fails.get(task["key"], 0) + 1
        _record(st, f"{'ok' if ok else 'fail'}:{task['action']}", detail)
        save_state(self.state)

    def persist(self) -> None:
        save_state(self.state)


async def _light_browse(bot: BaseBot, page: Page) -> str:
    site = bot.rng.choice(SAFE_SITES)
    await page.goto(site, wait_until="domcontentloaded", timeout=60000)
    await bot.human_pause_long()
    await bot.random_scroll(page)
    await bot.maybe_stumble(page, chance=0.5)
    return site


async def _gmail_read_mail(bot: GmailBot, page: Page) -> str:
    n = bot.rng.randint(2, 4)
    mails = await bot.open_mail(page, n=n)
    opened = 0
    for i in range(min(n, len(mails))):
        try:
            rows = await page.query_selector_all("table tr.zA")
            if i >= len(rows):
                break
            await rows[i].click()
            await bot.human_pause_long()
            await page.keyboard.press("Escape")
            await bot.human_pause()
            opened += 1
        except Exception:
            continue
    return f"listed={len(mails)} opened={opened}"


async def _gmail_activity(bot: GmailBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await page.goto(bot.MAIL_URL, wait_until="domcontentloaded", timeout=60000)
    await asyncio.sleep(3.0)
    action = bot.rng.choice(["star", "archive", "search"])
    try:
        if action == "search":
            q = bot.rng.choice(["newsletter", "delivery", "account", "weather"])
            await bot.human_type(page, "input[name='q']", q)
            await page.keyboard.press("Enter")
            await asyncio.sleep(3.0)
            await bot.random_scroll(page, times=1)
        else:
            row = await page.query_selector("table tr.zA")
            if not row:
                return "no rows"
            await row.hover()
            if action == "star":
                star = await row.query_selector("td.zE span, .zk")
                if star:
                    await star.click()
            else:
                btn = await page.query_selector("div[aria-label*='Archive'], .arT")
                if btn:
                    await btn.click()
            await asyncio.sleep(1.5)
        return action
    except Exception as exc:
        return f"{action}-failed:{exc}"[:120]


async def _gmail_soft(bot: GmailBot, page: Page) -> str:
    if bot.rng.random() < 0.5:
        await bot.ensure_logged_in(page)
        await page.goto(bot.MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        rows = await page.query_selector_all("table tr.zA")
        for row in rows[:3]:
            try:
                await row.click()
                await bot.human_pause_long()
                await page.keyboard.press("Escape")
                await bot.human_pause()
                break
            except Exception:
                continue
        return "open_promo"
    await bot.ensure_logged_in(page)
    await page.goto("https://mail.google.com/mail/u/0/#compose", wait_until="domcontentloaded", timeout=60000)
    await asyncio.sleep(4.0)
    to = await page.query_selector("textarea[name='to'], input[name='to']")
    body = await page.query_selector("div[aria-label*='Body'], div[role='textbox'][g_editable='true']")
    subject = await page.query_selector("input[name='subjectbox']")
    if not (to and body):
        return "compose-not-found"
    await bot.type_into(page, to, bot.username or bot.persona.name.split()[0].lower() + "@gmail.com")
    if subject:
        await bot.type_into(page, subject, "quick note")
    await bot.type_into(page, body, bot.rng.choice(
        ["just checking this sends ok", "test note to self, ignore", "hi me, ignore this"]))
    btn = await page.query_selector("div[aria-label*='Save'], div[role='button'][aria-label*='Save']")
    if btn:
        await btn.click()
        await asyncio.sleep(2.0)
    return "draft_saved"


def _interest_subs(persona: Persona) -> list[str]:
    subs = ["AskReddit", "AskUK"]
    for it in persona.interests[:2]:
        subs.append(INTEREST_SUBS.get(it, it.replace(" ", "")))
    return subs


async def _reddit_browse(bot: RedditBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    subs = _interest_subs(bot.persona)
    sub = bot.rng.choice(subs)
    await page.goto(f"https://old.reddit.com/r/{sub}/", wait_until="domcontentloaded", timeout=60000)
    await bot.human_pause_long()
    await bot.random_scroll(page, times=bot.rng.randint(2, 5))
    await bot.maybe_stumble(page, chance=0.4)
    return f"r/{sub}"


async def _reddit_upvote(bot: RedditBot, page: Page) -> str:
    await _reddit_browse(bot, page)
    n = bot.rng.randint(1, 3)
    ups = 0
    arrows = await page.query_selector_all("div.arrow.up")
    if arrows:
        start = bot.rng.randint(0, max(0, len(arrows) - n - 1)) if len(arrows) > n else 0
        for arrow in arrows[start:start + n]:
            try:
                await arrow.scroll_into_view_if_needed()
                await bot.human_pause()
                await arrow.click()
                ups += 1
                await bot.human_pause_long()
            except Exception:
                continue
    return f"upvoted={ups}"


async def _reddit_comment(bot: RedditBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    sub = bot.rng.choice(["AskReddit", "AskUK"])
    await page.goto(f"https://old.reddit.com/r/{sub}/", wait_until="domcontentloaded", timeout=60000)
    await bot.human_pause_long()
    links = await page.query_selector_all("a.comments")
    if not links:
        return "no-threads"
    link = bot.rng.choice(links[:10])
    permalink = await link.get_attribute("href")
    if not permalink:
        return "no-permalink"
    text = bot.rng.choice(GENERIC_COMMENTS)
    result = await bot.post_comment(page, permalink, text)
    return f"r/{sub}:{result['status']}"


async def _instagram_browse(bot: InstagramBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await page.goto("https://www.instagram.com/explore/", wait_until="domcontentloaded",
                    timeout=60000)
    await bot.human_pause_long()
    await bot.random_scroll(page, times=bot.rng.randint(2, 4))
    await bot.maybe_stumble(page, chance=0.4)
    return "explored"


async def _instagram_like(bot: InstagramBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await page.goto("https://www.instagram.com/explore/", wait_until="domcontentloaded",
                    timeout=60000)
    await bot.human_pause_long()
    cards = await page.query_selector_all("a[href*='/p/']")
    if not cards:
        return "no-posts"
    target = bot.rng.choice(cards[:12])
    href = await target.get_attribute("href")
    result = await bot.like_post(page, f"https://www.instagram.com{href}" if href else
                                 "https://www.instagram.com/explore/")
    return result["status"]


async def _instagram_follow(bot: InstagramBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    handle = bot.rng.choice(["NationalGridUK", "bbcweather", "uktripadvisor",
                             "visitbritain", "pubandkitchen"])
    result = await bot.follow(page, handle)
    return f"{handle}:{result['status']}"


async def _instagram_comment(bot: InstagramBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await page.goto("https://www.instagram.com/explore/", wait_until="domcontentloaded",
                    timeout=60000)
    cards = await page.query_selector_all("a[href*='/p/']")
    if not cards:
        return "no-posts"
    target = bot.rng.choice(cards[:10])
    href = await target.get_attribute("href")
    if not href:
        return "no-href"
    try:
        result = await bot.post_comment(page, f"https://www.instagram.com{href}",
                                        bot.rng.choice(GENERIC_COMMENTS))
        return f"comment:{result['status']}"
    except Exception as exc:
        return f"comment-failed:{str(exc)[:80]}"


async def _tiktok_watch(bot: TikTokBot, page: Page) -> str:
    n = bot.rng.randint(2, 5)
    result = await bot.watch_feed(page, n=n)
    return f"watched={result['count']}"


async def _tiktok_like(bot: TikTokBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await bot.watch_feed(page, n=bot.rng.randint(1, 3))
    btn = await page.query_selector("[data-e2e='like-button']")
    if not btn:
        return "like-button-not-found"
    await btn.click(timeout=8000)
    await asyncio.sleep(2.0)
    return "liked"


async def _tiktok_follow(bot: TikTokBot, page: Page) -> str:
    await bot.ensure_logged_in(page)
    await page.goto("https://www.tiktok.com/foryou", wait_until="domcontentloaded",
                    timeout=60000)
    await bot.human_pause_long()
    link = await page.query_selector("a[href^='/@'] img")
    if not link:
        return "no-creators"
    href = await (await page.query_selector("a[href^='/@']") or link).get_attribute("href")
    if not href:
        return "no-href"
    result = await bot.follow(page, href)
    return f"{href}:{result['status']}"


async def _youtube_watch(bot: YouTubeBot, page: Page) -> str:
    await page.goto("https://www.youtube.com", wait_until="domcontentloaded", timeout=60000)
    await asyncio.sleep(4.0)
    link = await page.query_selector("ytd-rich-item-renderer a#video-title-link, a#video-title")
    if not link:
        return "no-videos"
    href = await link.get_attribute("href")
    if not href:
        return "no-href"
    result = await bot.watch_video(page, f"https://www.youtube.com{href}",
                                   seconds=bot.rng.randint(45, 150))
    return f"watched {result['seconds']}s"


async def _youtube_like(bot: YouTubeBot, page: Page) -> str:
    try:
        logged = await bot.check_youtube_via_google(page)
    except Exception as exc:
        return f"sso-failed:{str(exc)[:80]}"
    if not logged["logged_in"]:
        return "not-signed-in-via-google"
    await page.goto("https://www.youtube.com", wait_until="domcontentloaded", timeout=60000)
    link = await page.query_selector("ytd-rich-item-renderer a#video-title-link, a#video-title")
    if not link:
        return "no-videos"
    href = await link.get_attribute("href")
    if not href:
        return "no-href"
    result = await bot.like_video(page, f"https://www.youtube.com{href}")
    return result["status"]


async def _youtube_subscribe(bot: YouTubeBot, page: Page) -> str:
    try:
        logged = await bot.check_youtube_via_google(page)
    except Exception as exc:
        return f"sso-failed:{str(exc)[:80]}"
    if not logged["logged_in"]:
        return "not-signed-in-via-google"
    await page.goto("https://www.youtube.com/feed/subscriptions", wait_until="domcontentloaded",
                    timeout=60000)
    await bot.human_pause_long()
    channel = await page.query_selector("ytd-channel-renderer a#main-link, a[href^='/@']")
    if not channel:
        return "no-channels"
    href = await channel.get_attribute("href")
    if not href:
        return "no-href"
    result = await bot.subscribe(page, f"https://www.youtube.com{href}")
    return f"{result['status']}"


EXECUTORS = {
    "gmail_login_check": lambda bot, page: bot.check_login(page),
    "gmail_read_mail": _gmail_read_mail,
    "light_browse": _light_browse,
    "gmail_activity": _gmail_activity,
    "gmail_soft": _gmail_soft,
    "reddit_browse": _reddit_browse,
    "reddit_upvote": _reddit_upvote,
    "reddit_comment": _reddit_comment,
    "instagram_browse": _instagram_browse,
    "instagram_like": _instagram_like,
    "instagram_follow": _instagram_follow,
    "instagram_comment": _instagram_comment,
    "tiktok_watch": _tiktok_watch,
    "tiktok_like": _tiktok_like,
    "tiktok_follow": _tiktok_follow,
    "youtube_watch": _youtube_watch,
    "youtube_like": _youtube_like,
    "youtube_subscribe": _youtube_subscribe,
}

ACTION_PLATFORM = {
    "gmail_login_check": "gmail",
    "gmail_read_mail": "gmail",
    "reddit_browse": "reddit",
    "reddit_upvote": "reddit",
    "reddit_comment": "reddit",
    "instagram_browse": "instagram", "instagram_like": "instagram",
    "instagram_follow": "instagram", "instagram_comment": "instagram",
    "tiktok_watch": "tiktok", "tiktok_like": "tiktok", "tiktok_follow": "tiktok",
    "youtube_watch": "youtube", "youtube_like": "youtube",
    "youtube_subscribe": "youtube",
}


def _platform_for_action(act: str) -> str:
    return ACTION_PLATFORM.get(act, "")


_proxy_lock = asyncio.Lock()
_busy_uuids: set[str] = set()
_imap_lookup: dict[str, tuple[str, str]] | None = None


def _imap_creds(email: str) -> tuple[str, str] | None:
    global _imap_lookup
    if _imap_lookup is None:
        _imap_lookup = {a.email: (a.email, a.imap_pass) for a in load_accounts() if a.imap_pass}
    return _imap_lookup.get((email or "").lower())


def _run_gmail_imap(bot: BaseBot, action: str) -> dict[str, Any]:
    if not (bot.username or ""):
        return {"ok": True, "detail": "skip: no gmail account linked to profile"}
    creds = _imap_creds(bot.username or "")
    if not creds:
        return {"ok": True, "detail": "skip: no creds"}
    email, app_password = creds
    if action == "gmail_login_check":
        ok, detail = imap_check(email, app_password)
        return {"ok": ok, "detail": detail if ok else f"imap fail: {detail}"}
    try:
        ok, subjects = imap_daily_touch(email, app_password)
    except Exception as exc:
        return {"ok": False, "detail": f"imap error: {type(exc).__name__}: {exc}"[:200]}
    if not ok:
        return {"ok": False, "detail": "imap touch failed"}
    return {"ok": True, "detail": f"inbox subjects={len(subjects)}" +
            (f" last={subjects[-1][:40]!r}" if subjects else "")}


PLATFORM_BOT_TYPES = {
    "instagram": InstagramBot,
    "tiktok": TikTokBot,
    "youtube": YouTubeBot,
    "reddit": RedditBot,
    "gmail": GmailBot,
}


async def execute_task(task: dict[str, Any], bot: BaseBot, *, dry: bool = False) -> dict[str, Any]:
    action = task["action"]
    fn = EXECUTORS.get(action)
    if fn is None:
        return {"ok": False, "detail": f"unknown action {action}"}
    platform = task.get("platform") or _platform_for_action(action)
    if platform and not isinstance(bot, PLATFORM_BOT_TYPES.get(platform, BaseBot)):
        return {"ok": True, "detail": f"skip: bot is not a {platform} bot"}
    if dry:
        log.info("[dry] %s %s stage=%s day=%s mode=%s", bot.persona.id, action,
                 task["stage"], task["day"], task.get("mode", "browser"))
        return {"ok": True, "dry": True, "detail": "dry-run"}
    if action.startswith("gmail") and task.get("mode") != "imap" and not (bot.username or ""):
        return {"ok": True, "detail": "skip: no gmail account linked to profile"}
    if task.get("mode") == "imap" and action.startswith("gmail"):
        try:
            return _run_gmail_imap(bot, action)
        except Exception as exc:
            return {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:200]}
    async with _proxy_lock:
        _busy_uuids.add(bot.profile_uuid)
        try:
            async with bot.page(keep_running=True) as page:
                detail = str(await fn(bot, page))
            return {"ok": True, "detail": detail}
        except Exception as exc:
            return {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:200]}
        finally:
            _busy_uuids.discard(bot.profile_uuid)


async def run_warmup_cycle(bots: list[Any], *, dry: bool = False) -> int:
    pairs = [(b.profile_uuid, b.persona) for b in bots]
    planner = WarmupPlanner(pairs)
    by_uuid = {b.profile_uuid: b for b in bots}
    tasks = planner.plan()
    if not tasks:
        return 0
    executed = 0
    for task in tasks:
        base_bot = by_uuid.get(task["uuid"])
        if base_bot is None:
            continue
        bot = base_bot
        platform = task.get("platform") or _platform_for_action(task["action"])
        if platform and not isinstance(bot, PLATFORM_BOT_TYPES.get(platform, BaseBot)):
            from farm import bot_for_platform
            bot = bot_for_platform(task["uuid"], base_bot.persona, platform,
                                   username=base_bot.username)
        result = await execute_task(task, bot, dry=dry)
        planner.mark_done(task["uuid"], task, result["ok"], result.get("detail", ""))
        executed += 1
        from farm import bot_label, log_action
        log_action(bot_label(bot), bot.persona.name, task["action"],
                   task.get("platform") or "-", "ok" if result["ok"] else "fail",
                   result.get("detail", ""))
        log.info("warmup %s %s -> %s", task["uuid"][:8], task["action"], result.get("detail", ""))
        if not dry:
            await asyncio.sleep(random.uniform(20, 90))
    planner.persist()
    return executed


async def tick(bots: list[Any], *, dry: bool = False) -> int:
    try:
        return await run_warmup_cycle(bots, dry=dry)
    except Exception:
        log.exception("warmup cycle failed")
        return 0


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="warm-up pipeline")
    parser.add_argument("--dry", action="store_true", help="plan only, skip Octo/browser")
    args = parser.parse_args()

    profiles = load_profile_registry()
    personas = load_or_create_personas(count=max(1, len(profiles)))
    if not profiles:
        log.error("no profiles registered")
        return

    from farm import build_bots
    bots = build_bots(personas, profiles)
    for p, persona in zip(profiles, personas):
        st = get_warm_state(p.uuid)
        log.info("%s %s: day=%s stage=%s warm=%s", p.label, p.uuid[:8], st["day"], st["stage"], st["warm"])

    planner = WarmupPlanner([(b.profile_uuid, b.persona) for b in bots])
    tasks = planner.plan()
    planner.persist()
    log.info("planned %d due warmup task(s) for today", len(tasks))
    for t in tasks:
        log.info("  plan: %s %s at %s (stage=%s day=%s)",
                 t["uuid"][:8], t["action"],
                 time.strftime("%H:%M", time.localtime(t["scheduled_at"])), t["stage"], t["day"])
    if not args.dry:
        import asyncio
        asyncio.run(run_warmup_cycle(bots, dry=False))


if __name__ == "__main__":
    main()
