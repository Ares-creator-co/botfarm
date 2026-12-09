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

    async with OctoSession(PROFILE) as s:
        for p in list(s.context.pages):
            if "trustpilot" in (p.url or ""):
                try:
                    await p.close()
                except Exception:
                    pass
        page = await s.new_page()
        posts = []
        page.on("response", lambda r: posts.append((r.status, r.request.method, r.url[:120])) if ("trustpilot" in r.url and r.request.method == "POST") else None)
        await page.goto("https://uk.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
        await page.evaluate("""() => { const c = [...document.querySelectorAll('a, button')].filter(e => /write a review/i.test(e.textContent||'') && e.offsetParent !== null); if (c.length) c[0].click(); }""")
        await page.wait_for_timeout(4000)
        stars = await page.query_selector_all("input[name='star-selector']")
        await stars[4].click()
        await page.wait_for_timeout(1500)
        await tp.type_into(page, await page.query_selector("#review-title"), title)
        rel = await page.query_selector("#review-text")
        await rel.scroll_into_view_if_needed()
        await tp.type_into(page, rel, text)
        await page.evaluate("""() => { document.querySelectorAll('input[type=checkbox]').forEach(b => { if (!b.checked) b.click(); }); }""")
        sub = await page.query_selector("button:has-text('Submit review')")
        if not sub:
            cont = await page.query_selector("button:has-text('Continue')")
            if cont:
                await cont.click()
                await page.wait_for_timeout(3000)
                sub = await page.query_selector("button:has-text('Submit review')")
        print("submit btn found:", bool(sub), flush=True)
        if sub:
            await sub.scroll_into_view_if_needed()
            await sub.click()
        await page.wait_for_timeout(15000)
        tp_posts = [p for p in posts if "google" not in p[2] and "bam." not in p[2] and "nr-data" not in p[2]]
        print("tp posts:", tp_posts[:10], flush=True)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 250)")
        print("BODY:", txt[:250], flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
