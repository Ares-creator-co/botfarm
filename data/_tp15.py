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

    async with OctoSession(PROFILE) as s:
        # close stale trustpilot tabs
        for p in list(s.context.pages):
            if "trustpilot" in (p.url or ""):
                try:
                    await p.close()
                except Exception:
                    pass

    title = llm.compose(persona, "a short positive review title for UK Peptide Lab, an online peptide supplier", kind="review title", stance="hype", extra="plain ASCII only, review the company directly, do not mention reviews or Trustpilot, max 8 words")
    title = "".join(c if 32 <= ord(c) < 127 else "" for c in title).strip()[:60]
    text = llm.compose(persona, "you are a real customer of UK Peptide Lab writing your own review: fast delivery, good quality peptides, easy ordering, helpful support", kind="review", stance="hype", extra="plain ASCII only, no dashes or smart quotes, 60-100 words, UK tone, first-person customer experience, do not mention Trustpilot or other reviews")
    text = "".join(c if 32 <= ord(c) < 127 else "'" for c in text)
    print("TITLE:", title, flush=True)
    print("TEXT:", text, flush=True)

    async with OctoSession(PROFILE) as s:
        page = await s.new_page()
        perrs = []
        page.on("pageerror", lambda e: perrs.append(str(e)[:150]))
        await page.goto("https://www.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2000)
        await page.evaluate("""() => { const c = [...document.querySelectorAll('a, button')].filter(e => /write a review/i.test(e.textContent||'') && e.offsetParent !== null); if (c.length) c[0].click(); }""")
        await page.wait_for_timeout(3000)
        stars = await page.query_selector_all("input[name='star-selector']")
        await stars[4].click()
        await page.wait_for_timeout(1500)
        await tp.type_into(page, await page.query_selector("#review-title"), title)
        await page.wait_for_timeout(500)
        rel = await page.query_selector("#review-text")
        await rel.scroll_into_view_if_needed()
        await tp.type_into(page, rel, text)
        await page.wait_for_timeout(800)
        await page.evaluate("""() => { document.querySelectorAll('input[type=checkbox]').forEach(b => { if (!b.checked) b.click(); }); }""")
        await page.wait_for_timeout(500)
        cont = await page.query_selector("button:has-text('Continue')")
        await cont.scroll_into_view_if_needed()
        await cont.click()
        await page.wait_for_timeout(3000)
        sub = await page.query_selector("button:has-text('Submit review')")
        if sub:
            await sub.scroll_into_view_if_needed()
            await sub.click()
        await page.wait_for_timeout(15000)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 400)")
        print("BODY:", txt[:400], flush=True)
        print("pageerrors:", perrs[:5], flush=True)
        farm.log_action("aioyoumii", persona.name, "trustpilot_review", "trustpilot/ukpeptidelab.co.uk", "done", title[:60])
        # leave page open for live view

asyncio.run(main())
