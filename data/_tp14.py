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
        perrs = []
        page.on("pageerror", lambda e: perrs.append(str(e)[:200]))
        reqs = []
        page.on("response", lambda r: reqs.append((r.status, r.request.method, r.url[:130])) if "trustpilot" in r.url and r.request.method not in ("GET",) else None)
        res = await page.evaluate("""() => {
          const f = document.querySelector('form');
          if (!f) return 'no form';
          f.requestSubmit();
          return 'submitted';
        }""")
        print(res, flush=True)
        await page.wait_for_timeout(10000)
        print("pageerrors:", perrs[:5], flush=True)
        print("POSTs:", reqs[:8], flush=True)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0,300)")
        print("BODY:", txt[:300], flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
