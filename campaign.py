from __future__ import annotations

import json
import random
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from config import settings

VALID_STANCES = ("hype", "trash", "neutral")
DEFAULT_SUBREDDITS = {
    "uk": ["AskUK", "britishproblems", "CasualUK", "unitedkingdom"],
    "general": ["AskReddit", "comments", "casualconversations"],
}


@dataclass
class Campaign:
    id: str
    prompt: str = ""
    target_company: str = ""
    stance: str = "neutral"
    platforms: list[str] = field(default_factory=lambda: ["reddit"])
    posts_per_bot: int = 3
    days: int = 7
    target_urls: list[str] = field(default_factory=list)
    status: str = "planned"
    created_at: float = field(default_factory=time.time)
    tasks: list[dict[str, Any]] = field(default_factory=list)
    # legacy fields tolerated on load
    volume: int = 0
    duration_hours: float = 0.0


def save_campaigns(campaigns: list[Campaign], path: Path | None = None) -> None:
    path = path or settings.campaigns_file
    path.write_text(json.dumps([asdict(c) for c in campaigns], indent=2))


def load_campaigns(path: Path | None = None) -> list[Campaign]:
    path = path or settings.campaigns_file
    if not path.exists():
        return []
    campaigns = []
    for c in json.loads(path.read_text()):
        known = {f for f in Campaign.__dataclass_fields__}
        campaigns.append(Campaign(**{k: v for k, v in c.items() if k in known}))
    return campaigns


def get_campaign(campaign_id: str, path: Path | None = None) -> Campaign | None:
    for c in load_campaigns(path):
        if c.id == campaign_id:
            return c
    return None


def update_campaign(campaign: Campaign, path: Path | None = None) -> None:
    campaigns = load_campaigns(path)
    for i, c in enumerate(campaigns):
        if c.id == campaign.id:
            campaigns[i] = campaign
            break
    save_campaigns(campaigns)


MIN_SUB_GAP_S = 4 * 3600.0      # min gap between any two bots' posts in same subreddit
REPLY_MIN_S = 2 * 3600.0        # convo replies spread 2-24h after opener
REPLY_MAX_S = 24 * 3600.0
MAX_BOTS_PER_THREAD = 2


def _day_of(ts: float) -> int:
    return int(ts // 86400)


def _last_bot_sub(campaign: Campaign, bot_id: str, exclude_task: str | None = None,
                  before: float | None = None) -> str | None:
    subs = [(t["scheduled_at"], t.get("subreddit")) for t in campaign.tasks
            if t.get("bot_id") == bot_id and t.get("action") == "post" and t.get("subreddit")
            and t["task_id"] != exclude_task
            and (before is None or t["scheduled_at"] <= before)]
    return subs[-1][1] if subs else None


def checks(campaign: Campaign, new_task: dict[str, Any], now: float | None = None) -> list[str]:
    """Leo's pacing rules — call before scheduling/executing a task.
    Returns violation strings; empty list = OK to post."""
    violations: list[str] = []
    now = now or time.time()
    tasks = [t for t in campaign.tasks if t is not new_task]
    bot = new_task.get("bot_id")
    sub = new_task.get("subreddit")
    when = new_task.get("scheduled_at", now)

    if new_task.get("action") == "post":
        # one post per account per day
        for t in tasks:
            if (t.get("bot_id") == bot and t.get("action") == "post"
                    and not t.get("done", False) and _day_of(t["scheduled_at"]) == _day_of(when)):
                violations.append("one-post-per-account-per-day")
                break
        # min 4h gap between any two bots' posts in same subreddit
        for t in tasks:
            if (t.get("action") == "post" and t.get("subreddit") == sub
                    and not t.get("done", False) and abs(t["scheduled_at"] - when) < MIN_SUB_GAP_S):
                violations.append("sub-gap-4h")
                break
        # avoid same subreddit twice in a row per bot
        if sub and sub == _last_bot_sub(campaign, bot, exclude_task=new_task.get("task_id"),
                                        before=when):
            violations.append("same-subreddit-twice-in-a-row")
    else:
        # replies: spread 2-24h from their opener
        opener_task = next((t for t in tasks if t["task_id"] == new_task.get("reply_to_task")), None)
        if opener_task:
            gap = when - opener_task["scheduled_at"]
            if not (REPLY_MIN_S <= gap <= REPLY_MAX_S):
                violations.append(f"reply-window-2-24h(gap={gap / 3600:.1f}h)")

    # per-thread max 2 bots ever
    conv = new_task.get("conversation_id")
    if conv:
        thread_bots = {t["bot_id"] for t in tasks if t.get("conversation_id") == conv}
        thread_bots.add(bot)
        if len(thread_bots) > MAX_BOTS_PER_THREAD:
            violations.append("thread-max-2-bots")
    return violations


def _topic_keywords(prompt: str, target: str) -> list[str]:
    stop = {"a", "an", "the", "for", "about", "with", "and", "or", "to", "of", "in",
            "on", "is", "are", "my", "our", "make", "make", "posts", "post", "reviews"}
    words = re.findall(r"[a-z]{3,}", (prompt + " " + target).lower())
    return [w for w in words if w not in stop][:8]


def pick_subreddits(prompt: str, target: str, n: int, rng: random.Random) -> list[str]:
    """LLM subreddit suggestion with template fallback."""
    try:
        from llm import get_llm
        llm = get_llm()
        resp = llm.complete(
            f"Topic: {prompt or target}. Suggest {n} real English-language subreddits "
            f"relevant to this topic where ordinary people discuss it. "
            f"Reply with only comma-separated subreddit names without r/ prefix.",
            max_tokens=100, temperature=0.4)
        subs = [s.strip().lstrip("r/").split()[0] for s in resp.split(",")]
        subs = [s for s in subs if s and re.fullmatch(r"[A-Za-z0-9_]{2,25}", s)]
        if len(subs) >= max(1, n // 2):
            return list(dict.fromkeys(subs))[:n]
    except Exception:
        pass
    base = DEFAULT_SUBREDDITS["uk"] + DEFAULT_SUBREDDITS["general"]
    keywords = _topic_keywords(prompt, target)
    candidates = [k + "s" for k in keywords[:2]] + base
    return list(dict.fromkeys(candidates))[:n]


def _expand_reddit(campaign: Campaign, bot_ids: list[str], rng: random.Random) -> list[dict[str, Any]]:
    """Pacing-aware expansion (Leo's rules): one post per account per day,
    min 4h between any two bots' posts in the same subreddit, max 2 bots per
    thread, replies 2-24h after opener, no same subreddit twice in a row."""
    subs = pick_subreddits(campaign.prompt, campaign.target_company,
                           max(3, campaign.posts_per_bot + 2), rng)
    tasks: list[dict[str, Any]] = []
    start_day = _day_of(campaign.created_at)
    total_posts = campaign.posts_per_bot * max(1, len(bot_ids))

    last_sub: dict[str, str | None] = {}
    posts_done = 0
    day = 0
    conv_id = 0
    # cap threads per bot at posts_per_bot; per-thread max 2 bots
    bot_posts: dict[str, int] = {b: 0 for b in bot_ids}
    while posts_done < total_posts and day < campaign.days * 3:
        midnight = (start_day + day) * 86400.0
        # pick today's (bot, sub) pairs; a bot posts at most once today
        todays: list[tuple[str, str]] = []
        used_subs_today: list[tuple[str, str]] = []  # (sub, iso-time placeholder)
        for bot in bot_ids:
            if bot_posts[bot] >= campaign.posts_per_bot or rng.random() < 0.2:
                continue
            options = [s for s in subs if s != last_sub.get(bot)] or subs
            todays.append((bot, options[rng.randrange(len(options))]))
        if not todays:
            day += 1
            continue
        # assign times: >=4h apart for same-sub, one post per bot/day by construction
        taken: list[tuple[str, float]] = []
        for bot, sub in todays:
            floor = campaign.created_at + len(taken) * rng.uniform(300, 1800)
            when = None
            for _ in range(60):
                cand = max(midnight + rng.uniform(6 * 3600, 22 * 3600), floor)
                if all(abs(cand - t) >= MIN_SUB_GAP_S for s, t in taken if s == sub):
                    when = cand
                    break
            if when is None:
                # fall back: push past every same-sub task already taken today
                when = floor
                for t in sorted(t for s, t in taken if s == sub):
                    if abs(when - t) < MIN_SUB_GAP_S:
                        when = t + MIN_SUB_GAP_S + rng.uniform(60, 600)
            taken.append((sub, when))
            conv_id += 1
            thread_bots = [bot]
            task = {
                "task_id": f"{campaign.id}_r{conv_id:04d}",
                "platform": "reddit",
                "bot_id": bot,
                "action": "post",
                "subreddit": sub,
                "conversation_id": f"{campaign.id}_c{conv_id:03d}",
                "stance": campaign.stance,
                "scheduled_at": round(when, 1),
                "done": False,
            }
            tasks.append(task)
            last_sub[bot] = sub
            bot_posts[bot] += 1
            posts_done += 1
            # replies from other bots, spread 2-24h, max 1 reactor (thread cap 2)
            reactors = [b for b in bot_ids if b != bot]
            rng.shuffle(reactors)
            for reactor in reactors[:1]:
                if rng.random() < 0.4:
                    continue
                tasks.append({
                    "task_id": f"{campaign.id}_r{conv_id:04d}x",
                    "platform": "reddit",
                    "bot_id": reactor,
                    "action": "comment",
                    "subreddit": sub,
                    "conversation_id": task["conversation_id"],
                    "reply_to_task": task["task_id"],
                    "stance": campaign.stance,
                    "scheduled_at": round(when + rng.uniform(REPLY_MIN_S, REPLY_MAX_S), 1),
                    "done": False,
                })
        day += 1
    return tasks


def _expand_generic(campaign: Campaign, bot_ids: list[str], platform: str,
                    rng: random.Random) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    span = campaign.days * 86400.0
    n_bots = max(1, len(bot_ids))
    total = campaign.posts_per_bot * n_bots
    for bot_idx, bot in enumerate(bot_ids):
        for p in range(campaign.posts_per_bot):
            when = campaign.created_at + rng.uniform(0, span)
            tasks.append({
                "task_id": f"{campaign.id}_{platform[:3]}{bot_idx:03d}_{p:03d}",
                "platform": platform,
                "bot_id": bot,
                "action": "review" if platform in ("trustpilot", "google") else "post",
                "stance": campaign.stance,
                "scheduled_at": when,
                "done": False,
            })
    return tasks


def _expand_social(campaign: Campaign, bot_ids: list[str], platform: str,
                   rng: random.Random) -> list[dict[str, Any]]:
    """instagram/tiktok/youtube: follow/like/comment task types with caps.
    Comments need a target URL (from campaign.target_urls)."""
    tasks: list[dict[str, Any]] = []
    span = campaign.days * 86400.0
    urls = list(campaign.target_urls)
    for bot_idx, bot in enumerate(bot_ids):
        comments = min(campaign.posts_per_bot, len(urls))
        actions: list[str] = ["comment"] * comments
        while len(actions) < campaign.posts_per_bot:
            actions.append(rng.choice(["follow", "like"]))
        rng.shuffle(actions)
        used_urls: set[str] = set()
        for p, action in enumerate(actions):
            when = campaign.created_at + rng.uniform(0, span)
            task: dict[str, Any] = {
                "task_id": f"{campaign.id}_{platform[:3]}{bot_idx:03d}_{p:03d}",
                "platform": platform,
                "bot_id": bot,
                "action": action,
                "stance": campaign.stance,
                "scheduled_at": when,
                "done": False,
            }
            if action == "comment":
                avail = [u for u in urls if u not in used_urls] or urls
                url = rng.choice(avail)
                used_urls.add(url)
                task["target_url"] = url
            tasks.append(task)
    return tasks


def expand_campaign(campaign: Campaign, bot_ids: list[str],
                    rng: random.Random | None = None) -> Campaign:
    rng = rng or random.Random(campaign.id)
    tasks: list[dict[str, Any]] = []
    for platform in campaign.platforms:
        if platform == "reddit":
            tasks.extend(_expand_reddit(campaign, bot_ids, rng))
        elif platform in ("instagram", "tiktok", "youtube"):
            tasks.extend(_expand_social(campaign, bot_ids, platform, rng))
        else:
            tasks.extend(_expand_generic(campaign, bot_ids, platform, rng))
    tasks.sort(key=lambda t: t["scheduled_at"])
    campaign.tasks = tasks
    campaign.status = "planned"
    return campaign


def create_campaign(prompt: str, target_company: str, stance: str,
                    platforms: list[str], posts_per_bot: int, days: int,
                    bot_ids: list[str] | None = None,
                    target_urls: list[str] | None = None) -> Campaign:
    if stance not in VALID_STANCES:
        raise ValueError(f"stance must be one of {VALID_STANCES}, got {stance}")
    if not platforms:
        raise ValueError("at least one platform required")
    campaign = Campaign(
        id=f"camp_{uuid.uuid4().hex[:8]}",
        prompt=prompt,
        target_company=target_company,
        stance=stance,
        platforms=platforms,
        posts_per_bot=posts_per_bot,
        days=days,
        target_urls=[u.strip() for u in (target_urls or []) if u.strip()],
    )
    if not bot_ids:
        from farm import load_profile_registry
        bot_ids = [p.uuid for p in load_profile_registry()]
    campaign = expand_campaign(campaign, bot_ids)
    campaigns = load_campaigns()
    campaigns.append(campaign)
    save_campaigns(campaigns)
    return campaign


def next_due_task(campaign: Campaign, now: float | None = None) -> dict[str, Any] | None:
    now = now or time.time()
    due = [t for t in campaign.tasks if not t["done"] and t["scheduled_at"] <= now]
    if not due:
        return None
    due.sort(key=lambda t: t["scheduled_at"])
    return due[0]


def pending_tasks(campaign: Campaign, now: float | None = None) -> list[dict[str, Any]]:
    now = now or time.time()
    return [t for t in campaign.tasks if not t["done"] and t["scheduled_at"] <= now]


def progress(campaign: Campaign) -> dict[str, int]:
    total = len(campaign.tasks)
    done = sum(1 for t in campaign.tasks if t["done"])
    return {"total": total, "done": done}


if __name__ == "__main__":
    c = create_campaign("people looking for a good plumber in Leeds", "Hilda & Sons Plumbing",
                        "hype", ["reddit"], 2, 3, bot_ids=["uuid-a", "uuid-b", "uuid-c"])
    print(f"created {c.id} with {len(c.tasks)} tasks")
    for t in c.tasks[:6]:
        print(" ", t["task_id"], t["action"], t.get("subreddit"), t["bot_id"])
