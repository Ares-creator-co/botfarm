import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "evaluate" in (p.url or ""):
                page = p
        if not page:
            print("no page"); return
        reqs = []
        cons = []
        page.on("response", lambda r: reqs.append((r.status, r.url[:130])) if "trustpilot" in r.url and r.request.method in ("POST","PUT","PATCH") else None)
        page.on("console", lambda m: cons.append((m.type, m.text[:120])) if m.type in ("error","warning") else None)
        clicked = await page.evaluate("""() => { const b = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||'')); if (b) { b.click(); return true; } return false; }""")
        print("clicked:", clicked, flush=True)
        await page.wait_for_timeout(12000)
        print("POSTs:", reqs, flush=True)
        print("console:", cons[:10], flush=True)
        print("URL:", page.url, flush=True)
        # check recaptcha
        g = await page.evaluate("() => ({grecaptcha: typeof grecaptcha !== 'undefined', sitekey: (document.querySelector('.g-recaptcha')||{getAttribute:()=>null}).getAttribute ? document.querySelector('.g-recaptcha').getAttribute('data-sitekey') : null})")
        print("recaptcha:", g, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
