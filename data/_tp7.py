import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "trustpilot" in (p.url or "") and "evaluate" in (p.url or "") or (page is None and "review" in (p.url or "")):
                page = p
        if page is None:
            print("gone"); return
        for step in range(6):
            url = page.url
            print("step", step, "url:", url[:100], flush=True)
            if "/users" in url or "order" in url or url.rstrip("/").endswith("ukpeptidelab.co.uk") and "evaluate" not in url:
                print("done, landed:", url, flush=True)
                break
            btns = await page.evaluate("""() => Array.from(document.querySelectorAll('button')).filter(e => e.offsetParent !== null).map(e => ({t: (e.textContent||'').trim().slice(0,40), dt: e.getAttribute('data-test'), type: e.type}))""")
            print(" buttons:", btns, flush=True)
            # click primary continue/submit
            clicked = await page.evaluate("""() => { const c = [...document.querySelectorAll('button')].filter(e => e.offsetParent !== null && /continue|submit|post/i.test(e.textContent||'') && e.type !== 'button' || (e.offsetParent !== null && /continue|submit|post/i.test(e.textContent||''))); if (c.length) { c[0].click(); return c[0].textContent.trim().slice(0,40); } return null; }""")
            print(" clicked:", clicked, flush=True)
            await page.wait_for_timeout(6000)
        # final state
        vals = await page.evaluate("""() => ({url: location.href})""")
        print("FINAL:", vals, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
