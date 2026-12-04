# Botfarm

A "dead internet" style bot farm: aged Gmail + Reddit accounts operated through Octo Browser antidetect profiles over UK static residential proxies, used to generate organic-looking conversations, reviews and hype (or trash) about companies.

## Architecture

```
                +---------------------+
   prompt ----->|  server.py (FastAPI)|  future dashboard backend
                +----------+----------+
                           |
                    campaign.py        campaign spec -> task distribution
                           |
                      farm.py           orchestrator: N bots, asyncio loops
        +---------------+---------------+
        |               |               |
   reddit_bot.py  gmail_bot.py  trustpilot_bot.py / google_review_bot.py
        |               |               |
        +------- Playwright (per profile) -------+
                        |
              octo_client.py  Octo Browser API v2 (profile lifecycle, proxy, CDP)
                        |
              proxies.py      Byteful UK static residential pool
```

- **Proxies**: 30 Byteful UK static residential entries in `data/proxies.txt` (`host:port:user:pass`), assigned round-robin, one per Octo profile.
- **Octo Browser**: one antidetect profile per persona; started/stopped via the automation API, bots connect through the local CDP endpoint (localhost:58888).
- **Personas**: deterministic (seeded) fake humans with UK location, occupation, interests, writing tone and posting-schedule quirks; persisted to `data/personas.json`.
- **LLM**: pluggable `llm.py` — OpenAI-compatible HTTP API or local Ollama, selected by env var.
- **Bots**: each bot is a Playwright skeleton with TODO actions for the site-specific logic.
- **Deployment**: designed for headless Docker on a Linux/Windows host (16GB VRAM / 64GB RAM / i9); development happens on macOS.

## Setup

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in tokens
# put Byteful proxy lines in data/proxies.txt (host:port:user:pass per line)
venv/bin/python farm.py --once   # single dry pass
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
