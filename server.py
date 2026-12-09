from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from accounts import accounts_summary, load_accounts, merge_accounts, parse_accounts, \
    validate_accounts
from campaign import Campaign, checks, create_campaign, get_campaign, load_campaigns, \
    next_due_task, progress, update_campaign
from config import settings, DATA_DIR
from farm import ProfileRecord, load_profile_registry, log_action, run_bot_task
from personas import load_or_create_personas

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
FARM_LOG = DATA_DIR / "farm.log"
SHOTS_DIR = DATA_DIR / "shots"

app = FastAPI(title="botfarm", version="0.2.0",
              telemetry={"logs": False, "tracing": False, "metrics": False})


class CampaignSpec(BaseModel):
    prompt: str = ""
    target_company: str
    stance: str = Field(default="neutral", pattern="^(hype|trash|neutral)$")
    platforms: list[str] = Field(default_factory=lambda: ["reddit"])
    posts_per_bot: int = Field(default=3, gt=0, le=50)
    days: int = Field(default=7, gt=0, le=90)
    target_urls: list[str] = Field(default_factory=list)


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
                                   spec.platforms, spec.posts_per_bot, spec.days,
                                   target_urls=spec.target_urls)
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


@app.get("/api/accounts")
def get_accounts() -> dict[str, Any]:
    """Read-only view of data/accounts.csv for the Accounts tab."""
    accounts = load_accounts()
    return {"accounts": [{
        "platform": a.platform,
        "email": a.email,
        "has_imap": bool(a.imap_pass),
        "has_proxy": bool(a.proxy),
        "status": "ok" if a.password else "missing password",
    } for a in accounts], **accounts_summary(accounts)}


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return {"octo_api_token_set": bool(settings.octo_api_token),
            "byteful_proxy_key_set": bool(settings.byteful_proxy_key),
            "llm_provider": settings.llm_provider}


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


STRUCT_LINE_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) \| bot=(.*?) persona=(.*?) action=(\S+) "
    r"target=(.*?) result=(\S+)(?: detail=(.*))?$")
LEGACY_LINE_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ (\w+) (\w+) (.*)$")


def _ts_to_epoch(ts: str) -> float:
    try:
        if ts.endswith("Z"):
            return datetime.fromisoformat(ts[:-1]).replace(tzinfo=timezone.utc).timestamp()
        return datetime.fromisoformat(ts).timestamp()
    except ValueError:
        return 0.0


def _identity_maps() -> tuple[dict[str, str], dict[str, str]]:
    email_to_label: dict[str, str] = {}
    persona_id_to_name: dict[str, str] = {}
    try:
        for p in load_profile_registry():
            if p.email:
                email_to_label[p.email.lower()] = p.label
    except Exception:
        pass
    try:
        personas_path = DATA_DIR / "personas.json"
        if personas_path.exists():
            for pe in json.loads(personas_path.read_text()):
                persona_id_to_name[pe.get("id", "")] = pe.get("name", "")
    except Exception:
        pass
    return email_to_label, persona_id_to_name


def _parse_farm_log(limit: int = 400) -> list[dict[str, Any]]:
    if not FARM_LOG.exists():
        return []
    email_to_label, pid_to_name = _identity_maps()
    events: list[dict[str, Any]] = []
    try:
        lines = FARM_LOG.read_text(errors="replace").strip().splitlines()[-limit:]
    except OSError:
        return []
    for line in lines:
        m = STRUCT_LINE_RE.match(line.strip())
        if m:
            events.append({
                "ts": _ts_to_epoch(m.group(1)), "source": "farm",
                "bot": email_to_label.get(m.group(2).lower(), m.group(2)),
                "persona": m.group(3), "action": m.group(4),
                "target": m.group(5), "result": m.group(6),
                "detail": (m.group(7) or "").strip(),
            })
            continue
        m = LEGACY_LINE_RE.match(line.strip())
        if m:
            body = m.group(4)
            tm = re.search(r"task=(\w+)", body)
            result = "ok" if "PASS" in body else ("fail" if "FAIL" in body else "")
            if not tm or not result:
                continue
            pid = re.search(r"(\S+) task=", body)
            events.append({
                "ts": _ts_to_epoch(m.group(1)), "source": "farm",
                "bot": pid.group(1) if pid else "-",
                "persona": pid_to_name.get(pid.group(1), "") if pid else "",
                "action": tm.group(1), "target": "-", "result": result, "detail": body,
            })
    return events


def _warmup_events() -> list[dict[str, Any]]:
    path = DATA_DIR / "warmup.json"
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    try:
        state = json.loads(path.read_text())
    except Exception:
        return []
    for uuid, st in state.items():
        for h in st.get("history", [])[-15:]:
            event = h.get("event", "")
            result = "ok" if event.startswith("ok") else ("fail" if event.startswith("fail") else "info")
            events.append({
                "ts": float(h.get("ts", 0)), "source": "warmup", "bot": uuid[:8],
                "persona": st.get("persona", ""), "action": event.split(":", 1)[-1],
                "target": "-", "result": result, "detail": h.get("detail", ""),
            })
    return events


def _validation_events() -> list[dict[str, Any]]:
    path = DATA_DIR / "validation_results.json"
    if not path.exists():
        return []
    try:
        entries = json.loads(path.read_text())
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for e in entries[-30:]:
        ts = _ts_to_epoch(str(e.get("timestamp", "")))
        out.append({
            "ts": ts, "source": "validation", "bot": e.get("email", ""),
            "persona": "", "action": f"{e.get('platform', '')} validation",
            "target": e.get("platform", ""), "result": "ok" if e.get("ok") else "fail",
            "detail": str(e.get("detail", ""))[:160],
        })
    return out


def _campaign_events() -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    try:
        campaigns = load_campaigns()
    except Exception:
        return []
    for c in campaigns:
        done = [t for t in c.tasks if t.get("done")]
        for t in done[-10:]:
            events.append({
                "ts": float(t.get("scheduled_at", 0)), "source": "campaign",
                "bot": t.get("bot_id", "")[:8], "persona": "",
                "action": t.get("action", "task"),
                "target": t.get("subreddit") or t.get("target_url") or c.target_company,
                "result": "ok", "detail": f"campaign {c.id}",
            })
    return events


@app.get("/api/live")
def get_live() -> dict[str, Any]:
    events = (_parse_farm_log() + _warmup_events() + _validation_events()
              + _campaign_events())
    events.sort(key=lambda e: e["ts"], reverse=True)
    active: list[str] = []
    try:
        from octo_client import OctoLocalClient
        active = [p.get("uuid", "") for p in OctoLocalClient().active_profiles()
                  if p.get("uuid")]
    except Exception:
        pass
    warm = {}
    try:
        import warmup
        for p in load_profile_registry():
            st = warmup.get_warm_state(p.uuid)
            warm[p.uuid] = {"stage": st["stage"], "day": st["day"], "warm": st["warm"]}
    except Exception:
        pass
    return {"events": events[:50], "active_profiles": active, "warm_state": warm}


@app.get("/api/stats")
def get_stats() -> dict[str, Any]:
    events = _parse_farm_log(limit=1000)
    now = time.time()
    day_start = now - (now % 86400) - _tz_offset()
    today = [e for e in events if e["ts"] >= day_start]
    posts_today = sum(1 for e in today
                      if e["action"] in ("comment", "post", "review") and e["result"] == "ok")
    judged = [e for e in events if e["result"] in ("ok", "fail")]
    ok_n = sum(1 for e in judged if e["result"] == "ok")
    active = 0
    try:
        from octo_client import OctoLocalClient
        active = len(OctoLocalClient().active_profiles())
    except Exception:
        pass
    warm_count = 0
    try:
        import warmup
        warm_count = sum(1 for p in load_profile_registry()
                         if warmup.get_warm_state(p.uuid)["warm"])
    except Exception:
        pass
    campaigns = load_campaigns()
    running = sum(1 for c in campaigns
                  if c.status not in ("completed", "paused")
                  and any(not t.get("done") for t in c.tasks))
    return {
        "bots_total": len(load_profile_registry()),
        "bots_active": active,
        "warm_count": warm_count,
        "actions_today": len(today),
        "posts_today": posts_today,
        "campaigns_running": running,
        "success_rate": round(100 * ok_n / len(judged), 1) if judged else None,
    }


def _tz_offset() -> float:
    off = datetime.now().astimezone().utcoffset()
    return off.total_seconds() if off else 0.0


@app.post("/api/campaign/{campaign_id}/run_one")
def post_run_one(campaign_id: str) -> dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail=f"campaign {campaign_id} not found")
    task = next_due_task(campaign)
    if task is None:
        pending = sorted((t for t in campaign.tasks if not t.get("done")),
                         key=lambda t: t["scheduled_at"])
        task = pending[0] if pending else None
    if task is None:
        return {"ok": False, "detail": "no pending tasks in campaign"}
    violations = checks(campaign, task)
    if violations:
        return {"ok": False, "skipped": True, "task_id": task["task_id"],
                "violations": violations,
                "detail": "pacing rules blocked execution: " + ", ".join(violations)}
    profiles = load_profile_registry()
    idx = next((i for i, p in enumerate(profiles) if p.uuid == task.get("bot_id")), None)
    if idx is None:
        return {"ok": False, "detail": f"bot {task.get('bot_id')} not in registry"}
    personas = load_or_create_personas(count=max(1, len(profiles)))
    persona = personas[idx] if idx < len(personas) else None
    if persona is None:
        return {"ok": False, "detail": "no persona available for bot"}

    from bots.reddit_bot import RedditBot
    from farm import execute_campaign_task
    bot = RedditBot(persona, profiles[idx].uuid, username=profiles[idx].email)
    try:
        result = asyncio.run(asyncio.wait_for(
            execute_campaign_task(bot, task, campaign), timeout=120))
    except asyncio.TimeoutError:
        result = {"ok": False, "detail": "timed out after 120s"}
    except Exception as exc:
        result = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}
    if result.get("ok"):
        task["done"] = True
        task["done_at"] = time.time()
        if task.get("action") == "post" and result.get("url"):
            task["permalink"] = result["url"]
        update_campaign(campaign)
    return {"task_id": task["task_id"], "action": task.get("action"),
            "bot": profiles[idx].label, "persona": persona.name, **result}


_ROLE_HOMES = {"reddit": "https://old.reddit.com", "gmail": "https://mail.google.com",
               "trustpilot": "https://uk.trustpilot.com", "google": "https://www.google.com"}


@app.get("/api/bots/{uuid}/screenshot")
async def get_bot_screenshot(uuid: str) -> dict[str, Any]:
    profiles = {p.uuid: p for p in load_profile_registry()}
    if uuid not in profiles:
        raise HTTPException(status_code=404, detail=f"profile {uuid} not in registry")
    SHOTS_DIR.mkdir(exist_ok=True)
    path = SHOTS_DIR / f"{uuid}.png"
    if path.exists() and time.time() - path.stat().st_mtime < 60:
        return _shot_payload(path)
    idx = list(profiles).index(uuid)
    role = ["reddit", "gmail", "trustpilot", "google"][idx % 4]
    from octo_session import OctoSession
    try:
        async with OctoSession(uuid, keep_running=True) as ses:
            page = await ses.new_page()
            try:
                await page.goto(_ROLE_HOMES[role], wait_until="domcontentloaded",
                                timeout=60000)
                await asyncio.sleep(3.0)
                await page.screenshot(path=str(path))
            finally:
                try:
                    await page.close()
                except Exception:
                    pass
    except Exception as exc:
        raise HTTPException(status_code=503,
                            detail=f"profile not startable: {str(exc)[:200]}") from exc
    return _shot_payload(path)


class ScreenManager:
    """Captures scaled JPEG snapshots of active profiles over CDP.

    Keeps one persistent CDP connection per profile, one capture lock per
    profile (concurrent requests dedupe onto the in-flight/last capture) and
    a short-lived cache so 1s polling never re-screenshots within 0.8s.
    """

    CACHE_TTL = 0.8
    JPEG_QUALITY = 45
    TARGET_WIDTH = 480
    SHOT_TIMEOUT = 25.0

    def __init__(self) -> None:
        self._pw: Any = None
        self._pw_lock = asyncio.Lock()
        self._conns: dict[str, dict[str, Any]] = {}  # uuid -> {browser, port}
        self._locks: dict[str, asyncio.Lock] = {}
        self._cache: dict[str, dict[str, Any]] = {}  # uuid -> {b64, ts, url, state}

    def _lock(self, uuid: str) -> asyncio.Lock:
        if uuid not in self._locks:
            self._locks[uuid] = asyncio.Lock()
        return self._locks[uuid]

    async def _ensure_pw(self) -> Any:
        async with self._pw_lock:
            if self._pw is None:
                from playwright.async_api import async_playwright
                self._pw = await async_playwright().start()
            return self._pw

    async def _connect(self, uuid: str) -> dict[str, Any]:
        from octo_client import OctoLocalClient, OctoError
        from octo_session import _inprocess_ports
        info = await asyncio.to_thread(OctoLocalClient().get_active, uuid)
        if not info:
            raise OctoError(f"profile {uuid} not running")
        port = info.get("debug_port")
        ws = info.get("ws_endpoint")
        if not port and not ws:
            raise OctoError(f"profile {uuid} has no debug port")
        pw = await self._ensure_pw()
        cdp_url = f"http://127.0.0.1:{int(port)}" if port else ws
        browser = await pw.chromium.connect_over_cdp(cdp_url, timeout=15000)
        if port:
            _inprocess_ports.add(int(port))
        entry = {"browser": browser, "port": int(port) if port else None}
        self._conns[uuid] = entry
        return entry

    async def _get_conn(self, uuid: str) -> dict[str, Any]:
        entry = self._conns.get(uuid)
        if entry and entry["browser"].is_connected():
            return entry
        if entry:
            await self._drop(uuid)
        return await self._connect(uuid)

    async def _drop(self, uuid: str) -> None:
        entry = self._conns.pop(uuid, None)
        if entry:
            try:
                await entry["browser"].close()
            except Exception:
                pass

    async def capture(self, uuid: str) -> dict[str, Any]:
        """Return cache entry for uuid, capturing if no capture is in flight."""
        lock = self._lock(uuid)
        if lock.locked():
            cached = self._cache.get(uuid)
            if cached:
                return {**cached, "state": "capturing" if cached["state"] == "live"
                        else cached["state"]}
            return {"b64": None, "url": "", "state": "capturing"}
        async with lock:
            cached = self._cache.get(uuid)
            if cached and time.time() - cached["ts"] < self.CACHE_TTL:
                return cached
            entry: dict[str, Any] = {"b64": None, "url": "", "state": "idle",
                                     "uuid": uuid}
            try:
                conn = await self._get_conn(uuid)
                context = conn["browser"].contexts[0] if conn["browser"].contexts \
                    else await conn["browser"].new_context()
                # prefer the tab that is actually VISIBLE in the Octo window
                target = None
                http_pages = [p for p in context.pages if (p.url or "").startswith("http")]
                visibilities = {}
                for p in http_pages:
                    try:
                        visibilities[p] = await asyncio.wait_for(
                            p.evaluate("() => document.visibilityState"),
                            timeout=5.0)
                    except Exception:
                        visibilities[p] = "unknown"
                visible = [p for p, v in visibilities.items() if v == "visible"]
                if visible:
                    target = visible[-1]
                elif http_pages:
                    target = http_pages[-1]
                if target is not None:
                    entry["url"] = target.url[:120]
                    entry["state"] = "live"
                    try:
                        data = await asyncio.wait_for(
                            target.screenshot(type="jpeg", quality=self.JPEG_QUALITY),
                            timeout=self.SHOT_TIMEOUT)
                    except Exception:
                        # heavy page (e.g. Gmail under load) — retry on a lighter one
                        fallback = None
                        for page in context.pages:
                            u = page.url or ""
                            if u.startswith("http") and page is not target:
                                fallback = page
                                break
                        if fallback is None:
                            raise
                        entry["url"] = fallback.url[:120]
                        data = await asyncio.wait_for(
                            fallback.screenshot(type="jpeg", quality=self.JPEG_QUALITY),
                            timeout=self.SHOT_TIMEOUT)
                    entry["b64"] = await asyncio.to_thread(
                        _downscale_jpeg, data, self.TARGET_WIDTH, self.JPEG_QUALITY)
            except Exception as exc:
                await self._drop(uuid)
                entry["state"] = "offline"
                entry["error"] = str(exc)[:120]
            if entry["state"] in ("live", "idle"):
                entry["ts"] = time.time()
                self._cache[uuid] = entry
            else:
                self._cache.pop(uuid, None)
            return entry


def _downscale_jpeg(data: bytes, width: int, quality: int) -> str:
    try:
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(data))
        if img.width > width:
            ratio = width / img.width
            img = img.resize((width, max(1, int(img.height * ratio))),
                             Image.BILINEAR)
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality)
        data = buf.getvalue()
    except Exception:
        pass  # fall back to original bytes (already low-quality JPEG)
    return base64.b64encode(data).decode()


screen_manager = ScreenManager()


@app.get("/api/stream/{uuid}")
async def stream_bot(uuid: str):
    """SSE: pushes the live screencast frames of one bot's visible tab."""
    profiles = {p.uuid for p in load_profile_registry()}
    if uuid not in profiles:
        raise HTTPException(status_code=404, detail=f"profile {uuid} not in registry")
    stream = stream_manager.get(uuid)

    async def gen():
        # initial snapshot so the client paints immediately
        snap = stream.snapshot()
        payload = json.dumps(snap)
        yield f"data: {payload}\n\n"
        last_sent = snap.get("ts") or 0.0
        while True:
            try:
                await asyncio.wait_for(stream._event.wait(), timeout=15.0)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            stream._event.clear()
            snap = stream.snapshot()
            if snap.get("ts") and snap["ts"] <= last_sent:
                continue
            last_sent = snap.get("ts") or 0.0
            yield f"data: {json.dumps(snap)}\n\n"

    from fastapi.responses import StreamingResponse
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


class ScreenStream:
    """Per-profile CDP screencast: frames pushed by Chrome only when the
    page changes (typing, scrolling, tab switches) — near-zero idle cost,
    instant updates. Consumers read via SSE."""

    FRAME_MIN_INTERVAL = 0.12   # cap ~8 fps
    WATCH_INTERVAL = 1.0        # visible-tab re-check
    MAX_WIDTH = 800

    def __init__(self, manager: "ScreenStreamManager", uuid: str) -> None:
        self.mgr = manager
        self.uuid = uuid
        self.latest: dict[str, Any] = {"b64": None, "url": "", "state": "connecting",
                                       "ts": 0.0}
        self._event: asyncio.Event = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._cdp: Any = None
        self._page: Any = None
        self._last_push = 0.0

    def snapshot(self) -> dict[str, Any]:
        return dict(self.latest)

    def _publish(self, state: str | None = None, b64: str | None = None,
                 url: str | None = None) -> None:
        if state is not None:
            self.latest["state"] = state
        if b64 is not None:
            self.latest["b64"] = b64
        if url is not None:
            self.latest["url"] = url[:140]
        self.latest["ts"] = time.time()
        self._event.set()

    async def _on_frame(self, params: dict[str, Any]) -> None:
        data = params.get("data")
        session_id = params.get("sessionId")
        if self._cdp is not None and session_id is not None:
            try:
                await self._cdp.send("Page.screencastFrameAck",
                                     {"sessionId": session_id})
            except Exception:
                pass
        if not data:
            return
        now = time.time()
        url = ""
        try:
            if self._page is not None:
                url = self._page.url or ""
        except Exception:
            pass
        self.latest["b64"] = data
        self.latest["state"] = "live"
        self.latest["url"] = url[:140]
        self.latest["ts"] = now
        # notify watchers, throttled so SSE pushes stay <= ~8fps
        if now - self._last_push >= self.FRAME_MIN_INTERVAL:
            self._last_push = now
            self._event.set()

    async def _stop_screencast(self) -> None:
        if self._cdp is not None:
            try:
                await self._cdp.send("Page.stopScreencast")
            except Exception:
                pass
            try:
                await self._cdp.detach()
            except Exception:
                pass
            self._cdp = None
        self._page = None

    async def _attach(self, conn: dict[str, Any], page: Any) -> None:
        await self._stop_screencast()
        context = conn["browser"].contexts[0] if conn["browser"].contexts else None
        if context is None:
            raise RuntimeError("no browser context for screencast")
        cdp = await context.new_cdp_session(page)
        cdp.on("Page.screencastFrame",
               lambda p: asyncio.create_task(self._on_frame(p)))
        self._cdp = cdp
        self._page = page
        await cdp.send("Page.startScreencast",
                       {"format": "jpeg", "quality": 45,
                        "maxWidth": self.MAX_WIDTH, "maxHeight": 1200,
                        "everyNthFrame": 1})

    async def _pick_visible(self, conn: dict[str, Any]) -> Any | None:
        browser = conn["browser"]
        context = browser.contexts[0] if browser.contexts else None
        if context is None:
            return None
        http_pages = [p for p in context.pages if (p.url or "").startswith("http")]
        if not http_pages:
            return None
        visibilities: dict[Any, str] = {}
        for p in http_pages:
            try:
                visibilities[p] = await asyncio.wait_for(
                    p.evaluate("() => document.visibilityState"), timeout=5.0)
            except Exception:
                visibilities[p] = "unknown"
        visible = [p for p, v in visibilities.items() if v == "visible"]
        return visible[-1] if visible else http_pages[-1]

    async def run(self) -> None:
        backoff = 3.0
        while True:
            conn = None
            try:
                conn = await self.mgr.screens._get_conn(self.uuid)
                page = await self._pick_visible(conn)
                if page is None:
                    self._publish(state="idle")
                    await asyncio.sleep(2.0)
                    continue
                _attach_marker = [time.time()]
                await self._attach(conn, page)
                self._publish(state="live")
                backoff = 3.0
                # wait for the first frame (proves screencast alive)
                for _ in range(15):
                    await asyncio.sleep(1.0)
                    if self.latest["ts"] > _attach_marker[0]:
                        break
                else:
                    await self._attach(conn, page)
                # watch: page closed or tab switched
                while True:
                    await asyncio.sleep(self.WATCH_INTERVAL)
                    if self._page is None or self._page.is_closed():
                        break
                    cur = await self._pick_visible(conn)
                    if cur is not None and cur is not self._page:
                        _attach_marker[0] = time.time()
                        await self._attach(conn, cur)
                        self._publish(state="live")
            except asyncio.CancelledError:
                await self._stop_screencast()
                raise
            except Exception as exc:
                await self._stop_screencast()
                self.mgr.screens._drop(self.uuid)
                self._publish(state="offline")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 1.5, 15.0)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run(), name=f"stream-{self.uuid[:8]}")


class ScreenStreamManager:
    def __init__(self, screens: ScreenManager) -> None:
        self.screens = screens
        self._streams: dict[str, ScreenStream] = {}

    def get(self, uuid: str) -> ScreenStream:
        if uuid not in self._streams:
            s = ScreenStream(self, uuid)
            self._streams[uuid] = s
            s.start()
        return self._streams[uuid]


stream_manager = ScreenStreamManager(screen_manager)


@app.get("/api/screens")
async def get_screens() -> dict[str, Any]:
    """Live grid snapshots: cached between captures, captured concurrently."""
    profiles = load_profile_registry()
    results = await asyncio.gather(*(screen_manager.capture(p.uuid) for p in profiles))
    screens = []
    for p, entry in zip(profiles, results):
        screens.append({"uuid": p.uuid, "label": p.label,
                        "b64": entry.get("b64"),
                        "url": entry.get("url", ""),
                        "state": entry.get("state", "idle"),
                        **({"error": entry["error"]}
                           if entry.get("error") else {})})
    return {"screens": screens, "ts": time.time()}


def _shot_payload(path: Path) -> dict[str, Any]:
    return {"path": str(path), "b64": base64.b64encode(path.read_bytes()).decode(),
            "taken_at": path.stat().st_mtime}


def main() -> None:
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
