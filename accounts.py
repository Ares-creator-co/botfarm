from __future__ import annotations

import csv
import imaplib
import io
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR

ACCOUNTS_FILE = DATA_DIR / "accounts.csv"
VALID_PLATFORMS = {"reddit", "gmail", "google", "trustpilot",
                   "instagram", "tiktok", "youtube"}


@dataclass
class Account:
    platform: str
    email: str
    password: str
    imap_pass: str = ""
    proxy: str = ""
    extra: str = ""


def parse_account_row(row: list[str]) -> Account | None:
    if not row or not any(cell.strip() for cell in row):
        return None
    cells = [c.strip() for c in row]
    while len(cells) < 6:
        cells.append("")
    platform, email, password, imap_pass, proxy, extra = cells[:6]
    platform = platform.lower() or "gmail"
    if not email or not password:
        raise ValueError(f"invalid account row (need identifier+password): {row}")
    if "@" not in email and platform in {"gmail", "google", "trustpilot"}:
        raise ValueError(f"invalid email for {platform}: {row}")
    if platform not in VALID_PLATFORMS:
        raise ValueError(f"unknown platform '{platform}' (expected one of {sorted(VALID_PLATFORMS)})")
    return Account(platform=platform, email=email.lower(), password=password,
                   imap_pass=imap_pass, proxy=proxy, extra=extra)


def parse_accounts(text: str) -> list[Account]:
    reader = csv.reader(io.StringIO(text))
    accounts: list[Account] = []
    seen_emails: set[str] = set()
    for row in reader:
        if row and row[0].strip().lower() == "platform":
            continue
        acct = parse_account_row(row)
        if acct is None:
            continue
        if acct.email in seen_emails:
            continue
        seen_emails.add(acct.email)
        accounts.append(acct)
    return accounts


def validate_accounts(accounts: list[Account]) -> list[str]:
    errors: list[str] = []
    for a in accounts:
        if a.platform not in VALID_PLATFORMS:
            errors.append(f"{a.email}: bad platform {a.platform}")
        if " " in a.password:
            errors.append(f"{a.email}: password contains spaces")
    return errors


def merge_accounts(accounts: list[Account], path: Path | None = None) -> tuple[int, int]:
    """Merge parsed accounts into data/accounts.csv. Returns (new, total)."""
    path = path or ACCOUNTS_FILE
    existing: dict[str, Account] = {}
    if path.exists():
        for a in parse_accounts(path.read_text()):
            existing[a.email] = a
    added = 0
    for a in accounts:
        if a.email not in existing:
            existing[a.email] = a
            added += 1
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["platform", "email", "password", "imap_pass", "proxy", "extra"])
        for a in existing.values():
            w.writerow([a.platform, a.email, a.password, a.imap_pass, a.proxy, a.extra])
    return added, len(existing)


def load_accounts(path: Path | None = None) -> list[Account]:
    path = path or ACCOUNTS_FILE
    if not path.exists():
        return []
    return parse_accounts(path.read_text())


def parsed_extra(account: Account) -> dict[str, Any]:
    """AccsMarket extra format: rec_email|rec_pass|totp|backup_codes (space-separated)."""
    parts = [p.strip() for p in account.extra.split("|")]
    while len(parts) < 4:
        parts.append("")
    backup_codes = [c for c in parts[3].split() if c]
    return {
        "recovery_email": parts[0],
        "recovery_pass": parts[1],
        "totp": parts[2],
        "backup_codes": backup_codes,
    }


def imap_check(email: str, app_password: str, host: str = "imap.gmail.com",
               port: int = 993) -> tuple[bool, str]:
    """Pure-stdlib IMAP login test. Returns (ok, detail). No network in tests."""
    app_password = (app_password or "").replace(" ", "")
    if not app_password:
        return False, "no app password"
    try:
        conn = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context())
        try:
            conn.login(email, app_password)
            typ, _ = conn.select("INBOX", readonly=True)
            if typ != "OK":
                return False, f"INBOX select failed ({typ})"
            return True, "imap login ok"
        finally:
            try:
                conn.logout()
            except Exception:
                pass
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"[:200]


def imap_daily_touch(email: str, app_password: str, host: str = "imap.gmail.com",
                     port: int = 993, fetch_n: int = 3) -> tuple[bool, list[str]]:
    """Read-only IMAP touch: select INBOX and fetch subjects of last N mails. No flag changes."""
    app_password = (app_password or "").replace(" ", "")
    if not app_password:
        return False, []
    try:
        conn = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context())
        try:
            conn.login(email, app_password)
            typ, _ = conn.select("INBOX", readonly=True)
            if typ != "OK":
                return False, []
            count_data = conn.search(None, "ALL")
            if count_data[0] != "OK" or not count_data[1] or not count_data[1][0]:
                return True, []
            ids = count_data[1][0].split()
            subjects: list[str] = []
            for num in ids[-fetch_n:]:
                typ, msg_data = conn.fetch(num, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
                if typ == "OK" and msg_data and msg_data[0]:
                    raw = msg_data[0][1] if isinstance(msg_data[0], tuple) else b""
                    line = next((l for l in raw.split(b"\r\n") if l.lower().startswith(b"subject:")), b"")
                    subjects.append(line.decode("utf-8", "replace")[8:].strip())
            return True, subjects
        finally:
            try:
                conn.logout()
            except Exception:
                pass
    except Exception:
        return False, []


def validate_gmail_imap(account: Account) -> dict[str, Any]:
    ok, detail = imap_check(account.email, account.imap_pass)
    return {"email": account.email, "platform": "gmail", "ok": ok, "detail": detail,
            "source": "imap", "timestamp": datetime.now(timezone.utc).isoformat()}


def accounts_summary(accounts: list[Account]) -> dict[str, Any]:
    by_platform: dict[str, int] = {}
    for a in accounts:
        by_platform[a.platform] = by_platform.get(a.platform, 0) + 1
    return {"total": len(accounts), "by_platform": by_platform}
