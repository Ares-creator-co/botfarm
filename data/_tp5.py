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
    title = llm.compose(persona, "a short positive review title for UK Peptide Lab, an online peptide supplier", kind="review title", stance="hype", extra="plain ASCII only, review the company directly, do not mention reviews or Trustpilot")
    title = "".join(c if 32 <= ord(c) < 127 else "" for c in title).strip()[:80]
    text = llm.compose(persona, "you are a real customer of UK Peptide Lab writing your own review: fast delivery, good quality peptides, easy ordering, helpful support", kind="review", stance="hype", extra="plain ASCII only, no dashes or smart quotes, 60-100 words, UK tone, first-person customer experience, do not mention Trustpilot or other reviews")
    text = "".join(c if 32 <= ord(c) < 127 else "'" for c in text)
    print("TITLE:", title, flush=True)
    print("TEXT:", text, flush=True)

    async with OctoSession(PROFILE) as s:
        page = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                page = p
        if page is None:
            print("form page gone"); return
        await page.bring_to_front()
        # clear and retype title
        title_el = await page.query_selector("#review-title")
        await title_el.click()
        await page.keyboard.press("Control+a")
        await page.keyboard.press("Delete")
        await page.wait_for_timeout(800)
        await page.keyboard.type(title, delay=65)
        await page.wait_for_timeout(1500)
        # scroll to review box and type
        review_el = await page.query_selector("#review-text")
        await review_el.scroll_into_view_if_needed()
        await page.wait_for_timeout(1000)
        await review_el.click()
        await page.keyboard.type(text, delay=65)
        await page.wait_for_timeout(1500)
        submit_txt = await page.evaluate("""() => { const c = [...document.querySelectorAll('button')].filter(e => e.offsetParent !== null && /submit review|post review/i.test(e.textContent||'')); if (c.length) { const t = c[0].textContent.trim(); c[0].click(); return t; } return null; }""")
        print("submit clicked:", submit_txt, flush=True)
        await page.wait_for_timeout(8000)
        print("URL after:", page.url, flush=True)
        farm.log_action("aioyoumii", persona.name, "trustpilot_review", "trustpilot/ukpeptidelab.co.uk", "ok", title[:60])
        # keep the page open so the user can watch

asyncio.run(main())
