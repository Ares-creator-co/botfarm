import asyncio
import sys
import time

sys.path.insert(0, r"C:\botfarm")

import farm
from octo_session import OctoSession

EMAIL = "MaxNash6653@gmail.com"
PASSWORD = "!rPjFb*CHn%YrZkF"
UUID = None

import json
from pathlib import Path
reg = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
UUID = next(p["uuid"] for p in reg
            if (p.get("email") or "").lower() == EMAIL.lower())


async def main():
    async with OctoSession(UUID) as s:
        page = await s.new_page()
        await page.goto("https://accounts.google.com/ServiceLogin?continue=https://mail.google.com/mail/u/0/",
                        wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(10000)
        print("url:", page.url[:100])
        info = await page.evaluate("""() => ({
            inputs: Array.from(document.querySelectorAll('input')).map(e => ({type: e.type, id: e.id, name: e.name, aria: e.getAttribute('aria-label'), visible: e.offsetParent !== null})),
            emails: Array.from(document.querySelectorAll("input[type='email']")).length,
            accounts: Array.from(document.querySelectorAll('[data-identifier], .account, div[role=link][data-email]')).map(e => (e.getAttribute('data-identifier')||e.getAttribute('data-email')||e.textContent.trim()).slice(0,50)),
            buttons: Array.from(document.querySelectorAll('button, div[role=button]')).filter(e => e.offsetParent !== null).map(e => e.textContent.trim().slice(0,30)).slice(0, 12),
            body: document.body.innerText.slice(0, 300)
        })""")
        for k, v in info.items():
            print(k, ":", v)
        # if account chooser lists our account, click it
        clicked = await page.evaluate("""(email) => {
            const el = Array.from(document.querySelectorAll('[data-identifier], div[role=link]')).find(e => (e.getAttribute('data-identifier')||'').toLowerCase().includes(email.split('@')[0].toLowerCase()) || (e.textContent||'').toLowerCase().includes(email.toLowerCase()));
            if (el) { el.click(); return el.textContent.trim().slice(0,50); }
            return null;
        }""", EMAIL)
        print("account clicked:", clicked)
        if not clicked:
            el = await page.query_selector("#identifierId, input[type='email']")
            if el:
                await el.click()
                await page.keyboard.type(EMAIL, delay=60)
                await asyncio.sleep(1)
                nxt = await page.query_selector("#identifierNext button, button:has-text('Next')")
                if nxt:
                    await nxt.click()
                else:
                    await page.keyboard.press("Enter")
        # wait for password — announcing any challenge (user hand-solves)
        pw = None
        deadline0 = time.time() + 360
        announced = set()
        while time.time() < deadline0:
            await asyncio.sleep(4)
            url = (page.url or "").lower()
            if "/mail/" in url:
                print("already through to inbox:", page.url[:60])
                farm.log_action(EMAIL, "-", "gmail_login", "gmail", "ok", "")
                return
            for key, msg in (("capt", "CAPTCHA on screen"), ("challenge/", "CHALLENGE"),
                             ("recovery", "RECOVERY")):
                if key in url and msg not in announced:
                    announced.add(msg)
                    print(f">> {msg} visible - HAND-SOLVE it in the monster-005 Octo window now")
            pw = await page.query_selector("input[type='password']:visible")
            if pw:
                break
        if not pw:
            print("TIMED OUT waiting for password step; url:", page.url[:100])
            return
        await asyncio.sleep(1)
        await pw.click()
        await page.keyboard.type(PASSWORD, delay=55)
        await asyncio.sleep(1)
        nxt2 = await page.query_selector("#passwordNext button, button:has-text('Next')")
        if nxt2:
            await nxt2.click()
        else:
            await page.keyboard.press("Enter")
        # poll for inbox, announce challenges
        deadline = time.time() + 300
        announced = set()
        while time.time() < deadline:
            await asyncio.sleep(5)
            url = (page.url or "").lower()
            if "/mail/" in url:
                print("LOGGED IN:", page.url[:60])
                farm.log_action(EMAIL, "-", "gmail_login", "gmail", "ok", "")
                return
            for key, msg in (("capt", "CAPTCHA"), ("challenge", "CHALLENGE"),
                             ("recovery", "RECOVERY"), ("signin/v2", "VERIFY")):
                if key in url and msg not in announced:
                    announced.add(msg)
                    print(f">> {msg} - hand-solve in the Octo window if needed")
            try:
                await page.goto("https://mail.google.com/", wait_until="domcontentloaded",
                                timeout=30000)
            except Exception:
                pass
        print("TIMED OUT waiting; url:", page.url[:80])
        farm.log_action(EMAIL, "-", "gmail_login", "gmail", "fail", "challenge pending")

asyncio.run(main())
