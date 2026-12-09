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
            print("no evaluate page"); return
        # list checkboxes
        boxes = await page.evaluate("""() => Array.from(document.querySelectorAll('input[type=checkbox], label')).filter(e => e.offsetParent !== null).map(e => ({tag: e.tagName, type: e.type, id: e.id, for: e.getAttribute('for'), text: (e.textContent||'').trim().slice(0,80)}))""")
        print("checkboxes:", boxes, flush=True)
        ticked = await page.evaluate("""() => { const boxes = Array.from(document.querySelectorAll('input[type=checkbox]')).filter(e => !e.checked && e.offsetParent !== null); boxes.forEach(b => { b.click(); }); return boxes.length; }""")
        print("ticked:", ticked, flush=True)
        # shorten title
        await page.evaluate("""() => { const t = document.querySelector('#review-title'); if (t) { t.value = 'quick delivery, good quality'; t.dispatchEvent(new Event('input', {bubbles:true})); } }""")
        await page.wait_for_timeout(1000)
        # click submit via real click for form validity
        btn = await page.query_selector("button[type='submit']")
        await btn.scroll_into_view_if_needed()
        await page.wait_for_timeout(500)
        await btn.click()
        await page.wait_for_timeout(8000)
        print("URL after:", page.url, flush=True)
        errs = await page.evaluate("""() => Array.from(document.querySelectorAll('[class*=error], [role=alert]')).map(e => (e.textContent||'').trim()).filter(Boolean)""")
        print("errs:", errs, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
