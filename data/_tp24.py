import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                page = p
        if not page:
            print("gone"); return
        src = await page.content()
        import re
        m = re.findall(r"https://[^\"']*(?:recaptcha|gstatic)[^\"']*", src)
        print("recaptcha refs:", m[:5], flush=True)
        # can we load it?
        r = await page.evaluate("""async () => { try { const r = await fetch('https://www.google.com/recaptcha/api.js?render=6Lc-CPYpAAAAAPnRLUmJ-AprqYIeZO7f7C5HhfgTy'); return [r.status, (await r.text()).slice(0,80)]; } catch (e) { return ['ERR', e.message]; } }""")
        print("api.js fetch:", r, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
