import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        keep = ("mail.google.com", "old.reddit.com")
        for p in list(s.context.pages):
            u = p.url or ""
            if not any(k in u for k in keep):
                try:
                    await p.close()
                except Exception:
                    pass
        print("pages now:", [p.url[:50] for p in s.context.pages])
        # leave one reddit page open for the live view
        if not any("old.reddit" in (p.url or "") for p in s.context.pages):
            page = await s.new_page()
            await page.goto("https://old.reddit.com/r/CasualUK/", wait_until="domcontentloaded", timeout=60000)
            print("opened", page.url)

asyncio.run(main())
