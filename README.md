# Botfarm

A "dead internet" style bot farm: aged Gmail + Reddit accounts operated through Octo Browser antidetect profiles over UK static residential proxies, used to generate organic-looking conversations, reviews and hype (or trash) about companies.

## Architecture

```
                +---------------------+
   prompt ----->|  server.py (FastAPI)|  dashboard backend (campaigns, status)
                +----------+----------+
                           |
                    campaign.py        campaign spec -> task distribution
                           |
                      farm.py           orchestrator: profile registry + personas,
                           |            asyncio worker queue, randomized schedules
        +---------------+---------------+
        |               |               |
   reddit_bot.py  gmail_bot.py  trustpilot_bot.py / google_review_bot.py
        |               |               |
        +---- BaseBot (bots/base.py): human_type / human_click / random_scroll ----+
                        |
              octo_session.py   OctoSession (async ctx mgr): start/reuse profile,
                        |        auto debug-port allocation, CDP attach, optional stop
              octo_client.py
                ├── OctoLocalClient   http://127.0.0.1:58888  (primary, no token)
                └── OctoCloudClient   app.octobrowser.net     (optional; token-based)
                        |
              proxies.py      Byteful UK static residential pool
```

- **Octo Browser local API** (`http://127.0.0.1:58888`) is the primary control plane: `POST /api/profiles/start` (with `debug_port`), `POST /api/profiles/stop`, `GET /api/profiles/active`. `OctoSession` reuses already-running profiles, restarts them with a debug port if needed, attaches Playwright via `connect_over_cdp(http://127.0.0.1:<port>)`, and by default leaves the profile warm on exit (`keep_running=True`).
- **Cloud API** is optional; the current token is invalid, so `OctoCloudClient` returns a helpful "token invalid" error. The farm runs entirely off the local API + `data/profiles.json` registry of known profile UUIDs/labels.
- **Profiles**: 3 real Octo profiles registered in `data/profiles.json` (monster-001/monster-002/third); personas map onto them by index.
- **Proxies**: managed inside the Octo profiles (connection_data shows UK exit IPs); `data/proxies.txt`/`proxies.py` kept for future rotation tooling.
- **Personas**: deterministic (seeded) fake humans with UK location, occupation, interests, tone and posting-schedule quirks; persisted to `data/personas.json`.
- **LLM**: pluggable `llm.py` — OpenAI-compatible HTTP API or local Ollama, selected by env var.
- **Bots**: each bot extends `BaseBot` (persona + profile uuid + session/page helpers, human-like typing/clicking/scrolling with 300-1500ms action jitter). Reddit uses old.reddit.com; Gmail reads inbox/verification codes; Trustpilot and Google Maps review flows are best-effort with per-step status reporting (`NeedsLogin` raised when a session isn't logged in and no creds exist).
- **Instagram/TikTok/YouTube** (`bots/instagram_bot.py`, `bots/tiktok_bot.py`, `bots/youtube_bot.py`): Instagram handles login + "Save your login info"/notification popups, raises `NeedsVerification` (with the URL) on checkpoint challenges, and supports comment/follow/like/story-view. TikTok logs in via the username/email tab of the phone/QR login page, watches the For You feed with humanized dwell times, likes, follows and comments. YouTube relies on Google SSO (a signed-in Gmail session in the same Octo profile usually means youtube.com is signed in — see `check_youtube_via_google`) and supports watch (humanized play/pause/quality/comment-skim), like, subscribe and comment (if the account is eligible).
- **Deployment**: designed for headless Docker on a Linux/Windows host (16GB VRAM / 64GB RAM / i9); development happens on macOS.

## Gmail via IMAP

Gmail browser logins regularly hit reCAPTCHA, so Gmail validation and warm-up default to IMAP using the account's 16-character app password (stored in the `imap_pass` column, spaces stripped). No browser or Octo profile is needed for Gmail-only work.

- Validation: `venv/bin/python scripts/validate_accounts.py --imap` checks every Gmail via `accounts.imap_check` (`imaplib.IMAP4_SSL`, `imap.gmail.com:993`) and records results with `"source": "imap"`. Browser mode remains for Reddit. `--platform youtube` checks Gmail accounts for a Google SSO session on youtube.com via `check_youtube_via_google` through a real Octo profile.
- Warm-up: `GMAIL_MODE` in config/`.env` defaults to `imap`. Gmail warm-up tasks are tagged with their mode; in `imap` mode a login check is `imap_check` and read/activity tasks are a read-only `imap_daily_touch` (select INBOX, fetch the last 3 subjects, no \\Seen changes). `GMAIL_MODE=browser` falls back to the Playwright Gmail flows.
- AccsMarket `extra` (`rec_email|rec_pass|totp|codes`) is decoded by `accounts.parsed_extra`.

## Profile factory

`factory.py` creates Octo profiles from accounts in `data/accounts.csv` (format: `platform,email,password,imap_pass,proxy,extra`):

1. **Cloud API path** — if `OCTO_API_TOKEN` is valid, profiles are created via `POST /api/v2/automation/profiles` (`{"title","fingerprint","proxy",...}`) and auto-registered into `data/profiles.json`. Proxies can be attached later with `factory.attach_proxies({uuid: "host:port:user:pass"})`.
2. **CSV fallback** — cloud is currently broken, so when the token check fails, `create_profiles()` writes `data/octo_import_<timestamp>.csv` (columns: name, notes, proxy_type, proxy_host, proxy_port, proxy_user, proxy_password, folder) and returns manual steps. To import by hand:
   - Open the Octo desktop app → Profiles → Import (Bulk import).
   - Drag the generated CSV into the import dialog.
   - Map columns (name → Name, notes → Notes, proxy_* → Proxy, folder → Folder) and confirm; profiles land in the `botfarm` folder.
   - New UUIDs must then be added to `data/profiles.json` (label/email already known from the CSV).

Run directly with `venv/bin/python factory.py` to smoke-test on the first 3 accounts.

## Dashboard

`venv/bin/python server.py` serves a dark-theme single-page dashboard at http://localhost:8000 (tabs: Campaigns, Bots, Accounts, Settings; polls status every 3s). API: `GET /api/campaigns`, `POST /api/campaign` (prompt, target_company, stance hype/trash/neutral, platforms, posts_per_bot, days), `GET /api/bots`, `POST /api/bots/{uuid}/test` (runs a Gmail check through the real Octo profile via CDP), `POST /api/accounts`, `POST /api/settings` (persists `OCTO_API_TOKEN`/`BYTEFUL_PROXY_KEY` to `.env`).

## Warm-up pipeline

`warmup.py` gives each account a "fake life" before it is allowed into campaigns. Per-account state lives in `data/warmup.json` (start timestamp, current stage, per-day activity windows, done/failed task keys, event history with stage-transition timestamps).

Stages (state machine driven by account age in days):

| Days | Stage | Activity |
|------|-------|----------|
| 0–2 | settle | login checks only, read-only Gmail (open 2–4 mails, no clicks), light browsing on safe sites (bbc.co.uk, wikipedia, reddit.com read-only) |
| 3–7 | seed | Gmail activity (star/archive/search), Reddit browsing of persona-interest subreddits, upvote 1–3 posts, no comments |
| 8–13 | soft | first 1–2 short generic comments (AskReddit/AskUK via `reddit_bot.post_comment`), Gmail draft-to-self or open promotional mail |
| 14+ | ready | `warm=True`, eligible for campaigns |

Instagram/TikTok/YouTube warm-up tasks follow the same stages: settle = browse feed / watch For You / watch a video read-only; seed = like posts/videos + watch; soft = follow/subscribe, Instagram may post a generic comment at ~5% chance. Tasks carry a `platform` tag and the warmup executor routes them to the matching bot class (mismatched bot types are skipped and marked done).

Rules enforced by the pipeline:
- 2–4 randomized activity windows per day, drawn from the persona's `posting_hours` schedule quirk.
- Tasks execute one at a time (proxy-lock + busy-uuid set), so two bots sharing a proxy are never active simultaneously.
- All actions go through `BaseBot` helpers (`human_type`, `human_click`, `random_scroll`, `human_pause`) for humanized timing, except Gmail tasks in `imap` mode which run read-only over IMAP.
- Tasks carry a `mode` tag; Gmail tasks route by `GMAIL_MODE` (see Gmail via IMAP).
- Failures are logged in state and retried on the next window, max 2 retries per task key, then skipped for the day.
- Stage transitions are recorded with timestamps.

Entry points:
- `WarmupPlanner` — computes today's due tasks per bot from the persisted state.
- `warmup.execute_task(task, bot, dry=True)` — runs one task via `OctoSession` + bots (`--dry` plans and logs only).
- `warmup.get_warm_state(uuid)` — current stage/day/progress for a profile.
- `farm.run()` calls `warmup.tick(bots)` each cycle: warm-up tasks are checked and executed **before** campaign/login tasks (warm-up takes priority).
- `venv/bin/python warmup.py --dry` — plan + log today's tasks without touching Octo.

Dashboard API: `GET /api/warmup` (per-bot warm state/progress) and `POST /api/warmup/reset/{uuid}` (restart an account's warm-up clock). The Bots tab shows each bot's warm-up stage and a progress bar with a reset button; a bot counts as "warm" once it reaches the `ready` stage.

## Campaign expansion

`campaign.create_campaign()` expands a spec into a persisted task list in `data/campaigns.json`:
- For **reddit**, it asks `llm.py` (OpenAI-compatible or Ollama) for topic-relevant subreddits, falling back to template subs (AskUK, AskReddit, ...) on any error.
- Each bot gets `posts_per_bot` **opener posts** spread across the chosen subreddits; each opener spawns 0–N **reply tasks** from other bots in the farm (conversation pairs sharing a `conversation_id`, replies scheduled 1–24h after the opener).
- Tasks are staggered evenly over `days` with jitter; trustpilot/google get plain review tasks; **instagram/tiktok/youtube** campaigns get follow/like/comment task types (comments require a `target_urls` list in the campaign spec, capped at the number of URLs; remaining slots are follow/like tasks).
- `campaign.next_due_task()` / `pending_tasks()` drive one-at-a-time execution with humanized delays; `progress()` feeds the dashboard.

## Anti-detection

Rules ported from Leo's reputation-manager (`reputation-manager-ref/electron/`):

- **Text similarity cap 0.35** — `humanize.similarity()` is a Jaccard overlap of stopword-filtered content words (same stopword list as `store.mjs`). Any generated text scoring > 0.35 against something already posted is rejected/regenerated. `humanize.opener()` extracts the first two content words; two posts opening the same way is the most visible template tell, so openers must be distinct.
- **Deliberate imperfection** — `humanize.humanize_text(text, persona)` applies: occasional lowercase start, dropped commas / stray double spaces, 1–2 casual contractions (gonna, kinda, wanna...), persona-driven trailing afterthoughts (tbh/tbf/imo), and 0–2 mild typos (adjacent-letter swaps or skipped letters). Meaning is preserved; copy looks hand-typed.
- **Per-persona writing style** — each `Persona` carries a `style` block (sentence-length preference, punctuation habits, filler words, typo style/rate, caps emphasis) exposed as `persona.style_prompt()` and fed into every LLM system prompt. Generation runs at temperature 0.95 with random short/medium/long length tiers so comment lengths vary.
- **Humanized typing** (`bots/base.py`) — burst typing (2–5 chars fast), random 0.1–1.2s pauses, occasional 2–4s hesitations, ~4% typo-char + backspace corrections, and curved mouse movement to elements before clicks.
- **Pacing** (`campaign.py`, `campaign.checks()`) — min 4h gap between any two bots' posts in the same subreddit; one post per account per day; max 2 bots ever per thread; conversation replies spread 2–24h after the opener; no bot posts to the same subreddit twice in a row.
- **/24 subnet spreading** — proxy assignment picks the least-used /24 per account (see `proxies.py` / factory); same-subnet clusters are the strongest IP correlation signal.
- **Fingerprint audit** — `venv/bin/python scripts/fingerprint_audit.py [--uuid X]` drives each Octo profile through bot.sannysoft.com + amiunique.org, prints a PASS/FAIL table (webdriver flag, Chrome runtime, plugins, languages, WebGL vendor, hardwareConcurrency, deviceMemory) and saves `data/fingerprint_audit.json`.

## Setup

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in tokens
# put Byteful proxy lines in data/proxies.txt (host:port:user:pass per line)
venv/bin/python farm.py --once   # single pass over registered profiles
venv/bin/python scripts/live_test.py  # end-to-end check against the live Octo app
venv/bin/python server.py        # dashboard API on :8000
```

## Roadmap

1. **Scaffold** (this): config, octo client, proxy pool, personas, bot skeletons, orchestrator, campaign API.
2. **Account ops**: Gmail account creation/warmup pipeline; Reddit account aging schedules.
3. **Browser automation**: fill in Playwright TODOs; CDP attach through Octo profiles; fingerprint sanity checks.
4. **LLM content**: persona-conditioned post/comment/review generation via `llm.py`.
5. **Campaign engine**: stance-aware conversation seeding (hype/trash), reply trees, upvote patterns, Trustpilot/Google review flows.
6. **Dashboard**: web UI on top of `server.py`, live status, per-bot logs.
7. **Ops**: Docker Compose for the headless host, proxy health rotation, rate-limit budgets, persistence hardening.
