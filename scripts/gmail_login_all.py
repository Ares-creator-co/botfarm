import asyncio
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\botfarm")

import farm
from octo_session import OctoSession
from bots.base import BaseBot

REG = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
ACCTS = {r["email"].strip().lower(): r for r in csv.DictReader(
    open(r"C:\botfarm\data\accounts.csv", encoding="utf-8")) if r["platform"] == "gmail"}


class GmailLoginBot(BaseBot):
    pass


async def check_state(page) -> tuple[bool, str]:
    try:
        await page.goto("https://mail.google.com/", wait_until="domcontentloaded",
                        timeout=60000)
    except Exception as e:
        return False, f"nav fail: {str(e)[:80]}"
    await page.wait_for_timeout(3000)
    url = page.url
    if "/mail/" in url:
        return True, "logged in"
    return False, url[:90]


async def do_login(page, email: str, password: str) -> bool:
    await page.goto("https://accounts.google.com/ServiceLogin?continue=https://mail.google.com/mail/u/0/",
                    wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(3000)
    email_el = await page.query_selector("input[type='email']")
    if not email_el:
        print(f"    no email field (url={page.url[:80]})", flush=True)
        return False
    await email_el.click()
    await asyncio.sleep(0.5)
    await page.keyboard.type(email, delay=60)
    await asyncio.sleep(0.8)
    nxt = await page.query_selector("#identifierNext button, button:has-text('Next')")
    if nxt:
        await nxt.click()
    else:
        await page.keyboard.press("Enter")
    # password field appears
    for _ in range(15):
        await asyncio.sleep(1.0)
        pw = await page.query_selector("input[type='password']:visible")
        if pw:
            break
    else:
        print(f"    no password field (url={page.url[:80]})", flush=True)
        return False
    await asyncio.sleep(1.0)
    await pw.click()
    await asyncio.sleep(0.5)
    await page.keyboard.type(password, delay=55)
    await asyncio.sleep(0.8)
    nxt2 = await page.query_selector("#passwordNext button, button:has-text('Next')")
    if nxt2:
        await nxt2.click()
    else:
        await page.keyboard.press("Enter")
    return True


async def wait_for_inbox(page, email: str, minutes: float = 5.0) -> bool:
    """Poll for inbox; user hand-solves captcha/2FA/challenges in the window."""
    deadline = time.time() + minutes * 60
    announced = set()
    while time.time() < deadline:
        await asyncio.sleep(5)
        url = page.url or ""
        if "/mail/" in url:
            return True
        low = url.lower()
        for key, msg in (("capt", "CAPTCHA"), ("challenge", "CHALLENGE"),
                         ("signin/v2", "VERIFY"), ("recovery", "RECOVERY")):
            if key in low and msg not in announced:
                announced.add(msg)
                print(f"    >> {msg} — hand-solve in the Octo window if needed", flush=True)
        try:
            await page.goto("https://mail.google.com/", wait_until="domcontentloaded",
                            timeout=30000)
        except Exception:
            pass
    return False


async def main() -> None:
    targets = []
    for prof in REG:
        email = (prof.get("email") or "").strip()
        if not email:
            continue
        acct = ACCTS.get(email.lower())
        if not acct:
            print(f"{prof['label']}: no creds row for {email}", flush=True)
            continue
        targets.append((prof["uuid"], prof["label"], email, acct["password"]))

    for uuid, label, email, password in targets:
        print(f"\n=== {label} ({email}) ===", flush=True)
        async with OctoSession(uuid) as s:
            page = await s.new_page()
            ok, state = await check_state(page)
            if ok:
                print("  already logged in", flush=True)
                farm.log_action(email, "-", "gmail_login", "gmail", "ok", "already logged in")
                try:
                    await page.close()
                except Exception:
                    pass
                continue
            print(f"  not logged in ({state}) - logging in...", flush=True)
            started = await do_login(page, email, password)
            if not started:
                farm.log_action(email, "-", "gmail_login", "gmail", "fail", state)
                continue
            ok = await wait_for_inbox(page, email)
            print(f"  RESULT: {'LOGGED IN' if ok else 'NEEDS ATTENTION'}", flush=True)
            farm.log_action(email, "-", "gmail_login", "gmail", "ok" if ok else "fail",
                            "manual challenge" if not ok else "")
            # leave the inbox tab open for the live view
        await asyncio.sleep(3)

    print("\nDONE", flush=True)


asyncio.run(main())
