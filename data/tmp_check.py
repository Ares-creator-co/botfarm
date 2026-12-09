import asyncio
import sys
sys.path.insert(0, r"C:\botfarm")

from octo_session import OctoSession
from personas import load_or_create_personas
from bots.reddit_bot import RedditBot
from bots.gmail_bot import GmailBot
from bots.trustpilot_bot import TrustpilotBot
from bots.google_review_bot import GoogleReviewBot
from bots.youtube_bot import YouTubeBot
from bots.instagram_bot import InstagramBot
from bots.tiktok_bot import TikTokBot

PROFILES = [
    ("P1", "4efa3b5fd67d4fa3a3386e71331bebad"),
    ("P2", "f399774fddeb470bbff095be7d1d7912"),
    ("P3", "35bc7c9bbf1147e6be67214b36121df2"),
]


def fmt(res):
    if isinstance(res, dict):
        for k in ("signed_in", "logged_in", "status"):
            if k in res:
                ok = bool(res[k]) if not isinstance(res[k], str) else res[k].lower() in ("ok", "logged_in", "logged-in")
                detail = ", ".join(f"{k2}={str(v2)[:50]}" for k2, v2 in res.items() if k2 != k and v2)
                return ("ok" if ok else "needs-login"), detail[:100]
        return "ok", str(res)[:100]
    return ("ok" if res else "needs-login"), ""


async def main():
    personas = load_or_create_personas()
    persona = personas[0]
    checks = [
        ("Reddit", lambda pu: RedditBot(persona, pu),
         lambda b, p: b.is_logged_in(p)),
        ("Gmail", lambda pu: GmailBot(persona, pu),
         lambda b, p: b.check_login(p)),
        ("Trustpilot", lambda pu: TrustpilotBot(persona, pu),
         lambda b, p: b.check_login_status(p)),
        ("GoogleReview", lambda pu: GoogleReviewBot(persona, pu),
         lambda b, p: b.check_login(p)),
        ("YouTube", lambda pu: YouTubeBot(persona, pu),
         lambda b, p: b.check_youtube_via_google(p)),
        ("Instagram", lambda pu: InstagramBot(persona, pu),
         lambda b, p: b.check_login(p)),
        ("TikTok", lambda pu: TikTokBot(persona, pu),
         lambda b, p: b.check_login(p)),
    ]
    rows = []
    for label, uuid in PROFILES:
        async with OctoSession(uuid, keep_running=True) as ses:
            for name, mk, fn in checks:
                bot = mk(uuid)
                page = await ses.new_page()
                try:
                    try:
                        res = await asyncio.wait_for(fn(bot, page), timeout=150)
                    except Exception as e:
                        if "goto" in str(e).lower() or "ERR_" in str(e):
                            res = await asyncio.wait_for(fn(bot, page), timeout=150)
                        else:
                            raise
                    status, detail = fmt(res)
                except Exception as e:
                    status, detail = "error", f"{type(e).__name__}: {str(e)[:120]}"
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                rows.append((label, name, status, detail))
                print(f"{label:4} {name:14} {status:12} {detail}", flush=True)
    print()
    print(f"{'profile':8} {'platform':14} {'result':12} detail")
    print("-" * 100)
    for label, name, status, detail in rows:
        print(f"{label:8} {name:14} {status:12} {detail}")


asyncio.run(main())
