"""Submit a Trustpilot review via the evaluate form, with a direct API POST fallback.

Usage:
    python scripts/trustpilot_review_api.py <profile_uuid> <domain> <rating> <title> <text> [--verify]

Flow: attach to the Octo profile, open https://uk.trustpilot.com/evaluate/<domain>,
scrape businessUnitId from __NEXT_DATA__, fill the form, click "Submit review" and
watch for the POST to /api/servicereviewcollection/create. If the click silently
no-ops (validation/WAF gate), POST the review directly from page context:
  1) GET /api/servicereviewcollection/csrf  -> {"token": "..."}
  2) POST /api/servicereviewcollection/create with header "CSRF-Token: <token>",
     credentials same-origin, via window.AwsWafIntegration.fetch when present.

Verified against consumersite-servicereviewcollection@3.4597.0 bundles:
organic payload shape is
  {browserLanguageCode, pastedContentLength, simplicity, userAgent, title, text,
   stars, dateOfExperience(YYYY-MM-DD), orderId, businessUnitId, referrer, reviewSource, locationId}
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from octo_session import OctoSession
from playwright.async_api import Page, Request, Response

BASE = "https://uk.trustpilot.com"
CREATE_API = "/api/servicereviewcollection/create"
CSRF_API = "/api/servicereviewcollection/csrf"


def log(msg: str) -> None:
    print(f"[tp] {msg}", flush=True)


async def goto_retry(page: Page, url: str, tries: int = 4) -> None:
    for i in range(tries):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=90000)
            await page.wait_for_timeout(3000)
            return
        except Exception:
            if i == tries - 1:
                raise
            await asyncio.sleep(8 + 7 * i)


async def type_human(page: Page, el, text: str) -> None:
    await el.click()
    await asyncio.sleep(random.uniform(0.2, 0.6))
    for ch in text:
        await page.keyboard.type(ch, delay=random.randint(35, 110))
        if random.random() < 0.08:
            await asyncio.sleep(random.uniform(0.15, 0.7))


async def scrape_business_unit_id(page: Page) -> str | None:
    raw = await page.evaluate(
        "() => { const el = document.getElementById('__NEXT_DATA__');"
        " return el ? el.textContent : document.documentElement.outerHTML; }"
    )
    try:
        data = json.loads(raw)
        bu = data["props"]["pageProps"]["business"]
        return bu.get("businessId")
    except Exception:
        pass
    m = re.search(r'"businessId":"([0-9a-f]{24})"', raw)
    if m:
        return m.group(1)
    m = re.search(r'"businessUnitId":"([0-9a-f]{24})"', raw)
    return m.group(1) if m else None


GET_CONSUMER_ID_JS = """async () => {
  try {
    const r = await fetch('/api/auth/users/info', {credentials:'include'});
    if (!r.ok) return null;
    const j = await r.json();
    return JSON.stringify(j).slice(0, 200);
  } catch (e) { return null; }
}"""

DISMISS_OVERLAYS_JS = """async () => {
  const clicked = [];
  const tryClick = (el) => {
    if (!el) return;
    try { el.click(); clicked.push((el.textContent || '').trim().slice(0, 40)); } catch (e) {}
  };
  for (const sel of [
    "#onetrust-accept-btn-handler",
    "button:with-text", // placeholder, handled below
  ]) {
    if (sel === "button:with-text") continue;
    tryClick(document.querySelector(sel));
  }
  for (const btn of document.querySelectorAll("button")) {
    const t = (btn.textContent || "").trim().toLowerCase();
    if (["accept all cookies", "accept all", "allow all", "accept", "ok",
         "continue", "got it"].includes(t)) {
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


def build_payload(business_unit_id: str, rating: int, title: str, text: str,
                  doe: str | None, user_agent: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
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


async def fill_and_click(page: Page, rating: int, title: str, text: str) -> dict[str, Any]:
    """Fill the evaluate form. Returns dict with 'clicked' and diagnostics."""
    diags: list[str] = []
    clicked = await page.evaluate(DISMISS_OVERLAYS_JS)
    if clicked:
        diags.append(f"dismissed: {clicked}")
        await asyncio.sleep(1.5)
    star = await page.query_selector(
        f"input[name='star-selector'][value='{rating}'], "
        f"input[name='stars'][value='{rating}']")
    if not star:
        raise RuntimeError("star radio not found")
    await star.click(force=True)
    await asyncio.sleep(random.uniform(2.0, 4.0))

    title_el = await page.wait_for_selector(
        "#review-title, input[name='title']", timeout=15000)
    await type_human(page, title_el, title)
    await asyncio.sleep(random.uniform(0.5, 1.5))
    text_el = await page.wait_for_selector(
        "#review-text, textarea[name='review']", timeout=15000)
    await type_human(page, text_el, text)
    await asyncio.sleep(random.uniform(0.5, 1.5))

    # date of experience (organic evaluate pre-fills today; set explicitly if empty)
    try:
        doe_el = await page.query_selector(
            "input[name='dateOfExperience'], input[name*='date'], "
            "input[aria-label*='experience' i]")
        if doe_el:
            val = await doe_el.input_value()
            if not val:
                d = date.today() - timedelta(days=random.randint(1, 5))
                await doe_el.fill(d.isoformat())
                diags.append(f"doe set {d.isoformat()}")
    except Exception as exc:
        diags.append(f"doe err: {exc}")

    # genuine experience / terms checkbox
    for sel in ["input[name='acceptedTerms']", "input[name='genuineExperience']",
                "form input[type='checkbox']"]:
        try:
            cb = await page.query_selector(sel)
            if cb and not await cb.is_checked():
                await cb.click()
                diags.append(f"checked {sel}")
                break
        except Exception:
            continue

    # dump visible inputs for diagnostics
    inputs = await page.evaluate("""() => {
      const out = [];
      document.querySelectorAll('form input, form textarea').forEach(el => {
        if (el.type === 'radio' && !el.checked) return;
        out.push({name: el.name || el.id || '', type: el.type,
                  value: (el.value || '').slice(0, 40), checked: el.checked});
      });
      return out;
    }""")
    log("form state: " + json.dumps(inputs))

    return {"clicked": True, "diags": diags}


async def submit_and_watch(page: Page) -> tuple[Response | None, Request | None]:
    captured: dict[str, Any] = {"resp": None, "req": None}

    def on_response(resp: Response) -> None:
        if CREATE_API in resp.url:
            captured["resp"] = resp

    def on_request(req: Request) -> None:
        if CREATE_API in req.url:
            captured["req"] = req

    page.on("response", on_response)
    page.on("request", on_request)
    btn = await page.query_selector(
        "form button[type='submit'], button:has-text('Submit review')")
    if not btn:
        raise RuntimeError("submit button not found")
    await btn.click()
    for _ in range(30):
        await asyncio.sleep(0.5)
        if captured["resp"] is not None:
            break
    page.remove_listener("response", on_response)
    page.remove_listener("request", on_request)
    return captured["resp"], captured["req"]


async def verify_review(page: Page, domain: str, title: str, timeout_s: int = 90) -> bool:
    raw = await page.evaluate(GET_CONSUMER_ID_JS)
    log(f"users/info: {raw}")
    consumer_id = None
    if raw:
        try:
            j = json.loads(raw)
            j = j.get("success", j) if isinstance(j, dict) else j
            consumer_id = j.get("id") or (j.get("consumer") or {}).get("id")
        except Exception:
            m = re.search(r'"id"\s*:\s*"?([0-9a-zA-Z-]{8,})"?', raw)
            consumer_id = m.group(1) if m else None
    if not consumer_id:
        return False
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        await page.goto(f"{BASE}/users/{consumer_id}", wait_until="domcontentloaded",
                        timeout=60000)
        await page.wait_for_timeout(3000)
        body = await page.content()
        if domain in body or title in body:
            return True
        await asyncio.sleep(15)
    return False


async def run(profile_uuid: str, domain: str, rating: int, title: str, text: str,
              verify: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": False}
    async with OctoSession(profile_uuid) as ses:
        page = await ses.new_page()
        user_agent = await page.evaluate("() => navigator.userAgent")
        await goto_retry(page, f"{BASE}/evaluate/{domain}")
        logged = await page.evaluate(GET_CONSUMER_ID_JS)
        result["logged_in"] = bool(logged)
        if not logged:
            log("WARNING: session not logged in")

        bu = await scrape_business_unit_id(page)
        result["business_unit_id"] = bu
        log(f"businessUnitId: {bu}")
        if not bu:
            raise RuntimeError("could not scrape businessUnitId")

        info = await fill_and_click(page, rating, title, text)
        result["fill"] = info

        resp, req = await submit_and_watch(page)
        if resp is not None:
            body = await resp.text() if resp else ""
            log(f"form click produced POST {resp.status}: {body[:300]}")
            result["mode"] = "form"
            result["http_status"] = resp.status
            result["ok"] = resp.ok
        else:
            log("no POST observed after click -> falling back to direct API POST")
            doe = (date.today() - timedelta(days=random.randint(1, 5))).isoformat()
            payload = build_payload(bu, rating, title, text, doe, user_agent)
            log("payload: " + json.dumps(payload))
            out = await page.evaluate(API_SUBMIT_JS, [payload])
            log(f"api result: {json.dumps(out)[:400]}")
            result["mode"] = "api"
            result["http_status"] = out.get("status")
            result["ok"] = out.get("status") == 200

        if verify and result["ok"]:
            result["verified_on_profile"] = await verify_review(page, domain, title)
        await page.close()
    return result


async def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verify = "--no-verify" not in sys.argv
    if len(args) < 5:
        print(__doc__)
        sys.exit(1)
    profile_uuid, domain, rating, title, text = args[0], args[1], int(args[2]), args[3], args[4]
    out = await run(profile_uuid, domain, rating, title, text, verify=verify)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
