import asyncio, sys
sys.path.insert(0, "C:/botfarm")
sys.path.insert(0, "C:/botfarm/scripts")
import farm, llm
from octo_session import OctoSession
from personas import load_or_create_personas
import demo_typing as dt

PROFILE = "4efa3b5fd67d4fa3a3386e71331bebad"
USERNAME = "kevinburke16821"
PERMALINK = "/r/CasualUK/comments/1yg8r6k/"
THREAD = "1yg8r6k"

async def main():
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    persona = next(b.persona for b in bots if b.profile_uuid == PROFILE)
    text = llm.compose(persona, "Collins GEM GCSE mini books nostalgia", kind="comment",
                       extra="You are replying in a Reddit thread about Collins GEM mini books. Sound natural, UK casual. Short and chatty. Use plain ASCII characters only, no dashes or smart quotes.")
    text = "".join(ch if 32 <= ord(ch) < 127 else "'" for ch in text)[:400]
    async with OctoSession(PROFILE) as s:
        page = await s.new_page()
        await dt.goto_retry(page, f"https://old.reddit.com{PERMALINK}")
        await page.wait_for_timeout(1500)
        box = await page.query_selector("form.usertext textarea")
        if not box:
            print("no comment box"); return
        await box.scroll_into_view_if_needed()
        await page.wait_for_timeout(800)
        await box.click()
        await page.wait_for_timeout(400)
        await page.keyboard.type(text, delay=65)
        await page.wait_for_timeout(1200)
        status, body = await page.evaluate(dt.POST_JS, ["t3_" + THREAD, text])
        print("STATUS:", status, flush=True)
        print("BODY:", body[:500], flush=True)
        ok = '"errors": []' in body and '"kind": "t1"' in body
        farm.log_action(USERNAME, persona.name, "reddit_comment_live", f"r/CasualUK/{THREAD}", "ok" if ok else "fail", text[:80])
        print("RESULT:", ok, flush=True)

asyncio.run(main())
