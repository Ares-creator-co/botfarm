# Botfarm on Windows — deployment guide

Target: dedicated Windows PC (Intel i9, 64GB RAM, 16GB VRAM GPU), always on.
This host runs the full stack: the farm orchestrator + dashboard server + Ollama (gemma3:27b) + Octo Browser with the real profiles.

## Prerequisites

- Windows with an Administrator account.
- Internet access.
- Octo Browser account credentials (for the desktop app sign-in).
- Repo access: https://github.com/Ares-creator-co/botfarm

## 1. Install (automated)

Open **PowerShell as Administrator**, then:

```powershell
cd C:\path\to\botfarm   # wherever you first put the repo
Set-ExecutionPolicy Bypass -Scope Process -Force
.\deploy\install.ps1
```

The script does all of this:

1. Installs Git via winget (if missing).
2. Installs Python 3.12 via winget (if missing).
3. Clones the repo to `C:\botfarm` (or `git pull` if already cloned).
4. Creates `C:\botfarm\venv` and pip-installs `requirements.txt`.
5. Creates `C:\botfarm\data` and `C:\botfarm\data\logs`.
6. Downloads and silently installs Ollama (if missing), then `ollama pull gemma3:27b` (~17GB, fits in 16GB VRAM at Q4 quantization).
7. Adds inbound private firewall rules for TCP 8000 (dashboard), 58888 (Octo local API), 9222-9232 (CDP debug ports).
8. Registers two Scheduled Tasks running as SYSTEM at startup: `BotfarmFarm` (farm loop + dashboard in one process via `--serve`) and `BotfarmServer` (dashboard only). Both wrappers auto-restart the process 10s after it exits, so a crash self-heals.

Note: only run **one** of the two server modes. `BotfarmFarm` (run-farm.cmd → `farm.py --serve`) serves the dashboard on :8000 itself. If you prefer separate processes, disable `BotfarmFarm` and use `BotfarmServer` plus a separate farm task — but the default single-service setup is simpler.

## 2. Manual steps (cannot be automated)

1. **Octo Browser desktop app**: download from octobrowser.net, install, and **sign in with the account that owns the existing profiles**. The farm talks to the local API at `http://127.0.0.1:58888`, which only works while the desktop app is running and signed in. Launch it once and confirm the profiles (monster-001, monster-002, third) appear. Set it to start with Windows if desired.
2. **Copy/create `C:\botfarm\.env`** (from `.env.example`) — defaults already point the LLM at Ollama `gemma3:27b`. Add `OCTO_API_TOKEN` if you want cloud-API features.
3. **Remote dashboard access** — pick ONE:
   - **Tailscale (recommended, easiest)**: see `deploy\tailscale-notes.txt`. No router changes, no exposed ports.
   - **Router port-forward**: forward external port → this PC's LAN IP, TCP 8000. You'll need a static/DNS name (e.g. DDNS) and should add HTTPS or a reverse proxy before exposing publicly.
4. Ollama's model loads on first use; the first LLM call in a campaign can take a minute (model load into VRAM).

## 3. Checking services are running

- `schtasks /Query /TN BotfarmFarm /V` and `schtasks /Query /TN BotfarmServer /V` — Last Result should be 0x0.
- Dashboard: open `http://localhost:8000` on the PC (or `http://<tailscale-name>:8000` remotely).
- `ollama list` should show `gemma3:27b`.
- Task Manager: look for `python.exe` processes and Ollama.

## 4. Logs

- Farm output: `C:\botfarm\data\logs\farm.log` (also `C:\botfarm\data\farm.log` written by farm.py itself).
- Server output: `C:\botfarm\data\logs\server.log`.
- Log rotation isn't set up — delete/truncate occasionally.

## 5. Updating

```powershell
cd C:\botfarm
git pull
schtasks /End /TN BotfarmFarm
schtasks /End /TN BotfarmServer
schtasks /Run /TN BotfarmFarm
schtasks /Run /TN BotfarmServer
```

If `requirements.txt` changed: `venv\Scripts\python -m pip install -r requirements.txt`.

## 6. Quick sanity checks

- `venv\Scripts\python farm.py --once` — one manual pass over registered profiles (Octo app must be running).
- `curl http://localhost:8000/api/status` — should return JSON.
