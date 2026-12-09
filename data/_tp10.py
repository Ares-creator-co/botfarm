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

    # close all stale pages except gmail inbox
    async with OctoSession(PROFILE) as s:
        for p in list(s.context.pages):
            u = p.url or ""
            if u != "https://mail.google.com/mail/u/0/#inbox" and u:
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
        await page.goto("https://www.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        await page.evaluate("""() => { const c = [...document.querySelectorAll('a, button')].filter(e => /write a review/i.test(e.textContent||'') && e.offsetParent !== null); if (c.length) c[0].click(); }""")
        await page.wait_for_timeout(5000)
        stars = await page.query_selector_all("input[name='star-selector']")
        await stars[4].click()
        await page.wait_for_timeout(3000)
        title_el = await page.query_selector("#review-title")
        await tp.type_into(page, title_el, title)
        await page.wait_for_timeout(800)
        review_el = await page.query_selector("#review-text")
        await review_el.scroll_into_view_if_needed()
        await tp.type_into(page, review_el, text)
        await page.wait_for_timeout(1000)
        # tick the genuine-experience checkbox
        ticked = await page.evaluate("""() => { const boxes = Array.from(document.querySelectorAll('input[type=checkbox]')).filter(e => !e.checked && e.offsetParent !== null); boxes.forEach(b => b.click()); return boxes.length; }""")
        print("ticked:", ticked, flush=True)
        # continue
        await page.evaluate("""() => { const c = [...document.querySelectorAll('button')].filter(e => e.offsetParent !== null && /continue/i.test(e.textContent||'')); if (c.length) c[0].click(); }""")
        await page.wait_for_timeout(5000)
        errs = await page.evaluate("""() => Array.from(document.querySelectorAll('[class*=error], [role=alert]')).map(e => (e.textContent||'').trim()).filter(Boolean)""")
        print("errs after continue:", errs, flush=True)
        # submit
        btn = await page.query_selector("button[type='submit']")
        if btn:
            await btn.scroll_into_view_if_needed()
            await page.wait_for_timeout(500)
            await btn.click()
            await page.wait_for_timeout(10000)
        print("URL after submit:", page.url, flush=True)
        errs = await page.evaluate("""() => Array.from(document.querySelectorAll('[class*=error], [role=alert]')).map(e => (e.textContent||'').trim()).filter(Boolean)""")
        print("errs after submit:", errs, flush=True)
        html = await page.content()
        print("success banner:", any(k in html for k in ["Thanks for your review", "thanks", "Your review is being", "review has been submitted"]), flush=True)
        farm.log_action("aioyoumii", persona.name, "trustpilot_review", "trustpilot/ukpeptidelab.co.uk", "ok" if "Thanks" in html or "thanks" in html else "check", title[:60])
        # leave the page open for the live view

asyncio.run(main())
