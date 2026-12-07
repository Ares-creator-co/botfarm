from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from accounts import Account, imap_check, load_accounts, parse_accounts
import captcha as captcha_mod
from bots.gmail_bot import GmailBot
from bots.reddit_bot import RedditBot
from bots.youtube_bot import YouTubeBot
from bots.base import NeedsLogin
from config import DATA_DIR, settings
from personas import Persona
from playwright.async_api import Page

PROFILES_FILE = DATA_DIR / "profiles.json"
RESULTS_FILE = DATA_DIR / "validation_results.json"
GMAIL_URL = "https://mail.google.com"
REDDIT_USER_URL = "https://old.reddit.com/user/"


def detect_and_parse_piped(text: str) -> list[Account]:
    accounts: list[Account] = []
    seen: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("platform"):
            continue
        fields = [f.strip() for f in line.split(":") if f.strip()]
        if len(fields) < 2:
            continue
        if any("@gmail.com" in f.lower() for f in fields):
            idx = next(i for i, f in enumerate(fields) if "@gmail.com" in f.lower())
            email = fields[idx].lower()
            password = fields[idx + 1] if idx + 1 < len(fields) else (fields[idx - 1] if idx > 0 else "")
            imap_pass = fields[idx + 2] if idx + 2 < len(fields) else ""
            acct = Account(platform="gmail", email=email, password=password, imap_pass=imap_pass)
        else:
            username = fields[0]
            email = fields[2].lower() if len(fields) >= 3 and "@" in fields[2] else ""
            acct = Account(platform="reddit", email=username, password=fields[1],
                           imap_pass=fields[3] if len(fields) >= 4 else "", extra=email)
        if acct.email in seen or not acct.password:
            continue
        seen.add(acct.email)
        accounts.append(acct)
    return accounts


def load_input(platform_filter: str | None, limit: int | None) -> list[Account]:
    accounts: list[Account] = []
    if not sys.stdin.isatty():
        text = sys.stdin.read()
        accounts = detect_and_parse_piped(text) if text.strip() else []
        if not accounts and text.strip():
            accounts = parse_accounts(text)
    if not accounts:
        accounts = load_accounts()
    if platform_filter:
        accounts = [a for a in accounts if a.platform == platform_filter]
    if limit is not None:
        accounts = accounts[:limit]
    return accounts


def load_profile_uuids() -> list[str]:
    if not PROFILES_FILE.exists():
        return []
    data = json.loads(PROFILES_FILE.read_text())
    return [p["uuid"] for p in data if p.get("uuid")]


class ProfileRotator:
    def __init__(self, uuids: list[str]) -> None:
        if not uuids:
            raise SystemExit("no Octo profiles in data/profiles.json")
        self.uuids = uuids
        self._i = 0
        self._lock = asyncio.Lock()

    async def next(self) -> str:
        async with self._lock:
            uuid = self.uuids[self._i % len(self.uuids)]
            self._i += 1
            return uuid


def make_persona() -> Persona:
    return Persona(id="validator", name="Validator", age=35, location="UK",
                   occupation="office worker", interests=["news"], tone="neutral",
                   quirk="", daily_routine=[], posting_hours=list(range(8, 22)))


def load_existing_results() -> list[dict]:
    if RESULTS_FILE.exists():
        try:
            data = json.loads(RESULTS_FILE.read_text())
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []
    return []


def append_result(result: dict) -> None:
    results = load_existing_results()
    results.append(result)
    RESULTS_FILE.write_text(json.dumps(results, indent=2))


def already_ok(email: str, platform: str, results: list[dict]) -> bool:
    return any(r.get("email") == email and r.get("platform") == platform
               and r.get("ok") for r in results)


async def validate_gmail(acct: Account, uuid: str, solve_captcha: bool = True) -> dict:
    bot = GmailBot(make_persona(), uuid, username=acct.email, password=acct.password)
    detail = ""
    logged_in = False

    async def run(page: Page) -> str:
        nonlocal logged_in, detail
        await page.goto(GMAIL_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        signed = await signed_in_as(page)
        if signed and signed.lower() == acct.email.lower():
            logged_in = True
            return "already signed in"
        await page.goto("https://accounts.google.com/AddSession"
                        "?continue=https%3A%2F%2Fmail.google.com", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        email_box = await page.query_selector("#identifierId, input[name='identifier'], input[type='email']")
        if not email_box:
            return f"no email field on signin page (url={page.url[:100]})"
        await email_box.click()
        await page.keyboard.type(acct.email, delay=90)
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(4000)
        if "challenge" in page.url or "recaptcha" in page.url.lower():
            if not solve_captcha:
                return "recaptcha challenge hit (captcha solving disabled)"
            try:
                await captcha_mod.solve_page_recaptcha(page)
            except Exception as exc:
                return f"captcha solve failed ({exc})"
            await page.wait_for_timeout(3000)
            if "challenge" in page.url or "recaptcha" in page.url.lower():
                return "captcha solve failed (challenge still showing)"
        pass_box = await page.query_selector("#password, input[name='password']:visible, input[type='password']:visible")
        if not pass_box:
            return f"no password prompt (state: {page.url[:100]})"
        await pass_box.click()
        await page.keyboard.type(acct.password, delay=90)
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(8000)
        if "challenge" in page.url or "recaptcha" in page.url.lower():
            if not solve_captcha:
                return "recaptcha challenge hit after password (captcha solving disabled)"
            try:
                await captcha_mod.solve_page_recaptcha(page)
            except Exception as exc:
                return f"captcha solve failed ({exc})"
            await page.wait_for_timeout(3000)
        body = (await page.inner_text("body"))[:600].lower()
        signed = await signed_in_as(page)
        if signed and signed.lower() == acct.email.lower():
            logged_in = True
            return "logged in"
        if "2-step" in body or "2-step verification" in body or "verify it" in body:
            return "2FA prompt reached, login incomplete"
        if "wrong password" in body or "couldn't sign" in body or "couldn't find" in body:
            return "login rejected (bad password)"
        return f"not logged in after attempt (url={page.url[:100]})"

    async def signed_in_as(page: Page) -> str | None:
        try:
            m = re.search(r"([\w.+-]+@[\w.-]+)", await page.title())
            if m:
                return m.group(1)
            el = await page.query_selector('[aria-label*="Google Account"]')
            if el:
                m = re.search(r"([\w.+-]+@[\w.-]+)", (await el.get_attribute("aria-label")) or "")
                if m:
                    return m.group(1)
        except Exception:
            pass
        return None

    try:
        async with bot.session() as ses:
            ctx = await ses.new_context()
            page = await ctx.new_page()
            try:
                detail = await run(page)
            finally:
                try:
                    await ctx.close()
                except Exception:
                    pass
    except Exception as exc:
        detail = f"error: {exc}"
    return {"email": acct.email, "platform": "gmail", "ok": logged_in,
            "detail": detail, "timestamp": datetime.now(timezone.utc).isoformat()}


async def validate_reddit(acct: Account, uuid: str) -> dict:
    bot = RedditBot(make_persona(), uuid, username=acct.email, password=acct.password)
    username = acct.email
    detail = ""
    logged_in = False
    karma: int | None = None
    banned = False

    async def run(page: Page) -> str:
        nonlocal logged_in, detail, karma, banned
        try:
            logged_in = await bot.is_logged_in(page)
            if not logged_in:
                await bot.login(page, username, acct.password)
                logged_in = True
                detail = "logged in"
            else:
                detail = "already signed in"
        except NeedsLogin as exc:
            return str(exc)
        await page.goto(f"{REDDIT_USER_URL}{username}", wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.0)
        body = (await page.inner_text("body")).lower()
        if "banned" in body or "suspended" in body or "page not found" in body or "404" in page.url:
            banned = True
            return detail + " — BANNED/SUSPENDED"
        karma_el = await page.query_selector("span.karma-comment, .karma")
        if karma_el:
            m = re.search(r"[\d,]+", (await karma_el.text_content()) or "")
            if m:
                karma = int(m.group().replace(",", ""))
        return detail + (f" (karma={karma})" if karma is not None else "")

    try:
        detail = await bot.run_task(run)
    except Exception as exc:
        detail = f"error: {exc}"
    ok = logged_in and not banned
    return {"email": username, "platform": "reddit", "ok": ok,
            "detail": f"{detail}{' [banned]' if banned else ''}{' karma=' + str(karma) if karma is not None else ''}",
            "timestamp": datetime.now(timezone.utc).isoformat()}


async def validate_gmail_imap(acct: Account) -> dict:
    ok, detail = await asyncio.to_thread(imap_check, acct.email, acct.imap_pass)
    return {"email": acct.email, "platform": "gmail", "ok": ok, "detail": detail,
            "source": "imap", "timestamp": datetime.now(timezone.utc).isoformat()}


async def validate_youtube_gmail(acct: Account, uuid: str) -> dict:
    """Gmail accounts are Google SSO — check youtube.com signed-in state
    through a real Octo profile and record the result."""
    bot = YouTubeBot(make_persona(), uuid, username=acct.email)
    detail = ""
    logged_in = False
    try:
        async with bot.session() as ses:
            ctx = await ses.new_context()
            page = await ctx.new_page()
            try:
                result = await bot.check_youtube_via_google(page)
                logged_in = result["logged_in"]
                detail = result.get("email") or ("signed in" if logged_in else "not signed in")
            finally:
                try:
                    await ctx.close()
                except Exception:
                    pass
    except Exception as exc:
        detail = f"error: {exc}"
    return {"email": acct.email, "platform": "youtube", "ok": logged_in,
            "detail": f"youtube-via-google: {detail}",
            "timestamp": datetime.now(timezone.utc).isoformat()}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["gmail", "reddit", "youtube"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--imap", action="store_true", help="validate gmail via IMAP app password")
    ap.add_argument("--solve-captcha", dest="solve_captcha", action="store_true", default=None,
                    help="solve reCAPTCHA challenges via capsolver (default: on if CAPSOLVER_API_KEY set)")
    ap.add_argument("--no-solve-captcha", dest="solve_captcha", action="store_false")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    if args.solve_captcha is None:
        args.solve_captcha = bool(settings.capsolver_api_key)

    if args.imap and not args.platform:
        args.platform = "gmail"

    accounts = load_input("gmail" if args.platform == "youtube" else args.platform,
                          args.limit)
    if args.dry:
        print(f"dry run: parsed {len(accounts)} account(s)"
              + (" (imap mode)" if args.imap else ""))
        for a in accounts:
            print(f"  [{a.platform}] {a.email} pass={'*' * min(len(a.password), 6)}"
                  + (f" imap_pass={'*' * min(len(a.imap_pass), 6)}" if a.imap_pass else "")
                  + (f" extra={a.extra}" if a.extra else ""))
        print(f"platforms: gmail={sum(1 for a in accounts if a.platform == 'gmail')} "
              f"reddit={sum(1 for a in accounts if a.platform == 'reddit')} "
              f"youtube={sum(1 for a in accounts if a.platform == 'youtube')}")
        return

    rng = random.Random()
    existing = load_existing_results()
    rotator = ProfileRotator(load_profile_uuids()) if not args.imap else None
    passed = failed = skipped = 0
    for i, acct in enumerate(accounts):
        if already_ok(acct.email, acct.platform, existing):
            skipped += 1
            print(f"SKIP {acct.platform}:{acct.email} (already logged in previously)")
            continue
        uuid = await rotator.next() if rotator else ""
        print(f"[{i + 1}/{len(accounts)}] validating {acct.platform}:{acct.email}"
              + (f" via profile {uuid[:8]}" if uuid else " via imap") + "...")
        result: dict | None = None
        attempts = 1 if args.imap else 2
        for attempt in range(1, attempts + 1):
            try:
                if acct.platform == "gmail":
                    if args.platform == "youtube":
                        result = await validate_youtube_gmail(acct, uuid)
                    else:
                        result = await validate_gmail_imap(acct) if args.imap else \
                            await validate_gmail(acct, uuid, solve_captcha=args.solve_captcha)
                elif acct.platform == "reddit":
                    result = await validate_reddit(acct, uuid)
                else:
                    result = {"email": acct.email, "platform": acct.platform, "ok": False,
                              "detail": "unsupported platform for validation",
                              "timestamp": datetime.now(timezone.utc).isoformat()}
            except Exception as exc:
                result = {"email": acct.email, "platform": acct.platform, "ok": False,
                          "detail": f"error: {exc}",
                          "timestamp": datetime.now(timezone.utc).isoformat()}
            if result["ok"]:
                break
            if attempt < attempts:
                await asyncio.sleep(rng.uniform(5, 15))
        append_result(result)
        if result["ok"]:
            passed += 1
            print(f"  PASS {acct.platform}:{acct.email} — {result['detail']}")
        else:
            failed += 1
            print(f"  FAIL {acct.platform}:{acct.email} — {result['detail']}")
        if i < len(accounts) - 1 and not args.imap:
            delay = rng.uniform(30, 90)
            print(f"  waiting {delay:.0f}s before next login...")
            await asyncio.sleep(delay)
    print(f"\nSummary: {passed} passed, {failed} failed, {skipped} skipped, "
          f"{len(accounts)} total. Results appended to {RESULTS_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
