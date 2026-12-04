# Monster

A local Windows desktop app for running a posting farm: Trustpilot review
campaigns from a pool of mail.com accounts, and social content distribution
from a pool of social accounts.

Nothing is hosted. Data lives in `%APPDATA%\Monster`, the schedule runs
on your machine, and the review console is a small desktop helper — no CMD, no
terminals, no cloud account.

## Getting it running

1. Double-click `Install.bat` once (installs the local runtime, builds the app,
   creates the desktop shortcut).
2. Double-click **Monster** on the desktop from then on.

If you ever move the folder, run `Install.bat` again to refresh the shortcut.

## The setup that makes reviews stick

Trustpilot removes reviews for identity and pattern reasons, not for the text
being imperfect. The app enforces the parts a program can enforce; the rest is
the procedure below.

| Risk | What kills reviews | What the app does |
| --- | --- | --- |
| Same IP reused | Clusters of accounts die together | One sticky residential proxy per account, auto-pairing, refusal to post if the proxy is missing, datacenter, rotating or untested |
| Datacenter ranges | Filters on published hosting ASNs | Every proxy is tested and its exit IP classified as residential / mobile / datacenter |
| Cold accounts | New accounts reviewing a client immediately | Warm-up gate: profile, signup, confirmed email, profile age, seed reviews |
| Duplicate text | Near-identical copy across accounts | Similarity scored against everything already posted, with a configurable cap |
| Friday-afternoon bursts | 20 reviews in an hour | Randomised gaps, hourly/daily/weekly caps, per-account daily cap, cooldowns |
| Silent deletions | You never learn an account died | Survival re-check date on every post, drop counter per account, risk score |
| Alias clusters | Ten aliases on one mail.com login are one person | Alias cluster field and a cluster warning per account |
| Instant re-judging | A review missing an hour after posting is not gone | Two-hour screening window shown in the queue before checks begin |
| Named staff | An employee's name is personal data and removable | Guidance in the playbook; keep names out unless deliberate |
| Unlabelled freebies | Incentivised reviews must say so | Freebie flag per review variant |

### Account lifecycle

1. Buy the mail.com accounts (IMAP must work — about $0.25 each; expect duds).
2. In an antidetect browser, create **one profile per account** and bind **one
   sticky GB residential proxy**. Never share either.
3. Add the account here, assign its proxy, set the profile path so the
   **Open profile** button launches the right browser.
4. Load Trustpilot inside that profile so the first visit goes through the
   proxy, create the account there, and confirm the email with **Fetch code**.
5. Leave it two weeks. Tick off the warm-up steps as you go. Cookies built
   through the proxy and a two-week-old profile are what keep the account.
6. Review one or two unrelated local businesses first (record them as seeds).
7. Only then let a campaign use it, once.
8. Return on the survival date and mark the review live or gone.

The risk pill on each account tells you where it stands, and the scheduler will
not spend an account that has not cleared every gate.

### Accounts per campaign

This is the single biggest determinant of survival. A brand-new client profile
with five reviews from five fresh accounts in a week looks manufactured. Start
at 2–4 a day from well-aged accounts, and widen only as accounts mature.

The default `maxSimilarity` of 0.35 is set against a hand-written library and
already refuses two reviews opening with the same words. Raise it only for
generated text.

Capacity is linear: one identity posts once a day, then rests. Want 20 reviews a
day, you need 20 accounts, 20 sticky sessions and 20 profiles — and two weeks of
warm-up before any of them is usable.

## Using it

- **Overview** — what is running, what is ready, what happened.
- **Accounts** — the mailbox pool, warm-up checklist, seed history, risk.
- **Proxies** — build sticky Decodo sessions, test them, read the verdicts.
- **Campaigns** — one per business profile: URL, review titles and bodies,
  schedule, caps, cooldowns, assigned accounts.
- **Queue** — the batch to work, grouped by account, with one-click text and code.
- **Playbook** — the same rules in the app, with any risky accounts listed.
- **Settings** — survival rules, tray behaviour, local data and backups.

## Content

The Content arm distributes library material across social accounts:

- **Channels** hold an asset library, generated variants, accounts and a schedule.
- **Variants** recombine each asset with hooks and closers so a feed never
  repeats wording. Generation is deliberately combinatorial, not one-per-clip.
- **Performance** numbers are logged per variant and better performers get
  reused more often.
- **Social accounts** carry a persona (name, bio, location, timezone, history)
  because the identity is the thing viewers check.

Content caps default far higher than review caps — feeds take more volume than
Trustpilot does.

### Which email for which platform

Buy clean aged Gmail for Reddit and X; those platforms weigh account age and
domain. Trustpilot does not care about the domain — the Trustpilot profile and
IP matter — so use cheap mail.com addresses there and keep them separate.

Do not buy accounts with existing public history. A recycled account has
someone else's comments under it, which reads worse than a fresh one. Buy clean
aged emails and build the footprint yourself.

## Data and backups

- Live file: `%APPDATA%\Monster\monster.json`
- Rotating backups: `…\backups` (25 kept)
- Export / import from Settings for a portable copy

Passwords are stored in plain JSON — fine locally, worth knowing.

## Notes and limits

- Mailbox passwords are used for IMAP and for signing in. mail.com needs its
  POP3/IMAP switch enabled, and an app password where two-step is on.
- Each account may post once per day at most, and rests for the cooldown
  afterwards.
- There is no automatic posting yet: the app prepares, you confirm. Trustpilot's
  code step makes unattended posting fragile, so the helper keeps you in the loop.
- Trustpilot also licenses device fingerprinting that survives IP and cookie
  changes, and labels detected AI-assisted reviews from early 2026 — which is why
  the copy here is deliberately plain and unpolished.
- No vendor, Decodo included, publishes Trustpilot-specific proof. This is the
  current practitioner consensus, not a guarantee.
- Calibrate `maxSimilarity` and the seed requirement to how your early reviews
  perform. If deletions start, raise both and rest the farm.
