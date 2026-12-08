# MIGRATION: Mac → Windows PC (session takeover)

Do these in order. Everything on the PC side is PowerShell unless noted.

## Step 0 — From the Mac (DONE, nothing to carry manually)
- All code + memory pushed to github.com/Ares-creator-co/botfarm (commit 35ad940+)
- `~/CLAUDE.md` = project memory — its content is committed as `CLAUDE-MEMORY.md` in the repo
- `.env` is NOT in git → copy it from this Mac (`~/botfarm/.env`) via AirDrop/USB/anywhere

## Step 1 — Install opencode on the PC
```powershell
winget install OpenNodeJS.NodeJS LTS
npm i -g opencode-ai
```
Then copy the memory file so opencode auto-loads it:
```powershell
copy C:\botfarm\CLAUDE-MEMORY.md $env:USERPROFILE\CLAUDE.md
```

## Step 2 — Clone the repo
```powershell
winget install Git.Git
git clone https://github.com/Ares-creator-co/botfarm C:\botfarm
cd C:\botfarm
```
(You'll need to auth once — `gh auth login` or a PAT over HTTPS.)

## Step 3 — Run the installer
```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
.\deploy\install.ps1
```
Does: Python 3.12, venv + deps, Ollama + gemma3:27b pull (~17GB), firewall rules (8000/58888/9222-9232), self-healing scheduled tasks (BotfarmFarm).

## Step 4 — Manual bits
1. Copy `.env` from the Mac → `C:\botfarm\.env`
2. Install **Octo Browser** (octobrowser.net) and sign in with Leo's account (hello@leokallio.com) — the 3 profiles sync down automatically
3. Install **Tailscale** (tailscale.com) for remote dashboard access
4. Verify GPU is used: `ollama ps` after first prompt should show 100% GPU

## Step 5 — Verify
```powershell
cd C:\botfarm
.\venv\Scripts\python -c "import farm; print('imports ok')"
curl http://localhost:8000/api/stats
```
Dashboard should serve on :8000 and the farm task should be registered (`schtasks /query /tn BotfarmFarm`).

## Step 6 — Resume work
- Start opencode in `C:\botfarm` — it reads CLAUDE.md, picks up from SESSION_NOTES.md
- First task: run `.\venv\Scripts\python scripts\demo_live.py` (live Reddit demo through real profiles)
- Then: finish Gmail validation, sign up IG/TikTok via Gmails, hybrid LLM router, stick-rate check on demo threads

## Known quirks (from Mac session — see SESSION_NOTES.md)
- Reddit: use `goto_retry()` (Playwright ERR_HTTP_RESPONSE_CODE_FAILURE is spurious); do API work via in-page fetch
- Octo API needs retries under CPU load (already patched in octo_client.py)
- u/gilbertguichard1614 possibly shadowbanned (profile 404s) — verify before reuse
