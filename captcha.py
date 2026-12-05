from __future__ import annotations

import asyncio
import re
from typing import Any

import aiohttp

from config import settings

CAPSOLVER_CREATE = "https://api.capsolver.com/createTask"
CAPSOLVER_RESULT = "https://api.capsolver.com/getTaskResult"
TWOCAPTCHA_IN = "https://2captcha.com/in.php"
TWOCAPTCHA_RES = "https://2captcha.com/res.php"


class CaptchaError(Exception):
    pass


def _sitekey_from_url(url: str) -> str | None:
    m = re.search(r"[?&]k(?:ey)?=([\w-]+)", url)
    return m.group(1) if m else None


async def find_sitekey(page) -> str | None:
    """Find a reCAPTCHA v2 sitekey on the page: data-sitekey attrs or gstatic iframe srcs."""
    try:
        el = await page.query_selector("[data-sitekey]")
        if el:
            key = await el.get_attribute("data-sitekey")
            if key:
                return key
    except Exception:
        pass
    for frame in page.frames:
        m = re.search(r"gstatic\.com/recaptcha/(?:api2|enterprise)/anchor\?[^\"']*[\?&]k=([\w-]+)",
                      frame.url)
        if m:
            return m.group(1)
        m2 = _sitekey_from_url(frame.url)
        if m2 and "recaptcha" in frame.url:
            return m2
    html = await page.content()
    m = re.search(r"data-sitekey=[\"']([\w-]+)[\"']", html)
    if m:
        return m.group(1)
    m = re.search(r"anchor\?[^\"']*[?&]k=([\w-]+)", html)
    if m:
        return m.group(1)
    return None


async def solve_recaptcha_v2(sitekey: str, pageurl: str) -> str:
    """Solve reCAPTCHA v2 (checkbox/invisible) via configured provider. Returns gRecaptchaResponse."""
    provider = (settings.captcha_provider or "capsolver").lower()
    if provider == "2captcha":
        return await _solve_2captcha(sitekey, pageurl)
    return await _solve_capsolver(sitekey, pageurl)


async def _poll_capsolver(session: aiohttp.ClientSession, task_id: str,
                          client_key: str) -> str:
    for _ in range(60):  # 60 * 3s = 180s
        await asyncio.sleep(3.0)
        async with session.post(CAPSOLVER_RESULT, json={
            "clientKey": client_key, "taskId": task_id}) as resp:
            data = await resp.json()
        if data.get("errorId") and data.get("errorCode") not in ("ERROR_CAPTCHA_UNSOLVABLE",):
            raise CaptchaError(f"capsolver getTaskResult error: {data.get('errorCode')}: "
                               f"{data.get('errorDescription')}")
        if data.get("status") == "ready":
            token = (data.get("solution") or {}).get("gRecaptchaResponse")
            if not token:
                raise CaptchaError(f"capsolver ready but no token in response: {data}")
            return token
    raise CaptchaError("capsolver solve timed out after 180s")


async def _solve_capsolver(sitekey: str, pageurl: str) -> str:
    key = settings.capsolver_api_key
    if not key:
        raise CaptchaError("CAPSOLVER_API_KEY not set (get one at capsolver.com)")
    async with aiohttp.ClientSession() as session:
        async with session.post(CAPSOLVER_CREATE, json={
            "clientKey": key,
            "task": {
                "type": "ReCaptchaV2TaskProxyLess",
                "websiteURL": pageurl,
                "websiteKey": sitekey,
            },
        }) as resp:
            data = await resp.json()
        if data.get("errorId"):
            raise CaptchaError(f"capsolver createTask error: {data.get('errorCode')}: "
                               f"{data.get('errorDescription')}")
        task_id = data.get("taskId")
        if not task_id:
            raise CaptchaError(f"capsolver createTask returned no taskId: {data}")
        return await _poll_capsolver(session, task_id, key)


async def _solve_2captcha(sitekey: str, pageurl: str) -> str:
    key = settings.capsolver_api_key
    if not key:
        raise CaptchaError("CAPSOLVER_API_KEY not set (provider=2captcha; key from 2captcha.com)")
    async with aiohttp.ClientSession() as session:
        params = {"key": key, "method": "userrecaptcha", "googlekey": sitekey,
                  "pageurl": pageurl, "json": "1"}
        async with session.get(TWOCAPTCHA_IN, params=params) as resp:
            data = await resp.json()
        if data.get("status") != 1:
            raise CaptchaError(f"2captcha in.php error: {data.get('error_text') or data}")
        cid = data["request"]
        for _ in range(60):
            await asyncio.sleep(3.0)
            async with session.get(TWOCAPTCHA_RES, params={
                    "key": key, "action": "get", "id": cid, "json": "1"}) as resp:
                data = await resp.json()
            if data.get("status") == 1:
                return data["request"]
            if data.get("request") != "CAPCHA_NOT_READY":
                raise CaptchaError(f"2captcha res.php error: {data.get('request')}")
        raise CaptchaError("2captcha solve timed out after 180s")


async def inject_recaptcha_token(page, token: str) -> None:
    """Inject g-recaptcha-response into the textarea in every recaptcha iframe and
    click the verify checkbox if present."""
    async def set_in_frame(frame) -> bool:
        try:
            ta = await frame.query_selector("textarea#g-recaptcha-response")
            if not ta:
                return False
            await frame.evaluate(
                "token => {"
                "  const ta = document.querySelector('textarea#g-recaptcha-response');"
                "  ta.style.display = 'block';"
                "  ta.value = token;"
                "  ta.style.display = 'none';"
                "  window.__recaptcha_token = token;"
                "}", token)
            try:
                cb = await frame.query_selector(".recaptcha-checkbox#recaptcha-checkbox, "
                                                ".recaptcha-checkbox-border")
                if cb:
                    await cb.click(timeout=5000)
            except Exception:
                pass
            return True
        except Exception:
            return False

    for frame in page.frames:
        if "recaptcha" in frame.url or "smartcaptcha" in frame.url:
            await set_in_frame(frame)

    # call the site-level callback if defined
    try:
        await page.evaluate(
            """token => {
                 const ta = document.querySelector('textarea#g-recaptcha-response');
                 if (ta) { ta.value = token; }
                 if (window.___grecaptcha_cfg) {
                   for (const id of Object.keys(window.___grecaptcha_cfg.clients)) {
                     const client = window.___grecaptcha_cfg.clients[id];
                     const props = client && client.O ? client.O : null;
                     if (props && typeof props.callback === 'function') props.callback(token);
                   }
                 }
                 if (window.onRecaptchaSuccess) window.onRecaptchaSuccess(token);
               }""", token)
    except Exception:
        pass


async def solve_page_recaptcha(page, pageurl: str | None = None) -> str:
    """Detect sitekey on the page, solve, inject. Returns token. Raises CaptchaError."""
    url = pageurl or page.url
    sitekey = await find_sitekey(page)
    if not sitekey:
        raise CaptchaError(f"no reCAPTCHA sitekey found on {url}")
    token = await solve_recaptcha_v2(sitekey, url)
    await inject_recaptcha_token(page, token)
    return token
