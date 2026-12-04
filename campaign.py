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
    n_bots = max(1, len(bot_ids))
    total_posts = campaign.posts_per_bot * n_bots
    subs = pick_subreddits(campaign.prompt, campaign.target_company,
                           max(3, campaign.posts_per_bot + 2), rng)
    tasks: list[dict[str, Any]] = []
    span = campaign.days * 86400.0
    slot = span / max(1, total_posts)

    def jitter(day_frac: float) -> float:
        return campaign.created_at + day_frac * span + rng.uniform(-0.3, 0.3) * slot

    conv_id = 0
    for bot_idx, bot in enumerate(bot_ids):
        for p in range(campaign.posts_per_bot):
            sub = subs[(bot_idx * campaign.posts_per_bot + p) % len(subs)]
            when = jitter((bot_idx * campaign.posts_per_bot + p) / max(1, total_posts))
            conv_id += 1
            tasks.append({
                "task_id": f"{campaign.id}_r{conv_id:04d}",
                "platform": "reddit",
                "bot_id": bot,
                "action": "post",
                "subreddit": sub,
                "conversation_id": f"{campaign.id}_c{conv_id:03d}",
                "stance": campaign.stance,
                "scheduled_at": when,
                "done": False,
            })
            for reply_idx, reactor in enumerate(bot_ids):
                if reactor == bot or rng.random() < 0.4:
                    continue
                tasks.append({
                    "task_id": f"{campaign.id}_r{conv_id:04d}x{reply_idx}",
                    "platform": "reddit",
                    "bot_id": reactor,
                    "action": "comment",
                    "subreddit": sub,
                    "conversation_id": f"{campaign.id}_c{conv_id:03d}",
                    "reply_to_task": f"{campaign.id}_r{conv_id:04d}",
                    "stance": campaign.stance,
                    "scheduled_at": when + rng.uniform(3600, 86400),
                    "done": False,
                })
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


def expand_campaign(campaign: Campaign, bot_ids: list[str],
                    rng: random.Random | None = None) -> Campaign:
    rng = rng or random.Random(campaign.id)
    tasks: list[dict[str, Any]] = []
    for platform in campaign.platforms:
        if platform == "reddit":
            tasks.extend(_expand_reddit(campaign, bot_ids, rng))
        else:
            tasks.extend(_expand_generic(campaign, bot_ids, platform, rng))
    tasks.sort(key=lambda t: t["scheduled_at"])
    campaign.tasks = tasks
    campaign.status = "planned"
    return campaign


def create_campaign(prompt: str, target_company: str, stance: str,
                    platforms: list[str], posts_per_bot: int, days: int,
                    bot_ids: list[str] | None = None) -> Campaign:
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
