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
        # set a listener for response to /evaluate or review POST
        resp_info = []
        def on_resp(r):
            if any(k in r.url for k in ["/evaluate", "review"]):
                resp_info.append((r.status, r.url[:120]))
        page.on("response", on_resp)
        clicked = await page.evaluate("""() => {
          const b = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||''));
          if (!b) return null;
          const r = b.getBoundingClientRect();
          const opts = {bubbles: true, cancelable: true, view: window, clientX: r.x + r.width/2, clientY: r.y + r.height/2};
          b.dispatchEvent(new PointerEvent('pointerdown', opts));
          b.dispatchEvent(new MouseEvent('mousedown', opts));
          b.dispatchEvent(new PointerEvent('pointerup', opts));
          b.dispatchEvent(new MouseEvent('mouseup', opts));
          b.click();
          return b.textContent.trim();
        }""")
        print("clicked:", clicked, flush=True)
        await page.wait_for_timeout(15000)
        print("responses:", resp_info[:10], flush=True)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 600)")
        print("BODY:", txt[:600], flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
