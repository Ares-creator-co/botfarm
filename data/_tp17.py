import asyncio, sys
sys.path.insert(0, "C:/botfarm")
import farm, llm
from octo_session import OctoSession
from personas import load_or_create_personas
from bots.trustpilot_bot import TrustpilotBot

PROFILE = "4efa3b5fd67d4fa3a3386e71331bebad"

async def main():
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    bot = next(b for b in bots if b.profile_uuid == PROFILE)
    persona = bot.persona
    tp = TrustpilotBot(persona, PROFILE)
    title = "quick delivery, good quality peptides"
    text = llm.compose(persona, "you are a real customer of UK Peptide Lab writing your own review: fast delivery, good quality peptides, easy ordering, helpful support", kind="review", stance="hype", extra="plain ASCII only, no dashes or smart quotes, 60-100 words, UK tone, first-person customer experience, do not mention Trustpilot or other reviews")
    text = "".join(c if 32 <= ord(c) < 127 else "'" for c in text)
    print("TEXT:", text, flush=True)

    async with OctoSession(PROFILE) as s:
        page = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                page = p
        if not page:
            print("gone"); return
        await page.bring_to_front()
        t = await page.query_selector("#review-title")
        await t.click()
        await page.keyboard.press("Control+a")
        await page.keyboard.type(title, delay=60)
        await page.wait_for_timeout(800)
        r = await page.query_selector("#review-text")
        await r.click()
        await page.keyboard.press("Control+a")
        await page.keyboard.type(text, delay=60)
        await page.wait_for_timeout(1000)
        await page.evaluate("""() => { document.querySelectorAll('input[type=checkbox]').forEach(b => { if (!b.checked) b.click(); }); }""")
        sub = await page.query_selector("button:has-text('Submit review')")
        await sub.scroll_into_view_if_needed()
        await page.wait_for_timeout(500)
        await sub.click()
        await page.wait_for_timeout(15000)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 300)")
        print("BODY:", txt[:300], flush=True)
        farm.log_action("aioyoumii", persona.name, "trustpilot_review", "trustpilot/ukpeptidelab.co.uk", "submitted", title)
        # leave page open for live view

asyncio.run(main())
