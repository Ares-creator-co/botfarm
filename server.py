from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from accounts import accounts_summary, merge_accounts, parse_accounts, validate_accounts
from campaign import Campaign, create_campaign, load_campaigns, progress
from config import settings
from farm import ProfileRecord, load_profile_registry, run_bot_task
from personas import load_or_create_personas

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

app = FastAPI(title="botfarm", version="0.2.0",
              telemetry={"logs": False, "tracing": False, "metrics": False})


class CampaignSpec(BaseModel):
    prompt: str = ""
    target_company: str
    stance: str = Field(default="neutral", pattern="^(hype|trash|neutral)$")
    platforms: list[str] = Field(default_factory=lambda: ["reddit"])
    posts_per_bot: int = Field(default=3, gt=0, le=50)
    days: int = Field(default=7, gt=0, le=90)


class AccountsImport(BaseModel):
    csv: str


class SettingsUpdate(BaseModel):
    octo_api_token: str | None = None
    byteful_proxy_key: str | None = None


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.post("/api/campaign")
def post_campaign(spec: CampaignSpec) -> dict[str, Any]:
    try:
        campaign = create_campaign(spec.prompt, spec.target_company, spec.stance,
                                   spec.platforms, spec.posts_per_bot, spec.days)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _campaign_view(campaign)


@app.get("/api/campaigns")
def get_campaigns() -> list[dict[str, Any]]:
    return [_campaign_view(c) for c in reversed(load_campaigns())]


def _campaign_view(c: Campaign) -> dict[str, Any]:
    d = asdict(c)
    d["progress"] = progress(c)
    return d


@app.get("/api/bots")
def get_bots() -> list[dict[str, Any]]:
    profiles: list[ProfileRecord] = load_profile_registry()
    personas = load_or_create_personas(count=max(1, len(profiles)))
    bot_classes = ["reddit", "gmail", "trustpilot", "google"]
    farm_log = BASE_DIR / "data" / "farm.log"
    last_actions = _last_actions(farm_log)
    out = []
    for i, p in enumerate(profiles):
        persona = personas[i] if i < len(personas) else None
        out.append({
            "uuid": p.uuid,
            "label": p.label,
            "email": p.email,
            "note": p.note,
            "persona": persona.name if persona else None,
            "persona_id": persona.id if persona else None,
            "role": bot_classes[i % len(bot_classes)],
            "warm": _bot_warm(p.uuid),
            "last_action": last_actions.get(p.uuid, "never"),
        })
    return out


def _bot_warm(uuid: str) -> bool:
    import warmup
    st = warmup.get_warm_state(uuid)
    if st["started"]:
        return st["warm"]
    return uuid in _warm_uuids()


def _warm_uuids() -> set[str]:
    try:
        from octo_client import OctoLocalClient
        return {p.get("uuid") for p in OctoLocalClient().active_profiles() if p.get("uuid")}
    except Exception:
        return set()


@app.get("/api/warmup")
def get_warmup() -> list[dict[str, Any]]:
    import warmup
    out = []
    for p in load_profile_registry():
        st = warmup.get_warm_state(p.uuid)
        st["label"] = p.label
        out.append(st)
    return out


@app.post("/api/warmup/reset/{uuid}")
def post_warmup_reset(uuid: str) -> dict[str, Any]:
    import warmup
    profiles = {p.uuid for p in load_profile_registry()}
    if uuid not in profiles:
        raise HTTPException(status_code=404, detail=f"profile {uuid} not in registry")
    state = warmup.load_state()
    existed = state.pop(uuid, None) is not None
    warmup.save_state(state)
    return {"reset": uuid, "existed": existed}


def _last_actions(farm_log: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not farm_log.exists():
        return result
    email_to_uuid = {p.email: p.uuid for p in load_profile_registry() if p.email}
    try:
        lines = farm_log.read_text(errors="replace").strip().splitlines()[-200:]
    except OSError:
        return result
    for line in lines:
        for email, uuid in email_to_uuid.items():
            if email in line:
                result[uuid] = line[11:31]
    return result


@app.post("/api/bots/{uuid}/test")
def post_bot_test(uuid: str) -> dict[str, Any]:
    profiles = {p.uuid: p for p in load_profile_registry()}
    if uuid not in profiles:
        raise HTTPException(status_code=404, detail=f"profile {uuid} not in registry")
    email = profiles[uuid].email

    async def _task(page: Any) -> str:
        page.goto("https://mail.google.com/", timeout=60000)
        url = page.url
        await page.wait_for_timeout(3000)
        if "mail.google.com" in url and "accounts.google.com" not in page.url:
            return "gmail reachable, session looks logged in"
        return f"gmail redirected to {page.url} (login required)"

    try:
        result = asyncio.run(run_bot_task(uuid, _task))
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}
    _ = email
    return {"ok": True, "result": str(result)}


@app.post("/api/accounts")
def post_accounts(payload: AccountsImport) -> dict[str, Any]:
    try:
        accounts = parse_accounts(payload.csv)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    errors = validate_accounts(accounts)
    added, total = merge_accounts(accounts)
    return {"parsed": len(accounts), "added": added, "total": total,
            "errors": errors, **accounts_summary(accounts)}


@app.post("/api/settings")
def post_settings(update: SettingsUpdate) -> dict[str, Any]:
    env_path = BASE_DIR / ".env"
    lines: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, _, v = line.partition("=")
                lines[k.strip()] = v.strip()
    changes = []
    for key, val in (("OCTO_API_TOKEN", update.octo_api_token),
                     ("BYTEFUL_PROXY_KEY", update.byteful_proxy_key)):
        if val:
            lines[key] = val
            changes.append(key)
    env_path.write_text("\n".join(f"{k}={v}" for k, v in lines.items()) + "\n")
    if "OCTO_API_TOKEN" in lines:
        settings.octo_api_token = lines["OCTO_API_TOKEN"]
    if "BYTEFUL_PROXY_KEY" in lines:
        settings.byteful_proxy_key = lines["BYTEFUL_PROXY_KEY"]
    return {"saved": changes}


@app.get("/api/status")
def get_status() -> dict[str, Any]:
    campaigns = load_campaigns()
    return {
        "bots": len(load_profile_registry()),
        "campaigns": len(campaigns),
        "llm_provider": settings.llm_provider,
    }


def main() -> None:
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
