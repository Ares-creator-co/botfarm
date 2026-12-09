from __future__ import annotations

import asyncio
import json
import random
import re
from datetime import date, timedelta
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class TrustpilotBot(BaseBot):
    BASE = "https://www.trustpilot.com"

    async def check_login_status(self, page: Page) -> dict[str, Any]:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        logged_in = False
        label = ""
        for sel in ["[data-logindata-account]", "header button[aria-label*='account']",
                    "[data-consumer-info]", "a[href*='/user/']"]:
            el = await page.query_selector(sel)
            if el:
                label = ((await el.get_attribute("aria-label")) or "")[:80] or \
                    ((await el.text_content()) or "")[:80]
                logged_in = bool(label.strip())
                break
        return {"url": page.url, "logged_in": logged_in, "label": label.strip()}

    async def login(self, page: Page, username: str | None = None,
                    password: str | None = None) -> dict[str, Any]:
        username = username or self.username
        password = password or self.password
        if not (username and password):
            raise NeedsLogin("trustpilot not logged in and no credentials provided")
        await page.goto(f"{self.BASE}/login", wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        email_el = await page.query_selector("input[name='email'], input[type='email']")
        if not email_el:
            raise RuntimeError("trustpilot login email field not found")
        await self.type_into(page, email_el, username)
        await self.human_pause()
        btn = await page.query_selector("button[type='submit'], a.continue-btn")
        if btn:
            await btn.click()
            await asyncio.sleep(2.0)
        pass_el = await page.query_selector("input[name='password'], input[type='password']")
        if not pass_el:
            raise RuntimeError("trustpilot login password field not found")
        await self.type_into(page, pass_el, password)
        await self.human_pause()
        submit = await page.query_selector("button[type='submit']")
        if not submit:
            raise RuntimeError("trustpilot login submit not found")
        await submit.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        status = await self.check_login_status(page)
        return status

    CREATE_API = "/api/servicereviewcollection/create"
    CSRF_API = "/api/servicereviewcollection/csrf"

    DISMISS_OVERLAYS_JS = """async () => {
      const clicked = [];
      const tryClick = (el) => {
        if (!el) return;
        try { el.click(); clicked.push((el.textContent || '').trim().slice(0, 40)); } catch (e) {}
      };
      tryClick(document.querySelector('#onetrust-accept-btn-handler'));
      for (const btn of document.querySelectorAll('button')) {
        const t = (btn.textContent || '').trim().toLowerCase();
        if (['accept all cookies', 'accept all', 'allow all', 'accept', 'ok',
             'continue', 'got it'].includes(t)) {
          tryClick(btn);
        }
      }
      return clicked;
    }"""

    API_SUBMIT_JS = """async ([payload]) => {
      const doFetch = (window.AwsWafIntegration && window.AwsWafIntegration.fetch) || fetch;
      let token = null;
      try {
        const r = await fetch('/api/servicereviewcollection/csrf', {credentials:'same-origin'});
        if (r.ok) { const j = await r.json(); token = j.token || null; }
      } catch (e) { token = null; }
      const headers = {'Content-Type': 'application/json; charset=utf-8'};
      if (token) headers['CSRF-Token'] = token;
      const res = await doFetch('/api/servicereviewcollection/create', {
        method: 'POST',
        credentials: 'same-origin',
        headers,
        body: JSON.stringify(payload),
      });
      let body = null;
      try { body = await res.json(); } catch (e) { body = null; }
      return {status: res.status, body};
    }"""

    @staticmethod
    def _organic_payload(business_unit_id: str, rating: int, title: str, text: str,
                         user_agent: str) -> dict[str, Any]:
        doe = (date.today() - timedelta(days=random.randint(1, 5))).isoformat()
        payload = {
            "browserLanguageCode": "en",
            "pastedContentLength": 0,
            "simplicity": None,
            "userAgent": user_agent,
            "title": title,
            "text": text,
            "stars": int(rating),
            "dateOfExperience": doe,
            "orderId": None,
            "businessUnitId": business_unit_id,
            "referrer": "",
            "reviewSource": "organic",
            "locationId": None,
        }
        return {k: v for k, v in payload.items() if v not in (None, "")}

    async def _scrape_business_unit_id(self, page: Page) -> str | None:
        raw = await page.evaluate(
            "() => { const el = document.getElementById('__NEXT_DATA__');"
            " return el ? el.textContent : document.documentElement.outerHTML; }"
        )
        try:
            data = json.loads(raw)
            return data["props"]["pageProps"]["business"].get("businessId")
        except Exception:
            pass
        m = re.search(r'"businessId":"([0-9a-f]{24})"', raw)
        if m:
            return m.group(1)
        m = re.search(r'"businessUnitId":"([0-9a-f]{24})"', raw)
        return m.group(1) if m else None

    async def write_review(self, page: Page, domain: str, rating: int,
                           title: str, text: str) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []

        def step(name: str, ok: bool, detail: str = "") -> None:
            steps.append({"step": name, "ok": ok, "detail": detail})

        status = await self.check_login_status(page)
        step("login_check", status["logged_in"], status["label"])
        if not status["logged_in"] and not self.username:
            raise NeedsLogin("trustpilot session not logged in")

        await page.goto(f"{self.BASE}/review/{domain}", wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        step("goto_domain", True, page.url)

        write_btn = None
        for sel in ["a[href*='review/'][data-button-action]", "button:has-text('Write a review')",
                    "a:has-text('Write a review')"]:
            write_btn = await page.query_selector(sel)
            if write_btn:
                break
        if not write_btn:
            step("open_write_review", False, "button not found")
            return {"status": "failed", "steps": steps}
        await write_btn.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        step("open_write_review", True, page.url)

        star_sel = f"input[name='stars'][value='{rating}'], label[for='stars-{rating}'], " \
                   f"[data-rating='{rating}']"
        try:
            star = await page.query_selector(star_sel)
            if not star:
                raise RuntimeError("star input not found")
            await star.click()
            await self.human_pause()
            step("star_rating", True, str(rating))
        except Exception as exc:
            step("star_rating", False, str(exc))
            return {"status": "failed", "steps": steps}

        try:
            title_el = await page.query_selector(
                "input[name='title'], textarea[name='title'], form input[id*='title']")
            review_el = await page.query_selector(
                "textarea[name='review'], form textarea[id*='review']")
            if title_el:
                await self.type_into(page, title_el, title)
                await self.human_pause()
            if not review_el:
                raise RuntimeError("review textarea not found")
            await self.type_into(page, review_el, text)
            step("fill_fields", True, title)
        except Exception as exc:
            step("fill_fields", False, str(exc))
            return {"status": "failed", "steps": steps}

        if rating < 5:
            await self.human_pause_long()
        try:
            dismissed = await page.evaluate(self.DISMISS_OVERLAYS_JS)
            if dismissed:
                await asyncio.sleep(1.5)
            submit = await page.query_selector(
                "form button[type='submit'], button:has-text('Submit review'), "
                "a[data-button-action='submit-review']")
            if not submit:
                raise RuntimeError("submit button not found")
            # The submit is a React SPA action (POST /api/servicereviewcollection/create),
            # so there is no navigation to wait for; wait for the API response instead.
            await submit.click()
            resp = None
            try:
                resp = await page.wait_for_response(
                    lambda r: self.CREATE_API in r.url, timeout=15000)
                step("submit", resp.ok, f"{resp.status} {page.url}")
                if resp.ok:
                    return {"status": "submitted", "steps": steps}
            except Exception:
                resp = None
            # Fall back to a direct API POST from page context (organic payload).
            bu = await self._scrape_business_unit_id(page)
            if bu:
                user_agent = await page.evaluate("() => navigator.userAgent")
                payload = self._organic_payload(bu, rating, title, text, user_agent)
                out = await page.evaluate(self.API_SUBMIT_JS, [payload])
                ok = out.get("status") == 200
                step("submit_api_fallback", ok, json.dumps(out)[:200])
                if ok:
                    return {"status": "submitted", "steps": steps}
            body = await page.content()
            step("submit", False,
                 "review not accepted; live-modal=" +
                 str("Your review is live" in body))
            return {"status": "failed", "steps": steps}
        except Exception as exc:
            step("submit", False, str(exc))
            return {"status": "failed", "steps": steps}
