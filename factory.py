from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from accounts import Account, load_accounts
from config import DATA_DIR, settings
from octo_client import OctoCloudClient, OctoError, OctoTokenInvalid

PROFILES_FILE = DATA_DIR / "profiles.json"

OCTO_CSV_COLUMNS = ["name", "notes", "proxy_type", "proxy_host", "proxy_port",
                    "proxy_user", "proxy_password", "folder"]


@dataclass
class FactoryResult:
    mode: str
    created: list[dict[str, Any]]
    csv_path: Path | None
    manual_steps: list[str] | None


def _register_profiles(profiles: list[dict[str, Any]], path: Path | None = None) -> int:
    path = path or PROFILES_FILE
    import json
    existing: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    known = {p["uuid"] for p in existing}
    added = 0
    for p in profiles:
        if p["uuid"] not in known:
            existing.append(p)
            added += 1
    if added:
        path.write_text(json.dumps(existing, indent=2))
    return added


def _cloud_client() -> OctoCloudClient:
    if not settings.octo_api_token:
        raise OctoTokenInvalid("OCTO_API_TOKEN not set")
    return OctoCloudClient()


def _cloud_create(title: str, proxy: str | None = None) -> str:
    client = _cloud_client()
    body: dict[str, Any] = {"title": title}
    if proxy:
        host, port, user, password = _split_proxy(proxy)
        body["proxy"] = {"type": "http", "host": host, "port": int(port),
                         "user": user, "password": password}
    data = client._request("POST", "/profiles", json=body)
    return str(data.get("uuid") or data.get("id") or "")


def _split_proxy(proxy: str) -> tuple[str, str, str, str]:
    parts = proxy.replace("http://", "").split(":")
    while len(parts) < 4:
        parts.append("")
    return parts[0], parts[1], parts[2], parts[3]


def _attach_proxy_cloud(uuid: str, proxy: str) -> None:
    host, port, user, password = _split_proxy(proxy)
    client = _cloud_client()
    client._request("PATCH", f"/profiles/{uuid}",
                    json={"proxy": {"type": "http", "host": host, "port": int(port),
                                    "user": user, "password": password}})


def attach_proxies(proxy_map: dict[str, str]) -> dict[str, str]:
    results: dict[str, str] = {}
    for uuid, proxy in proxy_map.items():
        try:
            _attach_proxy_cloud(uuid, proxy)
            results[uuid] = "attached"
        except OctoError as exc:
            results[uuid] = f"failed: {exc}"
    return results


def create_profiles(account_batch: list[Account], label_prefix: str = "bot") -> FactoryResult:
    """Create one Octo profile per account. Cloud API first; CSV import fallback."""
    created: list[dict[str, Any]] = []
    try:
        for i, acct in enumerate(account_batch):
            uuid = _cloud_create(f"{label_prefix}-{i + 1:03d}", acct.proxy or None)
            created.append({"uuid": uuid, "label": f"{label_prefix}-{i + 1:03d}",
                            "email": acct.email})
        if created:
            _register_profiles(created)
        return FactoryResult(mode="cloud", created=created, csv_path=None, manual_steps=None)
    except OctoError:
        pass
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    csv_path = DATA_DIR / f"octo_import_{timestamp}.csv"
    with csv_path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(OCTO_CSV_COLUMNS)
        for i, acct in enumerate(account_batch):
            name = f"{label_prefix}-{i + 1:03d}"
            notes = acct.email
            notes += f" | app_pw={'yes' if acct.imap_pass else 'no'}"
            notes += f" | 2fa={'yes' if acct.extra else 'no'}"
            if acct.proxy:
                host, port, user, password = _split_proxy(acct.proxy)
                w.writerow([name, notes, "http", host, port, user, password, "botfarm"])
            else:
                w.writerow([name, notes, "", "", "", "", "", "botfarm"])
            created.append({"label": name, "email": acct.email, "uuid": None})
    manual_steps = [
        f"Open the Octo desktop app and go to Profiles -> Import.",
        f"Drag {csv_path.name} into the import dialog (or use Bulk import -> CSV).",
        "Map columns: name -> Name, notes -> Notes, proxy_* -> Proxy fields, folder -> Folder.",
        "Confirm import; profiles appear in the 'botfarm' folder.",
        "Re-run this server's Bots tab (or GET /api/bots/refresh) to pick up new UUIDs.",
    ]
    return FactoryResult(mode="csv_import", created=created, csv_path=csv_path,
                         manual_steps=manual_steps)


def create_profiles_from_accounts_csv(text: str, label_prefix: str = "bot") -> FactoryResult:
    from accounts import parse_accounts
    return create_profiles(parse_accounts(text), label_prefix)


def sync_local_registry_to_csv(path: Path | None = None) -> list[dict[str, Any]]:
    """Write current profiles.json registry into an import CSV for manual merge."""
    import json
    path = path or PROFILES_FILE
    profiles: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    out = DATA_DIR / f"octo_import_registry_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(OCTO_CSV_COLUMNS)
        for p in profiles:
            notes = (p.get("email") or "") + " | registry"
            w.writerow([p.get("label", p["uuid"][:8]), notes, "", "", "", "", "", "botfarm"])
    return profiles


if __name__ == "__main__":
    result = create_profiles(load_accounts()[:3], "seed")
    print(f"mode={result.mode} created={len(result.created)} csv={result.csv_path}")
