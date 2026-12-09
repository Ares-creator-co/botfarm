import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

UUID = "monster-004-uuid-placeholder"

async def main():
    async with OctoSession(UUID) as s:
        page = await s.new_page()
        await page.goto("https://mail.google.com/", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
        print("url:", page.url[:90])
        print("title:", (await page.title())[:60])
        # login state
        logged = await page.evaluate("""() => !!document.querySelector('a[href*="SignOutOptions"], .gb gre, [aria-label*="Google Account"]')""")
        print("logged_in_guess:", logged)

import json, pathlib
reg = json.loads(pathlib.Path(r"C:\botfarm\data\profiles.json").read_text())
UUID = next(p["uuid"] for p in reg if p.get("email","").lower()=="maxnash6612@gmail.com")
print("uuid:", UUID)
asyncio.run(main())
