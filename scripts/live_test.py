from __future__ import annotations

import asyncio
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from farm import load_profile_registry
from bots.gmail_bot import GmailBot
from bots.trustpilot_bot import TrustpilotBot
from octo_client import OctoLocalClient
from octo_session import OctoSession, OctoError
from personas import load_or_create_personas

TARGET_UUID = "f399774fddeb470bbff095be7d1d7912"


def report(step: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {step}" + (f" — {detail}" if detail else ""))


async def main() -> None:
    client = OctoLocalClient()
    try:
        active = client.active_profiles()
        print(f"active profiles: {[p['uuid'][:8] for p in active]}")
    except OctoError as exc:
        report("octo_local_api", False, str(exc))
        return
    report("octo_local_api", True, f"{len(active)} active")

    uuid = TARGET_UUID
    if not any(p["uuid"] == uuid for p in active) and active:
        uuid = active[0]["uuid"]
    print(f"target profile: {uuid}")

    profiles = load_profile_registry()
    persona = load_or_create_personas(count=len(profiles))[0]
    gmail = GmailBot(persona, uuid)
    trust = TrustpilotBot(persona, uuid)

    try:
        async with OctoSession(uuid, keep_running=True) as ses:
            page = await ses.new_page()
            try:
                try:
                    status = await gmail.check_login(page)
                    report("gmail_login_check", True,
                           f"logged_in={status['logged_in']} label={status['account_label']!r}")
                except Exception as exc:
                    report("gmail_login_check", False, str(exc))

                try:
                    mails = await gmail.open_mail(page, n=3)
                    for m in mails:
                        print(f"    mail[{m.index}]: from={m.sender!r} subject={m.subject!r}")
                    report("gmail_open_mail", True, f"{len(mails)} mails read")
                except Exception as exc:
                    report("gmail_open_mail", False, str(exc))

                try:
                    status = await trust.check_login_status(page)
                    report("trustpilot_login_status", True,
                           f"logged_in={status['logged_in']} label={status['label']!r}")
                except Exception as exc:
                    report("trustpilot_login_status", False, str(exc))
            finally:
                try:
                    await page.close()
                except Exception:
                    pass
    except Exception as exc:
        report("octo_session", False, f"{exc.__class__.__name__}: {exc}")
        traceback.print_exc()
        return
    report("octo_session", True, f"attached + detached (keep_running=True)")


if __name__ == "__main__":
    asyncio.run(main())
