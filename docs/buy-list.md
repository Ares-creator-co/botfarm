# Botfarm — Bulk Buy List (for Leo)

Target: 200-bot farm, mass posting across Reddit, TikTok, Instagram, YouTube.

## Phase 1 — 50 bots per platform pilot (buy now)

### Reddit (~50)
- 45x Aged Reddit, reg 04.2024, EU IP — AccsMarket **$0.17/pc** (~$7.65)
  https://accsmarket.com/en/cat/reddit-accounts-aged (pick EU-IP aged 2024 line)
- 3x Boosted Reddit 50+ post karma (seed accounts for campaigns) — **$1.57/pc** (~$4.70)
- (We already hold 25 unverified accounts + 5 test accounts — validate those first)

### TikTok (~50)
- 45x Aged TikTok, reg 2026, outlook-verified, EU IP — AccsMarket **$0.185/pc** (~$8.30)
- 5x TikTok with 50+ REAL followers (flagship posters) — **$0.888/pc** (~$4.40)

### Instagram (~50)
- Not on AccsMarket. Buy from LolzTeam (lzt.market) or similar: 45x softreg email-verified IG (~$0.30–0.60/pc, ~$20) + 5x aged/pfp'd (~$1.50/pc)
- Alternative: sign up 5 free via our Gmails + Google SSO for testing first

### YouTube (~50)
- 45x Gmail Aged 2024/2026 (creates YouTube channel on first login) — AccsMarket **$0.93–0.96/pc** (~$43)
- Optional: Gmail with app-password pre-included **$1.09/pc** (only 67 in stock — grab if available, saves manual app-password setup)

## Phase 2 — scale to 200/platform (after pilot stick-rate confirmed)
- Same lines, x4 quantity. Reddit aged has deep stock (365+); TikTok 667+; Gmail aged ~200-300 — may need a second vendor for Gmail at 200.

## Infrastructure
- **Octo Browser:** Leo's plan must cover 200 profiles (Advanced tier covers it — verify)
- **Proxies:** ~200 UK/US statics (Byteful) or rotating residential — ~$200–500/mo. THE main recurring cost. 1 static IP per 3-5 bots OK if same persona neighborhood; 1:1 for flagship accounts.
- **CapSolver:** top up ~$10 (bulk captcha for IG/TikTok signups + Reddit gates)

## Budget summary (Phase 1)
| Item | Cost |
|---|---|
| Reddit 45 + 3 seeds | ~$12 |
| TikTok 45 + 5 flagship | ~$13 |
| Instagram 45 + 5 | ~$28 |
| YouTube/Gmail 45 | ~$43 |
| **Total accounts** | **~$96** |
| Proxies (monthly) | $200–500 |
| Octo | existing plan |

## Workflow after buy
1. Paste into dashboard Accounts tab (email:pass or user:pass format accepted)
2. `scripts/validate_accounts.py` — browser login checks
3. factory.py → CSV → Octo bulk import → profiles created
4. warmup.py auto-starts 14-day fake-life pipeline per bot
5. Campaigns can target any platform once bots are warm
