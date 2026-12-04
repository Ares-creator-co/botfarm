from __future__ import annotations

import json
import random
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from config import settings


@dataclass
class Campaign:
    id: str
    target_company: str
    stance: str
    platforms: list[str]
    volume: int
    duration_hours: float
    status: str = "planned"
    created_at: float = field(default_factory=time.time)
    tasks: list[dict[str, Any]] = field(default_factory=list)


def save_campaigns(campaigns: list[Campaign], path: Path | None = None) -> None:
    path = path or settings.campaigns_file
    path.write_text(json.dumps([asdict(c) for c in campaigns], indent=2))


def load_campaigns(path: Path | None = None) -> list[Campaign]:
    path = path or settings.campaigns_file
    if not path.exists():
        return []
    return [Campaign(**c) for c in json.loads(path.read_text())]


def create_campaign(target_company: str, stance: str, platforms: list[str],
                    volume: int, duration_hours: float) -> Campaign:
    if stance not in ("hype", "trash"):
        raise ValueError(f"stance must be hype or trash, got {stance}")
    campaign = Campaign(
        id=f"camp_{uuid.uuid4().hex[:8]}",
        target_company=target_company,
        stance=stance,
        platforms=platforms,
        volume=volume,
        duration_hours=duration_hours,
    )
    campaign.tasks = distribute_tasks(campaign)
    campaigns = load_campaigns()
    campaigns.append(campaign)
    save_campaigns(campaigns)
    return campaign


def distribute_tasks(campaign: Campaign, bot_ids: list[str] | None = None) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    n_bots = len(bot_ids or [])
    for i in range(campaign.volume):
        platform = random.choice(campaign.platforms)
        bot_id = bot_ids[i % n_bots] if n_bots else None
        tasks.append({
            "task_id": f"{campaign.id}_t{i:04d}",
            "platform": platform,
            "bot_id": bot_id,
            "action": random.choice(["post", "comment", "reply", "review"]),
            "stance": campaign.stance,
            "scheduled_at": time.time() + random.uniform(0, campaign.duration_hours * 3600),
            "done": False,
        })
    tasks.sort(key=lambda t: t["scheduled_at"])
    return tasks


def pending_tasks(campaign: Campaign, now: float | None = None) -> list[dict[str, Any]]:
    now = now or time.time()
    return [t for t in campaign.tasks if not t["done"] and t["scheduled_at"] <= now]


if __name__ == "__main__":
    c = create_campaign("Acme Widgets", "hype", ["reddit"], 10, 24)
    print(f"created {c.id} with {len(c.tasks)} tasks")
