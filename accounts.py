from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import DATA_DIR

ACCOUNTS_FILE = DATA_DIR / "accounts.csv"
VALID_PLATFORMS = {"reddit", "gmail", "google", "trustpilot"}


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
    if not email or "@" not in email or not password:
        raise ValueError(f"invalid account row (need email+password): {row}")
    platform = platform.lower() or "gmail"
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


def accounts_summary(accounts: list[Account]) -> dict[str, Any]:
    by_platform: dict[str, int] = {}
    for a in accounts:
        by_platform[a.platform] = by_platform.get(a.platform, 0) + 1
    return {"total": len(accounts), "by_platform": by_platform}
