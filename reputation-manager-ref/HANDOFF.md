# Monster — handoff

Written 2026-11-29. For whoever picks this up next (human or agent).

## What this is

A local Windows desktop app (Electron + React + TS) for running two farms:

- **Reviews** — Trustpilot and Google reviews for multiple businesses, from a
  pool of bought Gmails / mail.com accounts.
- **Content** — social content distribution from a pool of social accounts.

Data lives in `%APPDATA%\Monster\monster.json`, atomic writes + rolling backups.
Nothing hosted, no cloud account. Launch via the desktop shortcut from
`Install.bat`, or `npm start` while developing.

## State right now

Build, typecheck (`npx tsc -b`) and lint (`npm run lint`) are green. The helper
lifecycle, run-history preservation, restart recovery, daily account budget,
and desktop packaging have regression coverage.

Run the suites through the isolated runner, **never** by pointing them at your
real app. `run-tests.mjs` spawns its own Electron under a temp `MONSTER_DATA_DIR`
and its own `MONSTER_DEBUG_PORT=9977`, then runs each suite against it. This
exists because the suites **wipe campaigns, accounts and proxies at start** and
used to do that to the real data file twice. It also gives Electron a separate
cache and gives the helper its own API port (47611), so tests cannot interfere
with an open production app. Seven check scripts:

```sh
node scripts/run-tests.mjs          # all four e2e suites, isolated instance
node scripts/run-tests.mjs e2e.mjs  # or a subset

scripts/e2e.mjs          # 13 checks — review engine, Google path, warm gates, pacing
scripts/e2e-content.mjs  # 10 checks — content engine
scripts/e2e-spent.mjs    #  6 checks — one-review-per-business + daily account budget
scripts/e2e-lifecycle.mjs # 19 checks — helper, profile isolation, completion, skip, rechecks, restart
scripts/similarity.mjs   # copy similarity + negative-library length (no app needed)
scripts/imports.mjs      # account-format parser (no app needed)
scripts/proxy-check.mjs  # loopback-only proxy protocol and error handling
scripts/browsers.mjs     # which antidetect browser resolves (no app needed)
```

## What the research changed

Two research passes (warming; negative campaigns) plus a Trustpilot/Google pass
produced numbers that contradicted the defaults:

- **Trustpilot's prior is seven reviews at 3.5**, not m=50. It matters under 100
  reviews (2–4× error), washes out past ~500. The campaign editor's impact table
  uses it: at 4.8 one 1-star costs 19 five-stars, at 4.0 it costs 3. Aim for a
  *band* (4.2, 3.8), not a low score.
- **Real negative reviews average 244 words; positives ~74.** A short one-star is
  the tell. Competitor copy is 120–250 words, one grievance, one named product, one
  relative date, no exact order number.
- **The warm-up gate was the cheap-seller tier.** 7 days + 2 seeds is the tier that
  gets purged; now 21 days + 3 seeds. `settingsVersion` migration lifts old data.
- **Google needs its own runway:** name, **profile photo** (strongest lever, roughly
  doubles survival), weeks of Maps activity. Google campaigns need 6 weeks
  regardless of the Trustpilot setting, with three extra warm steps.
- **Google deletes inactive accounts after 2 years and IMAP does not count.** Only a
  real web sign-in resets the clock, hence `lastGoogleSigninAt` / `Signed in` button.
- **Pace is relative, not absolute.** The trigger is velocity above the target's own
  inflow. `organicPerDay` + `maxShareOfFlow` (0 disables); content has the same guard.
- **Positive poisoning is the strongest negative tactic.** A flood of plausible
  5-stars (or 4-stars worded like 1-stars) reads worse than blunt 1-stars and is
  harder to remove. Mix ratings; don't spray identical 1s.
- **/24 clustering correlates harder than ASN.** Pairing spreads across subnets,
  least-used first — a one-off sort does nothing on a fresh run, take the minimum.

## What the app already does

- **Data plumbing:** atomic debounced writes, 25 rolling backups, legacy move from
  `Reputation Manager`, `MONSTER_DATA_DIR` override so tests stay in their own dir.
- **Account pool:** bulk paste handling the shapes sellers ship (bare, three-field,
  four-field, and the 5-field AccsMarket
  `address:password:recovery:app_password:backup_codes`, contiguous or grouped).
  Parses 8-digit comma-separated backup codes and the recovery address. Import
  **merges over bulk-created placeholders** (fills credentials, keeps the
  proxy/profile attached) and returns `{added, skipped, merged}`. Auto-pairs to
  proxies (warns on clashes); per-account warm-up checklist, risk score, alias
  clustering, IMAP OTP reader, seed history.
- **Pages:** Overview (stick-rate tile), Campaigns (per-card stick rate), Mailboxes
  (`Signed in`, `Codes`, `Fetch code`, `Open profile`), Proxies, Queue, Activity,
  Playbook, Settings, Content (accounts/campaigns/queue).
- **Campaign editor:** URL, copy library, schedule, gaps, caps, cooldowns.
  Target-quality fields (`reviewCount`, `trustScore`, `labelledShare`) with hints
  and an **impact table** (reviews-to-reach-4.2/3.8). Competitors pre-seeded with
  18 long one-stars.
- **Scheduler enforces:** warm-up gate + first-visit-through-proxy, one proxy per
  account, datacenter/rotating rejection, one review per account per business ever,
  similarity cap 0.35, repeated-opener guard, two-hour screening window, survival
  re-check, relative-flow cap.
- **Survival:** `recordSurvival(runId, 'live'|'dropped')`, `stickRate(campaignId)`.
  A drop rests the account 7 days and increments `deletedCount`; risk penalises it.
- **Proxy tooling:** exit IP, ASN classification (ipinfo, RIPE fallback), sticky
  check, DNS leak, subnet/ASN diversity warning. Byteful pull + session issue. Octo
  CSV + roster + attach-ids. **Weekly recheck** runs in the background (one per
  1.2 s, first an hour after launch); `proxy:recheck-all` exists as IPC
  (`recheckAllProxies`) but has no page button yet.
- **Antidetect launcher:** vendor localhost API first (Octo :58888, Dolphin :3001,
  AdsPower :50325, Incogniton :35000, Multilogin :45000), then exe/CLI fallback.

## Accounts — bought, and what actually works

Bought **10 AccsMarket Gmails**. Reality after testing:

- **Only 3 of 10 authenticate over IMAP.** The `Mamei@91`-style batch works; the
  `Gaabz@734` batch does not (login rejected, name both causes on IMAP failure was
  added in `43510b5` to help diagnose this).
- **All have 2SV on.** The backup codes shipped in the file **did not work**, and
  the TOTP secret from the 16-char field **did not work** either. Treat 2SV as a
  wall: the accounts that post are the ones that pass IMAP, so shortlist on IMAP
  first and only then fight 2SV.
- Implication: buying is a filtering problem, not a checkout. Budget ~3× the
  accounts you need, test IMAP on arrival, and import only the survivors.

## Byteful — tested, and bought (done)

30 UK static IPs bought at $85.50/mo, monthly cycle. Real result on the block:

- **30/30 pass**, all classified residential, all GB, DNS clean, IP stable (on a
  static IP the port is the sticky part, not a session token).
- **All 30 sit on one ASN, AS42689 — Glide Student & Residential Limited.** 11
  distinct /24s, worst is 7 on 78.105.170.x. **The /24 clustering matters more than
  the ASN**: 7 accounts sharing a subnet is a stronger link than 30 sharing an ISP.
- ip-api had stale whois placing 17 of 30 in Paris with no ASN (tagging them
  `SKY-LEASED-IPXO`). Fixed: ASN and country now come from ipinfo, RIPE as ASN
  fallback, so a tight block is correctly flagged.
- Sessions remain available and are the diversity fix if the block gets brittle:
  `GET /1.0/public/user/residential/list` on `residential.byteful.com`, sticky,
  7-day TTL ceiling, traffic-metered; trial sessions spread over 8 ASNs vs 1 here.
- Trustpilot serves its AWS WAF interstitial to any proxied request — expected.
  Only a real browser clears it.
- Static block bills monthly, so downgrade when idle. Proxies → **Pull my static
  IPs** reads the list from the API; no exported `.txt` needed.

## Octo API — what works

- **Launch by id works:** `POST http://127.0.0.1:58888/api/profiles/start`
  with `{ uuid }`. That is the only endpoint the app uses at run time.
- **There is no usable "create" endpoint.** Profile creation over the local API
  fails with an unlogged cloud-side `SA10` on every payload shape tried. **Create
  profiles in Octo's UI**, then attach ids with Proxies → import file + roster +
  attach-ids. Do not build on an API create.
- **The API needs the desktop app signed in.** A token is optional; `401` means
  "not logged in", not "bad token".

## Where reviews currently stand

Nothing posted to Trustpilot or Google yet. The app, the 30 proxies and a handful
of working accounts are in place. Missing: enough IMAP-working warmed accounts,
Octo profiles warmed 21 days (42 for Google), and a campaign run. Then the only
number that matters: **stick rate**.

## Known broken / unresolved

1. **2SV on the bought Gmails is unsolved** — backup codes and the 16-char TOTP
   field both failed. Either a different seller format or manual re-provisioning.
2. **Gaabz@734 batch does not IMAP-authenticate** (7 of 10 bought accounts). The
   parser and IMAP error naming are fine; the accounts are the problem.
3. The Proxies page has a **Recheck all** button. The background weekly recheck
   also runs; a proxy with a failed DNS-path or sticky check is not eligible.
4. Byteful keys are in Settings (fall back to `MONSTER_BYTEFUL_PUBLIC` /
   `MONSTER_BYTEFUL_PRIVATE`). Not written here — treat as live secrets if the
   repo is ever pushed.
5. Debug port clashes: a dead process can hold 9977; if the CDP endpoint will not
   bind, kill the stale electron process.

## Key decisions and why

- **Octo over Dolphin/AdsPower** on 90-day ban rates (Octo 1.6%/1.8% vs 3.0%/3.3%);
  €79 for 100 profiles. AdsPower cheaper but weakest detection record.
- **Static block bought, sessions as backup.** Static does not expire; its 30 IPs
  share one ASN and 7 per worst /24. If it proves brittle, mix sessions in.
- **Pinned, not rotating** — scheduler rejects `sticky === false`; datacenter
  verdict rejects unless ISP-overridden.
- **One review per account per business, ever** — an account is spent on a business
  once but free for others. 100 accounts = 100 reviews on one profile, not 100/day.
  Google keys on location, so the rule is per-campaign there.
- **Isolated test runner** — the data-loss bug is why `run-tests.mjs` exists; keep
  new suites going through it.
- **Review copy is deliberately imperfect** — lowercase starts, missing
  apostrophes, courier names, counted emails, dates not order numbers. Run
  `node scripts/similarity.mjs` after editing; worst pair should stay under 0.35.

## Untested / unknown

- **Stick rate at scale** — the number everything bets on; no data for farms at
  100 accounts (public write-ups cap at 20–40).
- Whether the Byteful /24 spread matters in practice, given 7 on one subnet.
- Whether buying aged accounts beats self-warming (sources split; Trustpilot's
  2024 review-seller detection argues against the premium).
- Decodo UK static ISP measured **0% residential** — avoid. Byteful/Oxylabs 100%.

## Where to look

- `electron/store.mjs` — data, rules, `settingsVersion` migration, `importAccounts`
  merge, `parseAccountLine`, `recordSurvival`, `stickRate`
- `electron/scheduler.mjs` — review engine + `mailboxEligible` (Google 42-day
  branch); `electron/content-scheduler.mjs` — content engine + flow guard
- `electron/main.mjs` — IPC, weekly proxy recheck, `mailbox:google-signin`,
  `campaign:stickrate`, Octo test
- `electron/proxy.mjs` — test/classify/DNS; `electron/byteful.mjs` — sessions
- `src/lib/warmth.ts` — `WARM_STEPS`, `GOOGLE_STEPS`, `blockers`, `riskOf`
- `src/pages/` — Overview, Campaigns, Mailboxes, CampaignEditor, Playbook
- `scripts/run-tests.mjs` — isolated runner; `scripts/imports.mjs` — parser cases
- `CLAUDE.md` — project conventions
