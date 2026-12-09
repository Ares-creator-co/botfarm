import asyncio
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import farm
import demo_live as dl
from octo_session import OctoSession
from personas import load_or_create_personas

ROUND_SLEEP = (25, 50)
BOT_STAGGER = (150, 300)


async def reachable(profile: str) -> bool:
    try:
        async with OctoSession(profile) as s:
            page = await s.new_page()
            try:
                await dl.goto_retry(page, "https://old.reddit.com/r/CasualUK/")
                return True
            finally:
                try:
                    await page.close()
                except Exception:
                    pass
    except Exception:
        return False


async def pick_thread(profile: str):
    async with OctoSession(profile) as s:
        page = await s.new_page()
        try:
            await dl.goto_retry(page, "https://old.reddit.com/r/CasualUK/")
            await page.wait_for_timeout(1500)
            return await page.evaluate(dl.FIND_THREAD_JS)
        finally:
            try:
                await page.close()
            except Exception:
                pass


async def round_once(registry, bots) -> None:
    good = [u for u in {p.uuid for p in registry} if await reachable(u)]
    if not good:
        print("no reachable profiles this round", flush=True)
        return
    picked = None
    for u in good:
        picked = await pick_thread(u)
        if picked:
            break
    if not picked:
        print("no suitable thread found", flush=True)
        return
    thread_id, title, permalink, ncomments = picked
    print(f"thread: {title} ({ncomments} comments) -> {permalink}", flush=True)

    topic = title
    extra = (f"You are replying in a Reddit thread titled '{title}'. "
             "Sound natural, UK casual.")
    used = 0
    for bot in bots:
        if used >= 2:
            break
        uuid = bot.profile_uuid
        if uuid not in good:
            continue
        username = getattr(bot, "username", None)
        if not username or "@" in str(username):
            continue
        if used:
            await asyncio.sleep(random.randint(*BOT_STAGGER))
        result = await dl.bot_comment(username, uuid, thread_id, title, topic, extra, bots=bots)
        used += 1
        farm.log_action(username, bot.persona.name, "reddit_comment",
                        f"r/CasualUK/{thread_id}", "ok" if result["ok"] else "fail",
                        (result.get("text") or str(result.get("detail", "")))[:80])
        print(username, "->", "OK" if result["ok"] else "FAIL", "|",
              (result.get("text") or str(result.get("body", result.get("detail", ""))))[:80],
              flush=True)


async def main() -> None:
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    while True:
        try:
            await round_once(registry, bots)
        except Exception as e:
            print("round error:", e, flush=True)
        await asyncio.sleep(random.randint(*ROUND_SLEEP) * 60)


if __name__ == "__main__":
    asyncio.run(main())
