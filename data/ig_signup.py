import asyncio, random, string, re, sys
from playwright.async_api import async_playwright

CDP = "http://127.0.0.1:9222"
EMAIL = "arishtjamloria@gmail.com"
NAME = "Jacob Smith"

def rnd_password():
    chars = string.ascii_letters + string.digits
    pw = [random.choice(string.ascii_lowercase), random.choice(string.ascii_uppercase), random.choice(string.digits), "!@#$%&*?"[random.randrange(7)]]
    pw += [random.choice(chars) for _ in range(8)]
    random.shuffle(pw)
    return "".join(pw)

async def goto_retry(page, url, tries=3):
    for i in range(tries):
        try:
            await page.goto(url, wait_until="commit", timeout=45000)
            return
        except Exception as e:
            print(f"goto retry {i+1}: {e}")
            await asyncio.sleep(2)
    raise RuntimeError(f"goto failed: {url}")

async def close_cookies(page):
    for label in ("Allow all cookies", "Allow essential and optional cookies"):
        btn = page.locator(f"button:has-text('{label}')")
        if await btn.count():
            try:
                await btn.first.click(timeout=3000)
                print(f"cookie dialog closed: {label}")
                await asyncio.sleep(1)
                return
            except Exception:
                pass

async def get_code_from_gmail(context):
    gm = await context.new_page()
    try:
        await goto_retry(gm, "https://mail.google.com")
        try:
            await gm.wait_for_selector("table tr.zA", timeout=45000)
        except Exception:
            print("gmail inbox not loaded (tr.zA not found)")
            return None
        rows = gm.locator("table tr.zA")
        n = await rows.count()
        for i in range(min(n, 15)):
            row = rows.nth(i)
            try:
                txt = await row.inner_text(timeout=5000)
            except Exception:
                continue
            if re.search(r"instagram", txt, re.I):
                try:
                    await row.click(timeout=8000)
                except Exception:
                    continue
                await asyncio.sleep(3)
                body = ""
                try:
                    body = await gm.inner_text("div.ii.gt", timeout=10000)
                except Exception:
                    body = await gm.inner_text("body")
                m = re.search(r"\b(\d{6})\b", body)
                code = m.group(1) if m else None
                if code:
                    print(f"gmail code found: {code}")
                    await gm.close()
                    return code
                print("instagram mail opened but no 6-digit code found")
                return None
        print("no instagram mail found in gmail inbox")
        return None
    finally:
        if not gm.is_closed():
            await gm.close()

async def type_code(page, code):
    inputs = page.locator("input[type='text'], input[type='tel'], input[inputmode='numeric']")
    candidates = []
    n = await inputs.count()
    for i in range(n):
        el = inputs.nth(i)
        if await el.is_visible():
            try:
                mx = await el.get_attribute("maxlength")
                if mx and mx.strip() == "1":
                    candidates.append(el)
            except Exception:
                pass
    if len(candidates) >= 6:
        for el, ch in zip(candidates[:6], code):
            await el.type(ch, delay=120)
        return
    box = page.locator("input[name='code'], input[name='email_confirmation_code'], input[aria-label*='code' i]").first
    await box.type(code, delay=120)

async def main():
    username = None
    password = rnd_password()
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP, timeout=30000)
        context = browser.contexts[0]
        page = await context.new_page()
        try:
            await goto_retry(page, "https://www.instagram.com/accounts/emailsignup/")
            try:
                await page.wait_for_load_state("load", timeout=30000)
            except Exception:
                pass
            await asyncio.sleep(5)
            await close_cookies(page)
            await asyncio.sleep(2)

            # Meta one-page form: inputs identified by type/order
            text_inputs = page.locator("input[type='text']")
            email_or_phone = text_inputs.first
            try:
                await email_or_phone.wait_for(state="visible", timeout=30000)
            except Exception:
                print("DEBUG inputs on page:")
                for i in range(await page.locator("input").count()):
                    el = page.locator("input").nth(i)
                    print("  input", await el.get_attribute("name"), "|", await el.get_attribute("aria-label"), "|", await el.get_attribute("type"))
                print("DEBUG url:", page.url)
            await email_or_phone.fill(EMAIL)
            await page.locator("input[type='password']").first.fill(password)
            # full name = second text input; username = input with Username label
            full_name = page.locator("input[aria-label*='Full name' i]").first
            if await full_name.count():
                await full_name.fill(NAME)
            else:
                await text_inputs.nth(1).fill(NAME)
            attempts = 0
            while attempts < 3:
                attempts += 1
                if username is None:
                    username = "jacobsmith_bright_" + "".join(random.choices(string.digits, k=4))
                elif attempts == 2:
                    username = re.sub(r"\d{2}$", "", username[:26]) + "".join(random.choices(string.digits, k=4))
                else:
                    username = username[:26] + "".join(random.choices(string.digits, k=4))
                uname = page.locator("input[aria-label*='Username' i]").first
                await uname.fill("")
                await uname.fill(username)
                print(f"attempt {attempts} username: {username}")
                await asyncio.sleep(1)

                # birthday dropdowns (Day/Month/Year)
                sels = page.locator("select")
                if await sels.count() >= 3:
                    for i in range(await sels.count()):
                        nm = ((await sels.nth(i).get_attribute("name")) or "") + ((await sels.nth(i).get_attribute("aria-label")) or "")
                        nm = nm.lower()
                        try:
                            if "month" in nm:
                                await sels.nth(i).select_option(index=random.randint(1, 12))
                            elif "day" in nm:
                                await sels.nth(i).select_option(index=random.randint(1, 27))
                            elif "year" in nm:
                                await sels.nth(i).select_option("1994")
                            else:
                                await sels.nth(i).select_option(index=1)
                        except Exception as e:
                            print("birthday select err", i, e)
                else:
                    print("no select elements for birthday; may be listboxes")

                next_btn = page.locator("button:has-text('Submit'), button:has-text('Next'), div[role='button']:has-text('Submit'), div[role='button']:has-text('Next')").first
                await next_btn.click()
                await asyncio.sleep(4)
                err = page.locator("div:has-text('username is not available'), p:has-text('This username isn'), span:has-text('not available')")
                if await err.count() and await err.first.is_visible():
                    print("username taken, retrying")
                    continue
                break
            else:
                print("FAIL: could not find a free username after retries")
                return

            # age step
            await asyncio.sleep(2)
            body_text = await page.inner_text("body")
            if re.search(r"birthday|date of birth|How old", body_text, re.I):
                sel = page.locator("select")
                ns = await sel.count()
                if ns >= 3:
                    # order: month, day, year typically; but confirm via name/id
                    order = []
                    for i in range(ns):
                        nm = (await sel.nth(i).get_attribute("name") or "") + (await sel.nth(i).get_attribute("title") or "")
                        order.append(nm.lower())
                    def pick_idx(kind):
                        for i, nm in enumerate(order):
                            if kind in nm:
                                return i
                        return None
                    mi = pick_idx("month"); di = pick_idx("day"); yi = pick_idx("year")
                    if mi is None: mi, di, yi = 0, 1, 2
                    await sel.nth(mi).select_option(index=random.randint(1, 12))
                    await sel.nth(di).select_option(index=random.randint(1, 27))
                    await sel.nth(yi).select_option("1994")
                else:
                    # fallback: three dropdown-like divs
                    dd = page.locator("select, div[role='listbox']").first
                    print("age selects count:", ns)
                await page.locator("button:has-text('Next'), div[role='button']:has-text('Next')").first.click()
                await asyncio.sleep(4)
            else:
                print("no age step detected")

            # captcha check
            body_text = await page.inner_text("body")
            if re.search(r"verify you're human|are you a robot|puzzle", body_text, re.I):
                print("CAPTCHA/PUZZLE encountered: Instagram is asking to verify you're human. Stopping gracefully.")
                return

            # email code step
            if not re.search(r"code|confirm", body_text, re.I):
                await asyncio.sleep(3)
                body_text = await page.inner_text("body")
            if re.search(r"confirm your email|we sent.*code|enter.*code|code we sent", body_text, re.I) or True:
                print("waiting for email code step...")
                code = await get_code_from_gmail(context)
                if not code:
                    print("FAIL: could not retrieve verification code from Gmail")
                    return
                await type_code(page, code)
                await asyncio.sleep(2)
                conf = page.locator("button:has-text('Confirm'), div[role='button']:has-text('Confirm')").first
                if await conf.count():
                    try:
                        await conf.click(timeout=3000)
                    except Exception:
                        pass
                await asyncio.sleep(5)

            # popups
            for label in ("Not now", "Save your login info"):
                btn = page.locator(f"button:has-text('{label}'), div[role='button']:has-text('{label}')")
                if await btn.count():
                    try:
                        await btn.first.click(timeout=3000)
                        await asyncio.sleep(1)
                    except Exception:
                        pass

            # verify login
            ok = False
            try:
                ok = await page.locator("svg[aria-label='Home'], nav a[href='/'], a[href='/']").first.is_visible(timeout=10000)
            except Exception:
                pass
            if not ok:
                try:
                    body_text = await page.inner_text("body")
                    ok = re.search(r"Welcome to Instagram|Get started", body_text, re.I) is not None
                except Exception:
                    pass
            print(("PASS" if ok else "FAIL") + f" username={username} password={password}")
        finally:
            try:
                await page.close()
            except Exception:
                pass
            await browser.close()

asyncio.run(main())
