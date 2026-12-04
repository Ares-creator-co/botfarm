from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page

CODE_RE = re.compile(r"\b(\d{4,8})\b")
CODE_KEYWORDS = re.compile(r"verif|code|confirm|otp|login|security|sign", re.I)


@dataclass
class MailSummary:
    index: int
    subject: str = ""
    sender: str = ""
    snippet: str = ""
    codes: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)


class GmailBot(BaseBot):
    MAIL_URL = "https://mail.google.com"

    async def check_login(self, page: Page) -> dict[str, Any]:
        await page.goto(self.MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        url = page.url
        title = await page.title()
        logged_in = "mail.google.com" in url and "/mail/" in url
        email = ""
        try:
            el = await page.query_selector(
                'a[href*="SignOutOptions"], img[alt*="account"], [aria-label*="Google Account"]')
            if el:
                email = ((await el.get_attribute("aria-label")) or "")[:80]
        except Exception:
            pass
        result = {"logged_in": logged_in, "url": url, "title": title, "account_label": email}
        if not logged_in:
            raise NeedsLogin(f"gmail not logged in (url={url})")
        return result

    async def ensure_logged_in(self, page: Page) -> dict[str, Any]:
        return await self.check_login(page)

    async def _wait_inbox(self, page: Page) -> None:
        for _ in range(20):
            if await page.query_selector("table tr.zA, div[role='main'] table"):
                return
            await asyncio.sleep(1.0)

    async def open_mail(self, page: Page, n: int = 3) -> list[MailSummary]:
        await self.ensure_logged_in(page)
        await page.goto(self.MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        await self._wait_inbox(page)
        rows = await page.query_selector_all("table tr.zA")
        summaries: list[MailSummary] = []
        for i, row in enumerate(rows[:n]):
            try:
                sender_el = await row.query_selector(".yW span[email], .yW .zF")
                subject_el = await row.query_selector(".y6 span, .yP span")
                snippet_el = await row.query_selector(".yP span, .y6 + td .y2")
                sender = (await sender_el.get_attribute("email") if sender_el else None) \
                    or (await sender_el.text_content() if sender_el else "") or ""
                subject = (await subject_el.text_content() if subject_el else "") or ""
                snippet = (await snippet_el.text_content() if snippet_el else "") or ""
                summaries.append(MailSummary(index=i, subject=subject.strip(),
                                             sender=sender.strip(), snippet=snippet.strip()))
            except Exception:
                continue
        return summaries

    async def read_verification_codes(self, page: Page, *, scan: int = 10) -> list[MailSummary]:
        await self.ensure_logged_in(page)
        await page.goto(self.MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        await self._wait_inbox(page)
        results: list[MailSummary] = []
        rows = await page.query_selector_all("table tr.zA")
        for i, row in enumerate(rows[:scan]):
            subject = ""
            sender = ""
            try:
                sender_el = await row.query_selector(".yW span[email], .yW .zF")
                subject_el = await row.query_selector(".y6 span, .yP span")
                sender = ((await sender_el.get_attribute("email")) if sender_el else "") or ""
                subject = ((await subject_el.text_content()) if subject_el else "") or ""
            except Exception:
                continue
            if not CODE_KEYWORDS.search(subject or "") and not CODE_KEYWORDS.search(sender or ""):
                continue
            try:
                await row.click()
                await asyncio.sleep(3.0)
                body_text = await page.inner_text("div[role='main']")
                codes = [m for m in CODE_RE.findall(body_text)][:5]
                links: list[str] = []
                for a in await page.query_selector_all("div[role='main'] a[href]"):
                    href = await a.get_attribute("href")
                    if href and ("verify" in href or "confirm" in href or "token" in href):
                        links.append(href)
                    if len(links) >= 3:
                        break
                results.append(MailSummary(index=i, subject=subject.strip(),
                                           sender=sender.strip(), codes=codes, links=links))
                await page.keyboard.press("Escape")
                await asyncio.sleep(1.0)
            except Exception:
                continue
        return results

    async def click_first_verification_link(self, page: Page, mails: list[MailSummary] | None = None) -> str | None:
        mails = mails if mails is not None else await self.read_verification_codes(page)
        for mail in mails:
            if not mail.links:
                continue
            await page.goto(mail.links[0], wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3.0)
            return mail.links[0]
        return None
