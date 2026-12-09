import asyncio, sys
sys.path.insert(0, "C:/botfarm")
import farm, llm
from octo_session import OctoSession
from personas import load_or_create_personas
from bots.reddit_bot import RedditBot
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
        page = await s.new_page()
        await page.goto("https://www.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        await page.evaluate("""() => { const c = [...document.querySelectorAll('a, button')].filter(e => /write a review/i.test(e.textContent||'') && e.offsetParent !== null); if (c.length) c[0].click(); }""")
        await page.wait_for_timeout(5000)
        # 5 stars: click the 5th radio
        stars = await page.query_selector_all("input[name='star-selector']")
        print("stars found:", len(stars), flush=True)
        await stars[4].click()
        await page.wait_for_timeout(3000)
        # inspect fields after stars
        fields = await page.evaluate("""() => Array.from(document.querySelectorAll('input, textarea')).filter(e => e.offsetParent !== null && !['radio','checkbox','search'].includes(e.type)).map(e => ({tag: e.tagName, type: e.type, name: e.name, id: e.id, 'data-test': e.getAttribute('data-test')}))""")
        for f in fields: print("field:", f, flush=True)
        title_el = None
        for sel in ["input[name='title']", "textarea[name='title']", "input[id*='title']", "textarea[id*='title']"]:
            title_el = await page.query_selector(sel)
            if title_el: break
        review_el = None
        for sel in ["textarea[name='review']", "textarea[id*='review']", "textarea"]:
            review_el = await page.query_selector(sel)
            if review_el: break
        if title_el:
            await tp.type_into(page, title_el, title)
            await page.wait_for_timeout(1000)
        if not review_el:
            print("no review field yet"); return
        await tp.type_into(page, review_el, text)
        await page.wait_for_timeout(1500)
        # submit via visible button JS click
        submit_txt = await page.evaluate("""() => { const c = [...document.querySelectorAll('button')].filter(e => e.offsetParent !== null && /submit|post review/i.test(e.textContent||'')); if (c.length) { const t = c[0].textContent.trim(); c[0].click(); return t; } return null; }""")
        print("submit clicked:", submit_txt, flush=True)
        await page.wait_for_timeout(6000)
        print("URL after:", page.url, flush=True)
        farm.log_action("aioyoumii", persona.name, "trustpilot_review", "trustpilot/ukpeptidelab.co.uk", "ok", title[:60])
        try:
            await page.close()
        except Exception: pass

asyncio.run(main())
