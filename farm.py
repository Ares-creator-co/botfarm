from __future__ import annotations

import argparse
import asyncio
import logging
import random

from bots.gmail_bot import GmailBot
from bots.google_review_bot import GoogleReviewBot
from bots.reddit_bot import RedditBot
from bots.trustpilot_bot import TrustpilotBot
from campaign import distribute_tasks
from config import settings
from octo_client import OctoAPIError, OctoClient
from personas import Persona, load_or_create_personas
from proxies import ProxyPool

log = logging.getLogger("farm")

BOT_TYPES = {
    "reddit": RedditBot,
    "gmail": GmailBot,
    "trustpilot": TrustpilotBot,
    "google_reviews": GoogleReviewBot,
}


def build_bots(personas: list[Persona], pool: ProxyPool) -> list:
    bots = []
    for persona in personas:
        bot_type = random.choice(list(BOT_TYPES.keys()))
        cls = BOT_TYPES[bot_type]
        bot = cls(persona, profile_uuid=f"pending:{persona.id}", proxy=pool.next())
        bots.append(bot)
    return bots


async def launch_profiles(client: OctoClient, bots: list) -> None:
    for bot in bots:
        try:
            data = await asyncio.to_thread(client.start_profile, bot.profile_uuid.removeprefix("pending:"))
            port = data.get("debug_port") if isinstance(data, dict) else None
            bot.cdp_port = port or (await asyncio.to_thread(client.get_cdp_port,
                                                            bot.profile_uuid.removeprefix("pending:")))
        except (OctoAPIError, ValueError) as exc:
            log.warning("profile launch failed for %s: %s", bot.persona.id, exc)


async def run_bot_loop(bot, run_once: bool = False) -> None:
    while True:
        try:
            await bot.run_session()
        except Exception:
            log.exception("bot %s iteration failed", bot.persona.id)
        if run_once:
            break
        await asyncio.sleep(random.randint(settings.action_interval_min_s,
                                           settings.action_interval_max_s))


async def run(run_once: bool = False, max_bots: int | None = None) -> None:
    personas = load_or_create_personas()
    pool = ProxyPool()
    bots = build_bots(personas, pool)
    if max_bots:
        bots = bots[:max_bots]
    client = OctoClient()
    await launch_profiles(client, bots)
    sem = asyncio.Semaphore(settings.max_concurrent_bots)

    async def guarded(bot) -> None:
        async with sem:
            await run_bot_loop(bot, run_once=run_once)

    await asyncio.gather(*(guarded(b) for b in bots))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="botfarm orchestrator")
    parser.add_argument("--once", action="store_true", help="run one pass then exit")
    parser.add_argument("--max-bots", type=int, default=None)
    args = parser.parse_args()
    asyncio.run(run(run_once=args.once, max_bots=args.max_bots))


if __name__ == "__main__":
    main()
