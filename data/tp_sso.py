import asyncio, sys, traceback

PROFILE_PORTS = [
    ("4efa3b5fd67d4fa3a3386e71331bebad", 9222),
    ("f399774fddeb470bbff095be7d1d7912", 9223),
]

async def goto(page, url):
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        print(f"  goto domcontentloaded failed ({e.__class__.__name__}), retrying with commit")
        await page.goto(url, wait_until="commit", timeout=60000)

async def click_first(page, selectors, timeout_per=4000):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            await loc.click(timeout=timeout_per)
            return sel
        except Exception:
            continue
    return None

async def handle_google(page, email_hint=None):
    """Work through accounts.google.com chooser/consent. Returns page used."""
    # did popup or same-tab?
    popup = None
    try:
        popup = await page.context.wait_for_event("page", timeout=15000)
        print("  popup opened:", popup.url[:80])
        target = popup
    except Exception:
        target = page
        print("  no popup; same-tab:", page.url[:80])

    # wait for accounts.google.com
    for _ in range(40):
        if "accounts.google.com" in target.url:
            break
        await asyncio.sleep(0.5)
    print("  google url:", target.url[:100])
    await target.wait_for_load_state("domcontentloaded")
    await asyncio.sleep(2)

    # click account row if chooser shown
    clicked = await click_first(target, [
        "div[data-email]",
        "li",
        f"text={email_hint}" if email_hint else None,
        "div[role='link']",
        "div[role='button'][data-idx]",
    ])
    if clicked:
        print("  clicked account row via", clicked)
    else:
        print("  no chooser click needed (maybe auto-continue)")
    await asyncio.sleep(3)

    # consent / continue screens - loop a few times
    for i in range(6):
        if "trustpilot" in target.url:
            break
        sel = await click_first(target, [
            "button:has-text('Continue')",
            "button:has-text('Allow')",
            "button:has-text('Yes, continue')",
            "div[role='button']:has-text('Continue')",
            "button:has-text('Next')",
        ], timeout_per=3000)
        if sel:
            print(f"  consent click {i}: {sel}")
        else:
            print(f"  consent click {i}: none found")
            await asyncio.sleep(2)
    await asyncio.sleep(3)
    return target

async def verify_logged_in(page):
    await page.bring_to_front()
    await page.wait_for_load_state("domcontentloaded")
    for sel in ["a[href*='/user/']", "[data-logindata-account]"]:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=8000)
            return True, f"found {sel}"
        except Exception:
            pass
    try:
        login_btn = page.locator("a[href*='/login']").first
        await login_btn.wait_for(state="visible", timeout=5000)
        return False, "login button still visible"
    except Exception:
        return True, "no login button visible"

async def run_profile(pid, port):
    print(f"\n===== PROFILE {pid} (port {port}) =====")
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("FAIL: playwright not installed")
        return
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()
        ok = False
        evidence = ""
        try:
            await goto(page, "https://www.trustpilot.com/users/connect?redirect=%2f&source_cta=header")
            print("  loaded connect page:", page.url[:60])
            await asyncio.sleep(3)

            # wait for GIS iframe to appear
            gsif = page.frame_locator('iframe[src*="accounts.google.com/gsi/button"]')
            gsel = None
            for attempt in range(3):
                try:
                    await gsif.locator("div[role='button']").first.wait_for(state="visible", timeout=20000)
                    await gsif.locator("div[role='button']").first.click(timeout=8000)
                    gsel = "gsi-iframe:div[role='button']"
                    break
                except Exception:
                    print(f"  gsi attempt {attempt} failed, reloading")
                    await goto(page, "https://www.trustpilot.com/users/connect?redirect=%2f&source_cta=header")
                    await asyncio.sleep(5)
            if not gsel:
                for sel in ["button:has-text('Continue with Google')", "a:has-text('Google')",
                            "[aria-label*='Google']"]:
                    try:
                        await page.locator(sel).first.click(timeout=4000)
                        gsel = sel
                        break
                    except Exception:
                        continue
            if not gsel:
                raise RuntimeError("Google button not found")
            print("  clicked Google via", gsel)

            # wait: popup, fedcm, or same-tab redirect
            gpage = page
            popup = None
            try:
                popup = await page.context.wait_for_event("page", timeout=20000)
                print("  popup opened:", popup.url[:80])
                gpage = popup
            except Exception:
                print("  no popup; checking same-tab/redirect")
            for _ in range(60):
                if "accounts.google.com" in gpage.url:
                    break
                if "trustpilot" in gpage.url and "connect" not in gpage.url:
                    break
                await asyncio.sleep(1)
            print("  google url:", gpage.url[:100])
            await asyncio.sleep(2)

            # chooser: click the account row; consent: click continue buttons
            EMAILS = ["arishtjamloria@gmail.com", "aioyoumii@gmail.com"]
            for i in range(10):
                if "trustpilot" in gpage.url and "connect" not in gpage.url:
                    break
                sels = [f"div[role='link'][data-identifier*='{e}']" for e in EMAILS]
                sels += ["div[role='link'][data-identifier]", "div[data-identifier]",
                         "button:has-text('Continue')", "div[role='button']:has-text('Continue')",
                         "button:has-text('Allow')", "button:has-text('Yes, continue')",
                         "button:has-text('Next')"]
                clicked = await click_first(gpage, sels, timeout_per=2500)
                if clicked:
                    print(f"  google click {i}: {clicked}", flush=True)
                    await asyncio.sleep(3)
                else:
                    print(f"  google click {i}: none", flush=True)
                    await asyncio.sleep(2)
            # if popup path, popup usually self-closes; wait on main page
            if popup:
                try:
                    await popup.wait_for(close=True, timeout=30000)
                    print("  popup closed")
                except Exception:
                    pass
                gpage = page
            for _ in range(30):
                if "trustpilot" in gpage.url and "connect" not in gpage.url:
                    break
                await asyncio.sleep(1)
            print("  ended at:", gpage.url[:80])
            await asyncio.sleep(3)
            # if popup closed, verify on original page
            try:
                ok, evidence = await verify_logged_in(gpage)
                if not ok:
                    ok, evidence = await verify_logged_in(page)
            except Exception:
                ok, evidence = await verify_logged_in(page)
        except Exception as e:
            evidence = f"exception: {e.__class__.__name__}: {e}"
            traceback.print_exc()
        print(f"  RESULT: {'PASS' if ok else 'FAIL'} - {evidence}")
        try:
            await page.close()
        except Exception:
            pass
        try:
            await browser.close()
        except Exception:
            pass
    return ok

async def main():
    results = {}
    for pid, port in PROFILE_PORTS:
        results[pid] = await run_profile(pid, port)

    print("\n===== TrustpilotBot check_login_status =====")
    try:
        sys.path.insert(0, r"C:\botfarm")
        from playwright.async_api import async_playwright
        from bots.trustpilot_bot import TrustpilotBot
        from personas import load_or_create_personas
        personas = load_or_create_personas()
        persona = personas[0]
        async with async_playwright() as p:
            for pid, port in PROFILE_PORTS:
                browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                try:
                    context = browser.contexts[0]
                    page = await context.new_page()
                    bot = TrustpilotBot(persona, pid)
                    try:
                        d = await asyncio.wait_for(bot.check_login_status(page), timeout=120)
                        print(f"{pid}: {d}")
                    except Exception as e:
                        print(f"{pid}: check_login_status error: {e.__class__.__name__}: {e}")
                    try:
                        await page.close()
                    except Exception:
                        pass
                finally:
                    try:
                        await browser.close()
                    except Exception:
                        pass
    except Exception as e:
        print(f"TrustpilotBot import/usage failed: {e.__class__.__name__}: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
