import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        print("pages:", [p.url[:60] for p in s.context.pages])
        page = await s.new_page()
        try:
            await page.goto("https://old.reddit.com/r/CasualUK/", wait_until="domcontentloaded", timeout=60000)
            print("nav ok:", await page.title())
        except Exception as e:
            print("nav fail:", str(e).split("\n")[0])
        try:
            await page.close()
        except Exception:
            pass

asyncio.run(main())
