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

ANNOUNCED = set()


async def anchor_pass(page) -> bool:
    """Click 'I'm not a robot' if present; wait for it to pass. True if cleared."""
    def find_anchor():
        for f in page.frames:
            if "recaptcha/enterprise/anchor" in (f.url or ""):
                return f
        return None

    if find_anchor() is None:
        return True
    try:
        f = find_anchor()
        anchor = await f.query_selector("#recaptcha-anchor")
        if not anchor:
            return True
        checked = await anchor.get_attribute("aria-checked")
        if checked == "true":
            return True
        await anchor.click()
        print(">> clicked 'I'm not a robot'", flush=True)
        for _ in range(120):
            await asyncio.sleep(5)
            f = find_anchor()
            if f is None:
                # frame reloaded/detached — check whether the main page advanced
                return "recaptcha" not in (page.url or "").lower()
            try:
                anchor = await f.query_selector("#recaptcha-anchor")
                if anchor is None:
                    return True
                checked = await anchor.get_attribute("aria-checked")
                if checked == "true":
                    print(">> captcha cleared", flush=True)
                    return True
            except Exception:
                pass
            if any("recaptcha/enterprise/bframe" in (fr.url or "")
                   for fr in page.frames):
                print(">> IMAGE CHALLENGE — hand-solve in the monster-005 window", flush=True)
        return False
    except Exception:
        return "recaptcha" not in (page.url or "").lower()


async def main():
    async with OctoSession(UUID) as s:
        page = await s.new_page()
        await page.goto("https://accounts.google.com/ServiceLogin?continue=https://mail.google.com/mail/u/0/",
                        wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(6000)

        # identifier step
        def in_inbox(u: str) -> bool:
            return (u or "").startswith("https://mail.google.com") and "/mail/" in u

        el = await page.query_selector("#identifierId")
        if el and not in_inbox(page.url):
            await el.click()
            await asyncio.sleep(0.5)
            await page.keyboard.type(EMAIL, delay=60)
            await asyncio.sleep(1)
            nxt = await page.query_selector("#identifierNext button, button:has-text('Next')")
            if nxt:
                await nxt.click()
            else:
                await page.keyboard.press("Enter")
            print(">> identifier submitted", flush=True)
        elif in_inbox(page.url):
            print("already logged in", page.url[:60], flush=True)
            return

        deadline = time.time() + 480
        typed_password = False
        while time.time() < deadline:
            await asyncio.sleep(4)
            url = page.url or ""
            low = url.lower()
            if in_inbox(url):
                print("RESULT: LOGGED IN", url[:70], flush=True)
                farm.log_action(EMAIL, "-", "gmail_login", "gmail", "ok", "")
                return
            if "recaptcha" in low:
                await anchor_pass(page)
                continue
            for key, msg in (("challenge/", "CHALLENGE page"), ("recovery", "RECOVERY")):
                if key in low and msg not in ANNOUNCED:
                    ANNOUNCED.add(msg)
                    print(f">> {msg} — hand-solve in the monster-005 window if needed", flush=True)
            if not typed_password:
                pw = await page.query_selector("input[type='password']:visible")
                if pw:
                    await asyncio.sleep(1)
                    await pw.click()
                    await page.keyboard.type(PASSWORD, delay=55)
                    await asyncio.sleep(1)
                    nxt = await page.query_selector(
                        "#passwordNext button, button:has-text('Next')")
                    if nxt:
                        await nxt.click()
                    else:
                        await page.keyboard.press("Enter")
                    typed_password = True
                    print(">> password submitted", flush=True)
                    continue
            if typed_password and ("challenge/" in low or "signin/v2" in low):
                # re-visit gmail to see if session actually established
                try:
                    await page.goto("https://mail.google.com/", wait_until="domcontentloaded",
                                    timeout=30000)
                except Exception:
                    pass
        print("RESULT: TIMED OUT", page.url[:80], flush=True)
        farm.log_action(EMAIL, "-", "gmail_login", "gmail", "fail", "challenge pending")


asyncio.run(main())
