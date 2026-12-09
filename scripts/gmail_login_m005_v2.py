import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\botfarm")

import farm
from octo_session import OctoSession

EMAIL = "MaxNash6653@gmail.com"
PASSWORD = "!rPjFb*CHn%YrZkF"

reg = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
UUID = next(p["uuid"] for p in reg
            if (p.get("email") or "").lower() == EMAIL.lower())


async def main():
    async with OctoSession(UUID) as s:
        page = None
        for p in s.context.pages:
            if "accounts.google.com" in (p.url or ""):
                page = p
        if page is None:
            page = await s.new_page()
            await page.goto("https://accounts.google.com/ServiceLogin?continue=https://mail.google.com/mail/u/0/",
                            wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(5000)

        # 1. click the recaptcha anchor checkbox if present
        anchor_frame = None
        for f in page.frames:
            if "recaptcha/enterprise/anchor" in (f.url or ""):
                anchor_frame = f
        if anchor_frame:
            anchor = await anchor_frame.query_selector("#recaptcha-anchor")
            if anchor:
                checked = await anchor.get_attribute("aria-checked")
                if checked != "true":
                    await anchor.click()
                    print("clicked 'I'm not a robot'", flush=True)
                    await asyncio.sleep(8)
                    checked = await anchor.get_attribute("aria-checked")
                    print("anchor checked:", checked, flush=True)
                    if checked != "true":
                        print("IMAGE CHALLENGE - hand-solve in monster-005 window", flush=True)
                        # wait for user
                        for _ in range(90):
                            await asyncio.sleep(5)
                            checked = await anchor.get_attribute("aria-checked")
                            if checked == "true":
                                print("user solved it", flush=True)
                                break
        else:
            print("no recaptcha on page", flush=True)

        # 2. password step if shown
        for _ in range(30):
            url = (page.url or "").lower()
            if "/mail/" in url:
                break
            pw = await page.query_selector("input[type='password']:visible")
            if pw:
                await asyncio.sleep(1)
                await pw.click()
                await page.keyboard.type(PASSWORD, delay=55)
                await asyncio.sleep(1)
                nxt = await page.query_selector("#passwordNext button, button:has-text('Next')")
                if nxt:
                    await nxt.click()
                else:
                    await page.keyboard.press("Enter")
                break
            await asyncio.sleep(2)

        # 3. wait for inbox
        deadline = time.time() + 300
        ok = False
        while time.time() < deadline:
            await asyncio.sleep(5)
            if "/mail/" in (page.url or ""):
                ok = True
                break
            try:
                await page.goto("https://mail.google.com/", wait_until="domcontentloaded",
                                timeout=30000)
            except Exception:
                pass
            for key, msg in (("capt", "CAPTCHA"), ("challenge/", "CHALLENGE"),
                             ("recovery", "RECOVERY")):
                if key in (page.url or "").lower() and msg not in dir():
                    print(f">> {msg} - hand-solve in monster-005 window", flush=True)
        print("RESULT:", "LOGGED IN" if ok else "NEEDS ATTENTION", page.url[:70], flush=True)
        farm.log_action(EMAIL, "-", "gmail_login", "gmail", "ok" if ok else "fail", "")

asyncio.run(main())
