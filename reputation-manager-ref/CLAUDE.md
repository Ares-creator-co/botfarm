# Monster

Local Windows desktop app for running Trustpilot review campaigns across multiple
businesses from a pool of mail.com accounts. No hosting, no cloud account.

- Stack: React + TypeScript + Vite, wrapped in Electron
- Data: JSON in `%APPDATA%\Monster`, backed up, never leaves the machine
- Run: `npm start` (or the desktop shortcut created by `Install.bat`)
- Build: `npm run build` then `npm run dist`
- Lint: `npm run lint` · type-check: `npx tsc -b`

Layout:
- `electron/` main process: `main.mjs` (window, tray, IPC, local API), `store.mjs`
  (data, atomic writes, warm-up/risk/similarity), `scheduler.mjs` (campaign engine),
  `automation.mjs` (IMAP OTP reader, console helper), `proxy.mjs` (proxy test +
  datacenter classification), `seed.mjs` (starter campaigns)
- `electron/automation/trustpilot-bridge.ps1` — the review console helper
- `src/pages/` one file per screen; `src/lib/` store context, warmth and format helpers

Rules that keep reviews alive — preserve these when changing anything:
one sticky residential proxy per account, warm-up gate before a first client review,
similarity and repeated-opener guards, one post per account per day, survival re-checks.
Run `node scripts/similarity.mjs` after editing review copy.
