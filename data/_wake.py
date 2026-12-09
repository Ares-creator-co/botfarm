import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("f399774fddeb470bbff095be7d1d7912") as s:
        has_http = any((p.url or "").startswith("http") for p in s.context.pages)
        if not has_http:
            page = await s.new_page()
            await page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=60000)
            print("opened gmail")
        else:
            print("pages:", [p.url[:50] for p in s.context.pages])

asyncio.run(main())
