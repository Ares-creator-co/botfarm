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
        posts = []
        page.on("response", lambda r: posts.append((r.status, r.request.method, r.url[:110])) if ("trustpilot" in r.url and r.request.method == "POST") else None)
        # focus the submit button and hit Enter natively
        btn = await page.query_selector("button[type='submit']")
        await btn.focus()
        await page.wait_for_timeout(500)
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(15000)
        print("URL:", page.url, flush=True)
        tp_posts = [p for p in posts if "google" not in p[2] and "bam." not in p[2]]
        print("tp posts:", tp_posts[:10], flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 250)")
        print("BODY:", txt[:250], flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
