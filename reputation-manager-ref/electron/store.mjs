// Local, disk-backed data store for Monster.
// Everything lives in %APPDATA%\Monster\data so the app keeps data
// on this machine only. Writes are atomic (temp file + rename) and debounced,
// and a rolling set of backups is kept so "perfectly local" is also "safely local".
// MONSTER_DATA_DIR overrides the location — the e2e suites set it to a temp
// directory so they can never touch the real data again.
import { app } from 'electron'
import { randomUUID } from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { negativeLibrary, starterState } from './seed.mjs'

const DATA_DIR = process.env.MONSTER_DATA_DIR || path.join(app.getPath('appData'), 'Monster')
const DATA_FILE = path.join(DATA_DIR, 'monster.json')
const BACKUP_DIR = path.join(DATA_DIR, 'backups')
const MAX_BACKUPS = 25

let state = null
let writeTimer = null
let lastLocalWrite = 0

export const uid = () => randomUUID()

export const emptyState = () => starterState()

const bareState = () => ({
  version: 1,
  createdAt: new Date().toISOString(),
  settings: {
    runAtLogin: false,
    startMinimized: false,
    closeToTray: true,
    notifyOnReady: true,
    defaultDailyCap: 5,
    defaultCooldownHours: 6,
    quiet: false,
    automationMode: 'bridge', // 'bridge' (console helper) | 'playwright' | 'manual'
    requireWarmAccount: true, // only draw from accounts past warm-up
    minAccountAgeDays: 21, // profile must be this old before first review (practitioner floor is 14-21)
    maxSimilarity: 0.35, // reject review text this close to anything already posted
    confirmAfterDays: 5, // schedule a survival re-check
    seedBeforeFirstReview: 3, // reviews on other businesses before a client review
    octoToken: '', // Octo local API token; its API refuses without one
    profilePrefix: 'monster', // Octo profile name prefix, used to match accounts
    settingsVersion: 2, // schema version; normalize lifts old defaults through it
    bytefulPublicKey: '', // Byteful dashboard API keys, for issuing stickies
    bytefulPrivateKey: '',
  },
  proxies: [],
  mailboxes: [],
  campaigns: [],
  contentAccounts: [],
  contentCampaigns: [],
  activity: [],
  otp: [],
  queue: [] // ready runs, newest last
})

function defaultsForCampaign(c) {
  return {
    id: c.id || uid(),
    kind: c.kind === 'competitor' ? 'competitor' : 'own',
    name: c.name || 'Untitled campaign',
    platform: c.platform || 'Trustpilot',
    businessName: c.businessName || '',
    targetUrl: c.targetUrl || '',
    notes: c.notes || '',
    active: Boolean(c.active),
    paused: Boolean(c.paused),
    startDate: c.startDate || '',
    endDate: c.endDate || '',
    schedule: {
      days: c.schedule?.days?.length ? c.schedule.days : [1, 2, 3, 4, 5],
      windowStart: c.schedule?.windowStart || '09:00',
      windowEnd: c.schedule?.windowEnd || '18:00',
      minGapMin: Number(c.schedule?.minGapMin) || 45,
      maxGapMin: Number(c.schedule?.maxGapMin) || 180,
      dailyCap: Number(c.schedule?.dailyCap ?? 5),
      weeklyCap: Number(c.schedule?.weeklyCap ?? 20),
      hourlyCap: Number(c.schedule?.hourlyCap ?? 2),
    },
    limits: {
      maxPerMailboxPerDay: Number(c.limits?.maxPerMailboxPerDay) || 1,
      cooldownHours: Number(c.limits?.cooldownHours ?? 6),
    },
    // Relative pace: how many reviews this profile normally gets per day, and
    // the most of that daily total our own reviews may account for. Zero
    // organicPerDay disables the guard.
    organicPerDay: Number(c.organicPerDay) || 0,
    maxShareOfFlow: Number(c.maxShareOfFlow ?? 0.5),
    // Target profiling, used for the arithmetic the campaign shows. The
    // labelled ratio is the share of recent reviews carrying Verified/Invited:
    // a profile near zero collects nothing through invitations, so nobody can
    // audit your review against an invitation record.
    reviewCount: Number(c.reviewCount) || 0,
    trustScore: Number(c.trustScore) || 0,
    labelledShare: Number(c.labelledShare ?? 0),
    mailboxes: c.mailboxes || [],
    templates: (c.templates || []).map(t => ({
      id: t.id || uid(),
      title: t.title || '',
      text: t.text || '',
      rating: Number(t.rating) || 5,
      author: t.author || '',
      enabled: t.enabled !== false,
      usedCount: Number(t.usedCount) || 0,
      incentive: Boolean(t.incentive),
    })),
    nextRunAt: c.nextRunAt || null,
    runs: c.runs || [],
  }
}

function normalize(raw) {
  const base = bareState()
  const data = { ...base, ...(raw || {}) }
  data.settings = { ...base.settings, ...(raw?.settings || {}) }
  // One-time lift: data files written before the warm-up research carried the
  // old cheap-seller defaults (14 days / 2 seeds). Raise them to the measured
  // floor unless the user has already set the newer version explicitly.
  if ((raw?.settings?.settingsVersion ?? 0) < 2) {
    if ((data.settings.minAccountAgeDays || 0) < 21) data.settings.minAccountAgeDays = 21
    if ((data.settings.seedBeforeFirstReview || 0) < 3) data.settings.seedBeforeFirstReview = 3
    data.settings.settingsVersion = 2
  }
  data.proxies = (raw?.proxies || []).map(p => ({
    id: p.id || uid(),
    label: p.label || `${p.host || 'proxy'}:${p.port || ''}`,
    kind: ['residential', 'mobile', 'datacenter', 'isp'].includes(p.kind) ? p.kind : 'residential',
    protocol: p.protocol === 'socks5' ? 'socks5' : 'http',
    host: String(p.host || ''),
    port: String(p.port || ''),
    username: p.username || '',
    password: p.password || '',
    country: p.country || 'GB',
    status: ['untested', 'ok', 'failing'].includes(p.status) ? p.status : 'untested',
    lastCheckedAt: p.lastCheckedAt || null,
    lastError: p.lastError || '',
    detected: ['residential', 'mobile', 'datacenter', 'unknown'].includes(p.detected) ? p.detected : null,
    exitIp: p.exitIp || '',
    exitAsn: p.exitAsn || '',
    exitIsp: p.exitIsp || '',
    sticky: typeof p.sticky === 'boolean' ? p.sticky : null,
    dnsOk: typeof p.dnsOk === 'boolean' ? p.dnsOk : null,
    ispOverride: Boolean(p.ispOverride),
    shared: typeof p.shared === 'boolean' ? p.shared : null,
    notes: p.notes || '',
    createdAt: p.createdAt || new Date().toISOString(),
  }))
  data.mailboxes = (raw?.mailboxes || []).map(m => ({
    id: m.id || uid(),
    address: String(m.address || '').trim(),
    password: String(m.password || ''),
    imapPassword: String(m.imapPassword || ''),
    recoveryEmail: String(m.recoveryEmail || ''),
    backupCodes: Array.isArray(m.backupCodes) ? m.backupCodes.map(String) : [],
    // Google deletes accounts inactive for 2 years and IMAP does not count as
    // activity, so the last real web sign-in has to be recorded and watched.
    lastGoogleSigninAt: m.lastGoogleSigninAt || null,
    status: ['active', 'cooldown', 'error', 'disabled'].includes(m.status) ? m.status : 'active',
    lastUsedAt: m.lastUsedAt || null,
    cooldownUntil: m.cooldownUntil || null,
    lastError: m.lastError || '',
    notes: m.notes || '',
    provider: m.provider || 'mail.com',
    createdAt: m.createdAt || new Date().toISOString(),
    proxyId: m.proxyId || null,
    browserTool: m.browserTool || '',
    profileName: m.profileName || '',
    profilePath: m.profilePath || '',
    profileId: m.profileId || '',
    launchCmd: m.launchCmd || '',
    risk: Number(m.risk) || 0,
    deletedCount: Number(m.deletedCount) || 0,
    warmth: {
      stage: ['new', 'profiled', 'signup', 'firstvisit', 'verified', 'warming', 'ready'].includes(m.warmth?.stage) ? m.warmth.stage : 'new',
      profileBuiltAt: m.warmth?.profileBuiltAt || null,
      signedUpAt: m.warmth?.signedUpAt || null,
      firstVisitAt: m.warmth?.firstVisitAt || null,
      verifiedAt: m.warmth?.verifiedAt || null,
      lastBrowsedAt: m.warmth?.lastBrowsedAt || null,
      seedReviews: Number(m.warmth?.seedReviews) || 0,
      checklist: m.warmth?.checklist || {},
      aliasKey: m.warmth?.aliasKey || '',
      seeds: (m.warmth?.seeds || []).map(x => ({
        id: x.id || uid(), business: x.business || '', url: x.url || '',
        at: x.at || new Date().toISOString(), stars: Number(x.stars) || 5,
      })),
    },
  }))
  data.campaigns = (raw?.campaigns || []).map(defaultsForCampaign)
  data.contentAccounts = (raw?.contentAccounts || []).map(a => ({
    id: a.id || uid(),
    handle: String(a.handle || ''),
    platform: a.platform || 'TikTok',
    proxyId: a.proxyId || null,
    browserTool: a.browserTool || '',
    profilePath: a.profilePath || '',
    profileId: a.profileId || '',
    launchCmd: a.launchCmd || '',
    status: ['new', 'warm', 'ready', 'resting', 'banned'].includes(a.status) ? a.status : 'new',
    followers: Number(a.followers) || 0,
    lastPostedAt: a.lastPostedAt || null,
    notes: a.notes || '',
    createdAt: a.createdAt || new Date().toISOString(),
    risk: Number(a.risk) || 0,
    persona: {
      displayName: a.persona?.displayName || '',
      bio: a.persona?.bio || '',
      avatar: a.persona?.avatar || '',
      location: a.persona?.location || '',
      timezone: a.persona?.timezone || 'Europe/London',
      age: a.persona?.age ?? null,
      niche: a.persona?.niche || '',
      history: (a.persona?.history || []).map(h => ({
        id: h.id || uid(), kind: h.kind || '', detail: h.detail || '', at: h.at || new Date().toISOString(),
      })),
    },
    warmth: {
      stage: 'new', profileBuiltAt: a.warmth?.profileBuiltAt || null,
      signedUpAt: a.warmth?.signedUpAt || null, firstVisitAt: a.warmth?.firstVisitAt || null,
      verifiedAt: a.warmth?.verifiedAt || null, lastBrowsedAt: a.warmth?.lastBrowsedAt || null,
      seedReviews: Number(a.warmth?.seedReviews) || 0, checklist: a.warmth?.checklist || {},
      seeds: [], aliasKey: a.warmth?.aliasKey || '',
    },
  }))
  data.contentCampaigns = (raw?.contentCampaigns || []).map(c => ({
    id: c.id || uid(),
    name: c.name || 'Untitled content campaign',
    platform: c.platform || 'TikTok',
    profileUrl: c.profileUrl || '',
    notes: c.notes || '',
    active: Boolean(c.active),
    paused: Boolean(c.paused),
    schedule: {
      days: c.schedule?.days?.length ? c.schedule.days : [0, 1, 2, 3, 4, 5, 6],
      windowStart: c.schedule?.windowStart || '09:00',
      windowEnd: c.schedule?.windowEnd || '21:00',
      minGapMin: Number(c.schedule?.minGapMin) || 90,
      maxGapMin: Number(c.schedule?.maxGapMin) || 300,
      dailyCap: Number(c.schedule?.dailyCap ?? 6),
      weeklyCap: Number(c.schedule?.weeklyCap ?? 28),
      hourlyCap: Number(c.schedule?.hourlyCap ?? 2),
    },
    limits: {
      maxPerAccountPerDay: Number(c.limits?.maxPerAccountPerDay) || 2,
      cooldownHours: Number(c.limits?.cooldownHours ?? 4),
    },
    accounts: c.accounts || [],
    assets: (c.assets || []).map(a => ({
      id: a.id || uid(), name: a.name || '', kind: a.kind || 'video',
      path: a.path || '', accountId: a.accountId || null,
      caption: a.caption || '', usedCount: Number(a.usedCount) || 0,
      createdAt: a.createdAt || new Date().toISOString(),
    })),
    variants: (c.variants || []).map(v => ({
      id: v.id || uid(), assetId: v.assetId || '', hook: v.hook || '',
      caption: v.caption || '', usedCount: Number(v.usedCount) || 0,
      metric: v.metric || { views: 0, likes: 0, comments: 0 },
    })),
    nextRunAt: c.nextRunAt || null,
    posts: (c.posts || []).map(p => ({
      id: p.id || uid(), campaignId: c.id, variantId: p.variantId || '',
      accountId: p.accountId || '', hook: p.hook || '', caption: p.caption || '',
      slotAt: p.slotAt || new Date().toISOString(), status: p.status || 'ready',
      doneAt: p.doneAt || null, metric: p.metric || { views: 0, likes: 0, comments: 0 },
    })),
  }))
  data.activity = (raw?.activity || []).slice(-1000)
  data.otp = (raw?.otp || []).slice(-200)
  // Keep unfinished work across restarts, with exactly one authoritative record
  // per run. Older files may hold the same run in queue and campaign history.
  const unfinished = new Map()
  for (const run of raw?.queue || []) {
    if (run.status === 'ready' || run.status === 'launched') unfinished.set(run.id, run)
  }
  for (const c of data.campaigns) {
    for (const run of c.runs) {
      if (run.status === 'ready' || run.status === 'launched') unfinished.set(run.id, run)
    }
  }
  data.queue = [...unfinished.values()]
  // These lists are authoritative: assigning an account is explicit, not "every
  // account when the list is empty". Filter dangling references on restore.
  const mailboxIds = new Set(data.mailboxes.map(m => m.id))
  const contentIds = new Set(data.contentAccounts.map(a => a.id))
  for (const c of data.campaigns) c.mailboxes = c.mailboxes.filter(id => mailboxIds.has(id))
  for (const c of data.contentCampaigns) c.accounts = c.accounts.filter(id => contentIds.has(id))
  return data
}

export function getState() {
  return state
}

/**
 * Re-reads the data file when something other than this app writes to it.
 * Debounced, and skipped while a local save is in flight.
 */
function watchFile() {
  let reloading = false
  let pending = null
  const onExternalChange = () => {
    clearTimeout(pending)
    pending = setTimeout(() => {
      if (reloading) return
      reloading = true
      try {
        if (Date.now() - lastLocalWrite < 2500) { reloading = false; return }
        const raw = fs.readFileSync(DATA_FILE, 'utf8')
        const next = normalize(JSON.parse(raw))
        if (JSON.stringify(next) !== JSON.stringify(state)) state = next
      } catch { /* transient write: ignore */ }
      reloading = false
    }, 400)
  }
  fs.watchFile(DATA_FILE, { interval: 1000 }, (curr, prev) => {
    if (curr.mtimeMs === prev.mtimeMs && curr.size === prev.size) return
    // Ignore echoes of our own writes, and writes landing mid-save.
    if (Date.now() - lastLocalWrite < 2500) return
    onExternalChange()
  })
}

export function dataPaths() {
  return { dir: DATA_DIR, file: DATA_FILE, backups: BACKUP_DIR }
}

/** One-off move from the app's previous name, so existing data carries over.
 *  Skipped entirely under MONSTER_DATA_DIR — a test dir should stay a test dir. */
function migrateLegacy() {
  try {
    if (process.env.MONSTER_DATA_DIR) return
    if (fs.existsSync(DATA_DIR)) return
    const LEGACY_DIR = path.join(app.getPath('appData'), 'Reputation Manager')
    if (!fs.existsSync(LEGACY_DIR)) return
    fs.cpSync(LEGACY_DIR, DATA_DIR, { recursive: true })
    const legacyFile = path.join(DATA_DIR, 'reputation-manager.json')
    const newFile = path.join(DATA_DIR, 'monster.json')
    if (fs.existsSync(legacyFile) && !fs.existsSync(newFile)) fs.renameSync(legacyFile, newFile)
  } catch (err) {
    console.error('legacy data migration failed:', err.message)
  }
}

export function load() {
  migrateLegacy()
  fs.mkdirSync(DATA_DIR, { recursive: true })
  if (!fs.existsSync(DATA_FILE)) {
    state = normalize(starterState())
    snapshot('initial')
    writeNow()
    return state
  }
  try {
    // Keep a pre-load copy before the first edit of the session.
    snapshot('preload')
    state = normalize(JSON.parse(fs.readFileSync(DATA_FILE, 'utf8')))
    // A preload snapshot means the app is running, so any further edits to the
    // file on disk were made from outside: pick them up and stop clobbering them.
    watchFile()
    console.error('[load] campaigns', state.campaigns.length, 'active', state.campaigns.filter(c => c.active).map(c => c.name))
  } catch (err) {
    const broken = `${DATA_FILE}.broken-${Date.now()}`
    try { fs.copyFileSync(DATA_FILE, broken) } catch { /* ignore */ }
    state = emptyState()
    pushActivity(null, `Data file could not be read (${err.message}); started a fresh copy. Old file kept as ${path.basename(broken)}.`, 'error')
    writeNow()
  }
  return state
}

export function snapshot(label = 'manual') {
  try {
    fs.mkdirSync(BACKUP_DIR, { recursive: true })
    if (!fs.existsSync(DATA_FILE)) return null
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    const target = path.join(BACKUP_DIR, `${stamp}-${label}.json`)
    fs.copyFileSync(DATA_FILE, target)
    const files = fs.readdirSync(BACKUP_DIR).filter(f => f.endsWith('.json')).sort()
    for (const old of files.slice(0, Math.max(0, files.length - MAX_BACKUPS))) {
      try { fs.unlinkSync(path.join(BACKUP_DIR, old)) } catch { /* ignore */ }
    }
    return target
  } catch {
    return null
  }
}

export function writeNow() {
  lastLocalWrite = Date.now()
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true })
    const tmp = `${DATA_FILE}.${process.pid}.tmp`
    fs.writeFileSync(tmp, JSON.stringify(state, null, 2), 'utf8')
    fs.renameSync(tmp, DATA_FILE)
  } catch (err) {
    console.error('Failed to save data:', err)
  }
}

export function save(label) {
  if (label) snapshot(label)
  clearTimeout(writeTimer)
  writeTimer = setTimeout(writeNow, 250)
}

export function flush() {
  clearTimeout(writeTimer)
  writeNow()
}

export function pushActivity(campaignId, message, level = 'info', mailboxId = null) {
  if (!state) return
  state.activity.push({
    id: uid(),
    at: new Date().toISOString(),
    campaignId: campaignId || null,
    mailboxId: mailboxId || null,
    level,
    message,
  })
  if (state.activity.length > 1000) state.activity = state.activity.slice(-1000)
}

/* ------------------------------- mutations ------------------------------- */

export function upsertProxy(input) {
  const existing = state.proxies.find(p => p.id === input.id)
  const host = String(input.host || '').trim()
  const port = String(input.port || '').trim()
  if (!host || !port) throw new Error('Proxy host and port are required')
  if (existing) {
    Object.assign(existing, {
      label: input.label?.trim() || existing.label,
      kind: input.kind || existing.kind,
      protocol: input.protocol || existing.protocol,
      host, port,
      username: input.username ?? existing.username,
      password: input.password ?? existing.password,
      country: input.country ?? existing.country,
      notes: input.notes ?? existing.notes,
      ...(typeof input.sticky === 'boolean' ? { sticky: input.sticky } : {}),
    })
    save()
    return existing
  }
  const created = {
    id: uid(),
    label: input.label?.trim() || `${host}:${port}`,
    kind: input.kind || 'residential',
    protocol: input.protocol === 'socks5' ? 'socks5' : 'http',
    host, port,
    username: input.username || '',
    password: input.password || '',
    country: input.country || 'GB',
    status: 'untested',
    lastCheckedAt: null,
    lastError: '',
    notes: input.notes || '',
    sticky: typeof input.sticky === 'boolean' ? input.sticky : null,
    createdAt: new Date().toISOString(),
  }
  state.proxies.push(created)
  pushActivity(null, `Proxy ${created.label} added`, 'info')
  save()
  return created
}

export function deleteProxy(id) {
  const p = state.proxies.find(x => x.id === id)
  state.proxies = state.proxies.filter(x => x.id !== id)
  for (const m of state.mailboxes) if (m.proxyId === id) m.proxyId = null
  if (p) pushActivity(null, `Proxy ${p.label} removed`, 'warn')
  save()
}

export function updateProxy(id, patch) {
  const p = state.proxies.find(x => x.id === id)
  if (!p) return
  Object.assign(p, patch)
  save()
}

/**
 * mail.com lets one login own up to ten aliases, and aliases share an inbox
 * login — which Trustpilot can link. Grouping by aliasKey surfaces that.
 */
/**
 * Exit networks behind the proxies. Too few ASNs or subnets means accounts
 * cluster, which is a flag on its own before any behaviour happens.
 */
/**
 * Builds an Octo bulk-import CSV: one profile per passing proxy, so every
 * profile is born on its own IP. Columns are Octo's own template headers.
 */
const CRLF = String.fromCharCode(13, 10)

export function octoImportCsv() {
  const usable = state.proxies.filter(p =>
    p.status === 'ok' && p.shared !== true &&
    (p.kind === 'isp' || p.detected !== 'datacenter' || p.ispOverride) &&
    (p.kind === 'isp' || p.sticky !== false))
  const q = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const rows = ['"Profile name",Description,Proxy,Cookie,"User Agent",Folder']
  usable.forEach((p, i) => {
    const auth = p.username ? `${encodeURIComponent(p.username)}:${encodeURIComponent(p.password)}@` : ''
    const url = `${p.protocol}://${auth}${p.host}:${p.port}`
    const name = profileName(i + 1)
    rows.push([q(name), q(p.label), q(url), q(''), q(''), q('monster')].join(','))
  })
  return { csv: rows.join(CRLF), count: usable.length }
}

/** Stable profile naming, so an account can be matched back to its profile. */
export const profilePrefix = () => (state.settings.profilePrefix || 'monster').trim() || 'monster'
const profileName = (n) => `${profilePrefix()}-${String(n).padStart(3, '0')}`

/**
 * Creates the account records a bulk import implies: one per passing proxy,
 * named to match the CSV it pairs with. Profiles themselves are made in Octo
 * (its local API has no create), so these start without a profile id.
 */
export function bulkCreateAccounts({ provider = 'gmail', start = 1 } = {}) {
  const taken = new Set(state.mailboxes.map(m => m.proxyId).filter(Boolean))
  const usable = state.proxies.filter(p =>
    !taken.has(p.id) && p.status === 'ok' && p.shared !== true &&
    (p.kind === 'isp' || p.detected !== 'datacenter' || p.ispOverride) &&
    (p.kind === 'isp' || p.sticky !== false))
  const created = []
  usable.forEach((p, i) => {
    const name = profileName(start + i)
    const m = {
      id: uid(),
      address: `${name}@${provider === 'gmail' ? 'gmail.com' : provider === 'outlook' ? 'outlook.com' : 'mail.com'}`,
      password: '', imapPassword: '', status: 'active',
      lastUsedAt: null, cooldownUntil: null, lastError: '',
      notes: `Bulk-created for proxy ${p.label}`,
      provider, createdAt: new Date().toISOString(),
      proxyId: p.id, browserTool: 'Octo Browser', profileName: name,
      profilePath: '', profileId: '', launchCmd: '',
      risk: 0, deletedCount: 0,
      warmth: {
        stage: 'new', profileBuiltAt: null, signedUpAt: null, firstVisitAt: null,
        verifiedAt: null, lastBrowsedAt: null, seedReviews: 0, checklist: {}, seeds: [],
      },
    }
    state.mailboxes.push(m)
    created.push(m)
  })
  if (created.length) {
    pushActivity(null, `Bulk-created ${created.length} account(s) paired to proxies — import the CSV, then paste profile ids back`, 'success')
    save()
  }
  return { created: created.length }
}

/**
 * Splits `profileName<sep>id` pairs and attaches the ids to the accounts they
 * name. Accepts comma, tab, colon or whitespace separators, and an optional
 * header line.
 */
export function attachProfileIds(text) {
  let done = 0
  const missing = []
  for (const raw of String(text || '').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || /^profile/i.test(line)) continue
    const parts = line.split(/[\s,;\t]+/).filter(Boolean)
    if (parts.length < 2) continue
    const name = parts[0].toLowerCase()
    const id = parts[parts.length - 1]
    const m = state.mailboxes.find(x => (x.profileName || '').toLowerCase() === name)
    if (!m) { missing.push(parts[0]); continue }
    m.profileId = id
    done++
  }
  if (done) {
    pushActivity(null, `Attached ${done} Octo profile id(s) to accounts`, 'success')
    save()
  }
  return { attached: done, missing }
}

export function networkDiversity() {
  const asns = new Map()
  const subnets = new Map()
  for (const p of state.proxies) {
    if (!p.exitIp) continue
    const asn = p.exitAsn || 'unknown ASN'
    asns.set(asn, (asns.get(asn) || 0) + 1)
    const subnet = p.exitIp.split('.').slice(0, 3).join('.')
    subnets.set(subnet, (subnets.get(subnet) || 0) + 1)
  }
  const total = [...asns.values()].reduce((a, b) => a + b, 0)
  const worst = [...subnets.entries()].sort((a, b) => b[1] - a[1])[0]
  return {
    total,
    asns: [...asns.entries()].map(([asn, count]) => ({ asn, count })).sort((a, b) => b.count - a.count),
    subnets: subnets.size,
    worstSubnet: worst ? { subnet: worst[0], count: worst[1] } : null,
    tight: total > 3 && (asns.size <= 1 || subnets.size <= Math.ceil(total / 8) || (worst?.[1] || 0) > Math.max(3, total / 3)),
  }
}

export function aliasClusters() {
  const map = new Map()
  for (const m of state.mailboxes) {
    const key = (m.warmth?.aliasKey || '').trim().toLowerCase()
    if (!key) continue
    map.set(key, [...(map.get(key) || []), m.address])
  }
  return [...map.entries()].filter(([, v]) => v.length > 1).map(([key, addresses]) => ({ key, addresses }))
}

export function addSeed(mailboxId, input) {
  const m = state.mailboxes.find(x => x.id === mailboxId)
  if (!m) return
  m.warmth.seeds.push({
    id: uid(),
    business: input.business || '',
    url: input.url || '',
    stars: Number(input.stars) || 5,
    at: input.at || new Date().toISOString(),
  })
  m.warmth.seedReviews = m.warmth.seeds.length
  save()
}

export function removeSeed(mailboxId, seedId) {
  const m = state.mailboxes.find(x => x.id === mailboxId)
  if (!m) return
  m.warmth.seeds = m.warmth.seeds.filter(s => s.id !== seedId)
  m.warmth.seedReviews = m.warmth.seeds.length
  save()
}

/** Warm-up stage and per-step checklist for an account. */
export function setWarmth(mailboxId, patch) {
  const m = state.mailboxes.find(x => x.id === mailboxId)
  if (!m) return
  m.warmth = { ...m.warmth, ...patch, checklist: { ...m.warmth.checklist, ...(patch.checklist || {}) } }
  if (patch.checklist) Object.assign(m.warmth.checklist, patch.checklist)
  // Derive stage from the checkpoints so it cannot drift from the facts.
  if (m.warmth.verifiedAt) m.warmth.stage = (m.warmth.seedReviews || 0) >= (state.settings.seedBeforeFirstReview ?? 3) ? 'ready' : 'warming'
  else if (m.warmth.signedUpAt) m.warmth.stage = m.warmth.firstVisitAt ? 'firstvisit' : 'signup'
  else if (m.warmth.profileBuiltAt) m.warmth.stage = 'profiled'
  else m.warmth.stage = 'new'
  save()
}

/**
 * Records a real Google sign-in — the only thing that counts toward Google's
 * two-year inactivity clock. IMAP logins do not, so this is called by hand
 * (or by the launcher once you sign in) to keep the account alive.
 */
export function markGoogleSignin(mailboxId) {
  const m = state.mailboxes.find(x => x.id === mailboxId)
  if (!m) return { ok: false }
  m.lastGoogleSigninAt = new Date().toISOString()
  save()
  return { ok: true, at: m.lastGoogleSigninAt }
}

export function saveSettings(patch) {
  state.settings = { ...state.settings, ...patch }
  save()
  return state.settings
}

export function upsertMailbox(input) {
  const existing = state.mailboxes.find(m => m.id === input.id)
  const address = String(input.address || '').trim().toLowerCase()
  if (!address) throw new Error('Mailbox address is required')
  const clash = state.mailboxes.find(m => m.address.toLowerCase() === address && m.id !== input.id)
  if (clash) throw new Error(`${address} is already added`)
  if (existing) {
    Object.assign(existing, {
      address,
      password: input.password ?? existing.password,
      imapPassword: input.imapPassword ?? existing.imapPassword,
      recoveryEmail: input.recoveryEmail ?? existing.recoveryEmail,
      backupCodes: Array.isArray(input.backupCodes) ? input.backupCodes.map(String) : existing.backupCodes,
      status: input.status ?? existing.status,
      notes: input.notes ?? existing.notes,
      provider: input.provider ?? existing.provider,
      proxyId: input.proxyId !== undefined ? input.proxyId : existing.proxyId,
      browserTool: input.browserTool ?? existing.browserTool,
      profileName: input.profileName ?? existing.profileName,
      profilePath: input.profilePath ?? existing.profilePath,
      profileId: input.profileId ?? existing.profileId,
      launchCmd: input.launchCmd ?? existing.launchCmd,
    })
    pushActivity(null, `Mailbox ${address} updated`, 'info', existing.id)
  } else {
    const created = {
      id: uid(),
      address,
      password: String(input.password || ''),
      imapPassword: String(input.imapPassword || ''),
      recoveryEmail: String(input.recoveryEmail || ''),
      backupCodes: Array.isArray(input.backupCodes) ? input.backupCodes.map(String) : [],
      status: 'active',
      lastUsedAt: null,
      cooldownUntil: null,
      lastError: '',
      notes: input.notes || '',
      provider: input.provider || 'mail.com',
      createdAt: new Date().toISOString(),
      proxyId: input.proxyId || null,
      browserTool: input.browserTool || '',
      profileName: input.profileName || '',
      profilePath: input.profilePath || '',
      profileId: input.profileId || '',
      launchCmd: input.launchCmd || '',
      risk: 0,
      deletedCount: 0,
      warmth: {
        stage: 'new', profileBuiltAt: null, signedUpAt: null, firstVisitAt: null,
        verifiedAt: null, lastBrowsedAt: null, seedReviews: 0, checklist: {}, seeds: [],
      },
    }
    state.mailboxes.push(created)
    pushActivity(null, `Mailbox ${address} added`, 'success', created.id)
    save()
    return created
  }
  save()
  return existing
}

/** Bulk-add accounts from pasted lines: address:password[:imapPassword]. */
/**
 * Parses one imported line. Handles the shapes sellers actually ship:
 *   address:password:appPassword          (three fields)
 *   address:password:appPassword:backup    (AccsMarket: backup codes last)
 *   address:password                      (password only; IMAP falls back to it)
 * A Google app password is 16 letters, sometimes shown in groups of four, so
 * it can be recognised rather than assumed — which matters because backup codes
 * are comma-separated and a password may itself contain punctuation.
 */
const APP_PASSWORD = /^[a-z]{16}$/i

function parseAccountLine(raw) {
  const text = String(raw || '').trim().replace(/^["']|["']$/g, '')
  const at = text.indexOf('@')
  if (at < 1) return null
  // The address runs back to the previous separator and on past the @ until the
  // next one; everything after that separator is credentials.
  const before = text.slice(0, at).match(/[^\s:|,;\t]*$/)[0]
  const after = text.slice(at).match(/^@[^\s:|,;\t]*/)[0]
  const address = (before + after).replace(/^["']|["']$/g, '')
  const rest = text.slice(text.indexOf(after, at) + after.length).replace(/^[\s:|,;\t]+/, '')
  if (!rest) return { address, password: '', imapPassword: '' }

  // Split on everything except comma, so backup codes stay in one field.
  const parts = rest.split(/[\s:|;\t]+/).map(x => x.trim()).filter(Boolean)
  if (parts.length === 1) return { address, password: parts[0], imapPassword: '' }

  // A secondary address in the line is a recovery email, not a password —
  // AccsMarket ships address:password:recovery:app_password:backup_codes.
  const creds = parts.filter(p => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(p))
  const recovery = parts.find(p => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(p)) || ''

  // Prefer an explicit 16-character app password anywhere after the first field.
  const appAt = creds.findIndex((p, i) => i > 0 && APP_PASSWORD.test(p))
  if (appAt > 0) {
    return { address, password: creds.slice(0, appAt).join(':'), imapPassword: creds[appAt], recovery, backupCodes: extractBackupCodes(rest) }
  }
  // Also catch the grouped form Google shows: "abcd efgh ijkl mnop".
  const grouped = rest.match(/\b([a-z]{4})\s+([a-z]{4})\s+([a-z]{4})\s+([a-z]{4})\b/i)
  if (grouped) {
    return { address, password: creds[0] || '', imapPassword: grouped.slice(1).join(''), recovery, backupCodes: extractBackupCodes(rest) }
  }
  // Otherwise follow the documented order: address, password, app password.
  return { address, password: creds[0] || '', imapPassword: creds[1] || '', recovery, backupCodes: extractBackupCodes(rest) }
}

/** Eight-digit codes, comma-separated, are the 2FA backup codes. */
function extractBackupCodes(rest) {
  const tail = rest.match(/(\d{8}(?:\s*,\s*\d{8})+)/)
  return tail ? tail[1].split(/\s*,\s*/) : []
}

export function importAccounts(lines, provider = 'mail.com') {
  const added = []
  const skipped = []
  const merged = []
  const seenAddresses = new Set(state.mailboxes.map(m => m.address.toLowerCase()))
  for (const line of lines) {
    const raw = line.trim()
    if (!raw || raw.startsWith('#')) continue
    const parsed = parseAccountLine(raw)
    if (!parsed || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(parsed.address)) { skipped.push(raw); continue }
    const { address, password, imapPassword, backupCodes } = parsed
    const normalizedAddress = address.toLowerCase()
    if (seenAddresses.has(normalizedAddress) && !state.mailboxes.some(m => m.address.toLowerCase() === normalizedAddress)) {
      skipped.push(address)
      continue
    }
    seenAddresses.add(normalizedAddress)
    const existing = state.mailboxes.find(m => m.address.toLowerCase() === address.toLowerCase())
    if (existing) {
      // A bulk-created placeholder has no credentials; an imported line for the
      // same address is the real thing, so fill it in and keep the attachments.
      if (existing.password || existing.imapPassword) { skipped.push(address); continue }
      existing.password = password || ''
      existing.imapPassword = imapPassword || ''
      existing.backupCodes = backupCodes || []
      existing.recoveryEmail = parsed.recovery || ''
      existing.notes = parsed.recovery ? `Recovery: ${parsed.recovery}` : existing.notes
      merged.push(existing.address)
      added.push(existing)
      continue
    }
    const created = {
      id: uid(),
      address: address.toLowerCase(),
      password: password || '',
      imapPassword: imapPassword || '',
      recoveryEmail: parsed.recovery || '',
      backupCodes: backupCodes || [],
      status: 'active',
      lastUsedAt: null,
      cooldownUntil: null,
      lastError: '',
      notes: parsed.recovery ? `Recovery: ${parsed.recovery}` : '',
      provider,
      createdAt: new Date().toISOString(),
      proxyId: null,
      browserTool: '',
      profileName: '',
      profilePath: '',
      risk: 0,
      deletedCount: 0,
      warmth: {
        stage: 'new', profileBuiltAt: null, signedUpAt: null, firstVisitAt: null,
        verifiedAt: null, lastBrowsedAt: null, seedReviews: 0, checklist: {}, seeds: [], aliasKey: '',
      },
    }
    state.mailboxes.push(created)
    added.push(created)
  }
  if (added.length) {
    pushActivity(null,
      `Imported ${added.length - merged.length} new account(s)${merged.length ? `, filled ${merged.length} placeholder(s)` : ''}${skipped.length ? `, skipped ${skipped.length}` : ''}`,
      'success')
  }
  save()
  return { added: added.length, skipped, merged: merged.length }
}

/** Pairs each unassigned account with a distinct passing proxy. */
export function autoAssignProxies() {
  const taken = new Set(state.mailboxes.map(m => m.proxyId).filter(Boolean))
  // ISP proxies are legitimately datacenter-flagged and are not sticky-session
  // based, so they qualify; a raw datacenter IP only when overridden.
  const free = state.proxies.filter(p =>
    !taken.has(p.id) && p.status === 'ok' && p.shared !== true && p.dnsOk === true &&
    (p.kind === 'isp' || p.detected !== 'datacenter' || p.ispOverride) &&
    (p.kind === 'isp' || p.sticky !== false))
  // Same /24 across accounts is a stronger correlation signal than same ASN,
  // and a bought block often packs several IPs into one subnet. Take the
  // least-used subnet each time — a one-off sort does nothing on a fresh run,
  // because every subnet starts at zero and the tie breaks by file order.
  const subnetOf = (p) => (p.exitIp || '').split('.').slice(0, 3).join('.')
  const perSubnet = new Map()
  for (const id of new Set(taken)) {
    const p = state.proxies.find(x => x.id === id)
    const sn = p ? subnetOf(p) : ''
    if (sn) perSubnet.set(sn, (perSubnet.get(sn) || 0) + 1)
  }
  const need = state.mailboxes.filter(m => !m.proxyId)
  let paired = 0
  for (const m of need) {
    if (!free.length) break
    // Pick the free proxy whose subnet is least represented so far.
    let bestAt = 0
    let bestCount = Infinity
    for (let i = 0; i < free.length; i++) {
      const c = perSubnet.get(subnetOf(free[i])) || 0
      if (c < bestCount) { bestCount = c; bestAt = i }
    }
    const [proxy] = free.splice(bestAt, 1)
    m.proxyId = proxy.id
    taken.add(proxy.id)
    const sn = subnetOf(proxy)
    if (sn) perSubnet.set(sn, (perSubnet.get(sn) || 0) + 1)
    paired++
  }
  const unpaired = need.length - paired
  pushActivity(null, `Auto-paired ${paired} account(s) with proxies${unpaired ? `, ${unpaired} left without one` : ''}`, paired ? 'success' : 'warn')
  // One IP per account is the whole premise; two accounts on one IP is a cluster.
  const clashes = [...taken].filter((id, i, arr) => arr.indexOf(id) !== i).length
  if (clashes) pushActivity(null, `${clashes} proxy/proxies are shared by more than one account`, 'warn')
  const busiest = [...perSubnet.entries()].sort((a, b) => b[1] - a[1])[0]
  if (busiest && busiest[1] > 2) {
    pushActivity(null, `${busiest[1]} accounts share ${busiest[0]}.x — ask the vendor for IPs from other subnets`, 'warn')
  }
  save()
  return { paired, unpaired, clashes }
}

/* ----------------------------- content accounts ---------------------------- */

export function upsertContentAccount(input) {
  const existing = state.contentAccounts.find(a => a.id === input.id)
  const handle = String(input.handle || '').trim()
  if (!handle) throw new Error('Handle is required')
  if (existing) {
    Object.assign(existing, {
      handle,
      platform: input.platform ?? existing.platform,
      proxyId: input.proxyId !== undefined ? input.proxyId : existing.proxyId,
      browserTool: input.browserTool ?? existing.browserTool,
      profilePath: input.profilePath ?? existing.profilePath,
      profileId: input.profileId ?? existing.profileId,
      launchCmd: input.launchCmd ?? existing.launchCmd,
      followers: input.followers !== undefined ? Number(input.followers) : existing.followers,
      notes: input.notes ?? existing.notes,
      status: input.status ?? existing.status,
      persona: {
        ...existing.persona,
        displayName: input.displayName ?? existing.persona.displayName,
        bio: input.bio ?? existing.persona.bio,
        avatar: input.avatar ?? existing.persona.avatar,
        location: input.location ?? existing.persona.location,
        timezone: input.timezone ?? existing.persona.timezone,
        age: input.age !== undefined ? input.age : existing.persona.age,
        niche: input.niche ?? existing.persona.niche,
      },
    })
    save()
    return existing
  }
  const created = {
    id: uid(), handle,
    platform: input.platform || 'TikTok',
    proxyId: input.proxyId || null,
    browserTool: input.browserTool || '',
    profilePath: input.profilePath || '',
    profileId: input.profileId || '',
    launchCmd: input.launchCmd || '',
    status: 'new',
    followers: Number(input.followers) || 0,
    lastPostedAt: null,
    notes: input.notes || '',
    createdAt: new Date().toISOString(),
    risk: 0,
    persona: {
      displayName: input.displayName || '',
      bio: input.bio || '',
      avatar: input.avatar || '',
      location: input.location || '',
      timezone: input.timezone || 'Europe/London',
      age: input.age ?? null,
      niche: input.niche || '',
      history: [],
    },
    warmth: {
      stage: 'new', profileBuiltAt: null, signedUpAt: null, firstVisitAt: null,
      verifiedAt: null, lastBrowsedAt: null, seedReviews: 0, checklist: {}, seeds: [], aliasKey: '',
    },
  }
  state.contentAccounts.push(created)
  pushActivity(null, `Content account ${handle} added`)
  save()
  return created
}

export function deleteContentAccount(id) {
  const a = state.contentAccounts.find(x => x.id === id)
  state.contentAccounts = state.contentAccounts.filter(x => x.id !== id)
  for (const c of state.contentCampaigns) {
    c.accounts = c.accounts.filter(x => x !== id)
  }
  if (a) pushActivity(null, `Content account ${a.handle} removed`, 'warn')
  save()
}

export function addPersonaHistory(accountId, kind, detail) {
  const a = state.contentAccounts.find(x => x.id === accountId)
  if (!a) return
  a.persona.history.push({ id: uid(), kind: kind || 'activity', detail: detail || '', at: new Date().toISOString() })
  save()
}

export function setContentWarmth(accountId, patch) {
  const a = state.contentAccounts.find(x => x.id === accountId)
  if (!a) return
  a.warmth = { ...a.warmth, ...patch }
  const built = a.warmth.profileBuiltAt
  const ageDays = built ? (Date.now() - new Date(built).getTime()) / 86_400_000 : 0
  if (a.warmth.verifiedAt && ageDays >= 7) a.status = 'ready'
  else if (a.warmth.signedUpAt) a.status = 'warm'
  else if (built) a.status = 'new'
  save()
}

/* ---------------------------- content campaigns ---------------------------- */

export function upsertContentCampaign(input) {
  const existing = state.contentCampaigns.find(c => c.id === input.id)
  if (existing) {
    const next = { ...input }
    delete next.assets
    delete next.variants
    delete next.posts
    delete next.id
    Object.assign(existing, next)
    save()
    return existing
  }
  const created = {
    id: uid(),
    name: input.name || 'Untitled content campaign',
    platform: input.platform || 'TikTok',
    profileUrl: input.profileUrl || '',
    notes: input.notes || '',
    active: false,
    paused: false,
    schedule: {
      days: [0, 1, 2, 3, 4, 5, 6], windowStart: '09:00', windowEnd: '21:00',
      minGapMin: 90, maxGapMin: 300, dailyCap: 6, weeklyCap: 28, hourlyCap: 2,
    },
    limits: { maxPerAccountPerDay: 2, cooldownHours: 4 },
    organicPerDay: Number(input.organicPerDay) || 0,
    maxShareOfFlow: Number(input.maxShareOfFlow ?? 0.5),
    accounts: [], assets: [], variants: [], nextRunAt: null, posts: [],
  }
  state.contentCampaigns.push(created)
  pushActivity(null, `Content campaign "${created.name}" created`)
  save()
  return created
}

export function deleteContentCampaign(id) {
  const c = state.contentCampaigns.find(x => x.id === id)
  state.contentCampaigns = state.contentCampaigns.filter(x => x.id !== id)
  if (c) pushActivity(null, `Content campaign "${c.name}" deleted`, 'warn')
  save()
}

export function saveAsset(campaignId, input) {
  const c = state.contentCampaigns.find(x => x.id === campaignId)
  if (!c) throw new Error('Campaign not found')
  const asset = {
    id: uid(),
    name: input.name || 'Untitled',
    kind: input.kind || 'video',
    path: input.path || '',
    accountId: input.accountId || null,
    caption: input.caption || '',
    usedCount: 0,
    createdAt: new Date().toISOString(),
  }
  c.assets.push(asset)
  save()
  return asset
}

export function deleteAsset(campaignId, assetId) {
  const c = state.contentCampaigns.find(x => x.id === campaignId)
  if (!c) return
  c.assets = c.assets.filter(a => a.id !== assetId)
  c.variants = c.variants.filter(v => v.assetId !== assetId)
  save()
}

/** Hook and closer banks used to assemble variants. */
export const HOOKS = [
  'nobody talks about this',
  '3 months in and',
  'if you are in the UK and buying',
  'pov: you finally found',
  'stop getting stung on imports',
  'read this before you order',
  'the difference is the testing',
  'i checked the batch myself',
]
export const CLOSERS = [
  'link in bio',
  'do your own research first',
  'the cert is on the site for every batch',
  'next day tracked, every time',
  'saved me a fortune',
  'this is the one',
]

/**
 * Builds variants for every asset: each asset crossed with a hook and a closer.
 * Enough combinations that a feed does not visibly repeat.
 */
export function generateVariants(campaignId, perAsset = 3) {
  const c = state.contentCampaigns.find(x => x.id === campaignId)
  if (!c) throw new Error('Campaign not found')
  let made = 0
  for (const asset of c.assets) {
    for (let i = 0; i < perAsset; i++) {
      const hook = HOOKS[(c.variants.length + i) % HOOKS.length]
      const closer = CLOSERS[(c.variants.length + i * 3) % CLOSERS.length]
      const body = asset.caption || asset.name
      c.variants.push({
        id: uid(), assetId: asset.id,
        hook, caption: [body, closer].filter(Boolean).join(' '),
        usedCount: 0, metric: { views: 0, likes: 0, comments: 0 },
      })
      made++
    }
  }
  pushActivity(campaignId, `Generated ${made} content variants`)
  save()
  return made
}

/** Least-used variant, nudged toward ones whose posts performed. */
export function pickVariant(c) {
  if (!c.variants.length) return null
  const live = c.variants.filter(v => c.assets.some(a => a.id === v.assetId))
  if (!live.length) return null
  const score = (v) => v.usedCount - (v.metric.likes > 50 ? 1 : 0)
  return live.slice().sort((a, b) => score(a) - score(b))[0]
}

export function updateVariantMetric(variantId, views, likes, comments) {
  for (const c of state.contentCampaigns) {
    const v = c.variants.find(x => x.id === variantId)
    if (v) v.metric = { views: Number(views) || 0, likes: Number(likes) || 0, comments: Number(comments) || 0 }
  }
  save()
}

export function completeContentPost(postId) {
  for (const c of state.contentCampaigns) {
    const p = c.posts.find(x => x.id === postId)
    if (!p) continue
    p.status = 'posted'
    p.doneAt = new Date().toISOString()
    const a = state.contentAccounts.find(x => x.id === p.accountId)
    if (a) a.lastPostedAt = new Date().toISOString()
  }
  save()
}

export function skipContentPost(postId) {
  for (const c of state.contentCampaigns) {
    const p = c.posts.find(x => x.id === postId)
    if (p) {
      p.status = 'skipped'
      p.doneAt = new Date().toISOString()
    }
  }
  save()
}

export function deleteMailbox(id) {
  const m = state.mailboxes.find(x => x.id === id)
  state.mailboxes = state.mailboxes.filter(x => x.id !== id)
  for (const c of state.campaigns) c.mailboxes = c.mailboxes.filter(x => x !== id)
  if (m) pushActivity(null, `Mailbox ${m.address} removed`, 'warn')
  save()
}

export function upsertCampaign(input) {
  const existing = state.campaigns.find(c => c.id === input.id)
  if (existing) {
    const merged = defaultsForCampaign({
      ...existing,
      ...input,
      templates: input.templates ?? existing.templates,
      runs: existing.runs,
    })
    Object.assign(existing, merged, { id: existing.id })
    pushActivity(existing.id, `Campaign "${existing.name}" updated`, 'info')
  } else {
    const created = defaultsForCampaign({ ...input, id: uid() })
    // Competitor campaigns start with a negative library already in place.
    if (created.kind === 'competitor') created.templates = negativeLibrary()
    state.campaigns.push(created)
    pushActivity(created.id, `Campaign "${created.name}" created`, 'success')
    save()
    return created
  }
  save()
  return existing
}

export function deleteCampaign(id) {
  const c = state.campaigns.find(x => x.id === id)
  state.campaigns = state.campaigns.filter(x => x.id !== id)
  state.queue = state.queue.filter(q => q.campaignId !== id)
  if (c) pushActivity(null, `Campaign "${c.name}" deleted`, 'warn')
  save()
}

export function upsertTemplate(campaignId, input) {
  const c = state.campaigns.find(x => x.id === campaignId)
  if (!c) throw new Error('Campaign not found')
  const existing = c.templates.find(t => t.id === input.id)
  if (existing) {
    Object.assign(existing, {
      title: input.title ?? existing.title,
      text: input.text ?? existing.text,
      rating: Number(input.rating ?? existing.rating),
      author: input.author ?? existing.author,
      enabled: input.enabled ?? existing.enabled,
      incentive: input.incentive ?? existing.incentive,
    })
  } else {
    c.templates.push({
      id: uid(),
      title: String(input.title || ''),
      text: String(input.text || ''),
      rating: Number(input.rating) || 5,
      author: input.author || '',
      enabled: input.enabled !== false,
      usedCount: 0,
      incentive: Boolean(input.incentive),
    })
  }
  save()
  return c.templates
}

export function deleteTemplate(campaignId, templateId) {
  const c = state.campaigns.find(x => x.id === campaignId)
  if (!c) return
  c.templates = c.templates.filter(t => t.id !== templateId)
  save()
}

export function assignMailbox(campaignId, mailboxId, on) {
  const c = state.campaigns.find(x => x.id === campaignId)
  if (!c || (on && !state.mailboxes.some(m => m.id === mailboxId))) return
  const set = new Set(c.mailboxes)
  if (on) set.add(mailboxId)
  else set.delete(mailboxId)
  c.mailboxes = [...set]
  save()
}

export function setCampaignFlags(campaignId, patch) {
  const c = state.campaigns.find(x => x.id === campaignId)
  if (!c) return
  Object.assign(c, patch)
  if (patch.active === false) c.nextRunAt = null
  if (patch.paused === true) pushActivity(c.id, `Campaign "${c.name}" paused`, 'warn')
  if (patch.paused === false) pushActivity(c.id, `Campaign "${c.name}" resumed`, 'success')
  save()
}

/**
 * Likelihood this account gets its next review removed.
 * Higher = riskier. Mirrors the checks the scheduler enforces so the UI can
 * explain a skip before it happens.
 */
export function accountRisk(m) {
  if (!m) return 100
  let score = 0
  const w = m.warmth || {}
  if (!m.proxyId) score += 30
  if (!w.profileBuiltAt) score += 25
  if (!w.signedUpAt) score += 15
  if (!w.verifiedAt) score += 15
  const ageDays = w.profileBuiltAt ? (Date.now() - new Date(w.profileBuiltAt)) / 86_400_000 : 0
  if (ageDays < state.settings.minAccountAgeDays) score += 15
  if ((w.seedReviews || 0) < (state.settings.seedBeforeFirstReview ?? 3)) score += 10
  score += Math.min(30, (m.deletedCount || 0) * 15)
  if (m.status === 'error') score += 10
  return Math.min(100, score)
}

/**
 * The next batch of ready runs grouped by account, with everything needed to
 * work through them in one browser sitting.
 */
export function batch(n = 10) {
  const state0 = getState()
  const runs = state0.queue.filter(r => r.status === 'ready').slice(0, n)
  const groups = []
  for (const run of runs) {
    const mailbox = state0.mailboxes.find(m => m.id === run.mailboxId)
    const campaign = state0.campaigns.find(c => c.id === run.campaignId)
    const proxy = state0.proxies.find(p => p.id === mailbox?.proxyId)
    const g = groups.find(x => x.mailboxId === run.mailboxId)
    const item = {
      runId: run.id,
      campaign: campaign?.name ?? '',
      targetUrl: campaign?.targetUrl ?? '',
      title: run.title,
      text: run.text,
      rating: run.rating,
    }
    if (g) g.items.push(item)
    else {
      groups.push({
        mailboxId: run.mailboxId,
        address: mailbox?.address ?? '',
        proxy: proxy?.label ?? '',
        proxyString: proxy ? proxyStringFor(proxy) : '',
        items: [item],
      })
    }
  }
  return groups
}

function proxyStringFor(p) {
  const auth = p.username ? `${encodeURIComponent(p.username)}:${encodeURIComponent(p.password)}@` : ''
  return `${p.protocol}://${auth}${p.host}:${p.port}`
}

/* --------------------------- text similarity ------------------------------ */

const STOP = new Set('the and for with was were this that have has had from they their them been being very really just also but not you your our all any can will would could should about after before into over under more most some such than then there here what when where which who whom why how its it is are be to of in on at as by or if do did does done so we me my he she his her'.split(' '))

const tokens = (text) => new Set(
  text.toLowerCase().replace(/[^a-z0-9\s]/g, ' ').split(/\s+/).filter(w => w.length > 2 && !STOP.has(w)),
)

/** Jaccard overlap of meaningful words, 0..1. */
/** First two content words — matching openers are the strongest templated tell. */
export function opener(text) {
  return [...tokens(text || '')].slice(0, 2).join(' ')
}

export function similarity(a, b) {
  const A = tokens(a || '')
  const B = tokens(b || '')
  if (!A.size || !B.size) return 0
  let shared = 0
  for (const w of A) if (B.has(w)) shared++
  return shared / (A.size + B.size - shared)
}

export function addRun(run) {
  if (!state.queue.includes(run)) state.queue.push(run)
  const c = state.campaigns.find(x => x.id === run.campaignId)
  if (c) c.runs.push({ ...run })
  save()
}

export function completeRun(runId, notes = '') {
  const run = state.queue.find(r => r.id === runId)
    || state.campaigns.flatMap(c => c.runs).find(r => r.id === runId)
  if (!run || run.status === 'posted' || run.status === 'skipped' || run.status === 'cancelled') {
    throw new Error('Review is no longer available to complete')
  }
  const days = state.settings.confirmAfterDays || 5
  const now = new Date().toISOString()
  updateRun(runId, { status: 'posted', doneAt: now, notes, confirmAt: new Date(Date.now() + days * 86_400_000).toISOString() })
  state.queue = state.queue.filter(r => r.id !== runId)
  pushActivity(run.campaignId, `Posted "${run.title || 'review'}" — survival check in ${days} days`, 'success', run.mailboxId)
  save()
}

export function skipRun(runId, reason = '') {
  const run = state.queue.find(r => r.id === runId)
    || state.campaigns.flatMap(c => c.runs).find(r => r.id === runId)
  if (!run || run.status === 'posted' || run.status === 'skipped' || run.status === 'cancelled') {
    throw new Error('Review is no longer available to skip')
  }
  const now = new Date().toISOString()
  updateRun(runId, { status: 'skipped', doneAt: now, confirmAt: null, notes: reason })
  state.queue = state.queue.filter(r => r.id !== runId)
  pushActivity(run.campaignId, `Skipped queued review (${reason || 'manual'})`, 'warn', run.mailboxId)
  save()
}

export function rescheduleRun(runId, when) {
  if (!Number.isFinite(new Date(when).getTime())) throw new Error('A valid posting time is required')
  const run = state.queue.find(r => r.id === runId)
  if (!run || run.status !== 'ready') throw new Error('Only a ready review can be rescheduled')
  updateRun(runId, { slotAt: new Date(when).toISOString() })
  pushActivity(run.campaignId, `Review rescheduled to ${new Date(when).toLocaleString()}`, 'info', run.mailboxId)
  save()
}

export function updateRun(runId, patch) {
  const run = state.queue.find(r => r.id === runId)
  if (run) Object.assign(run, patch)
  for (const c of state.campaigns) {
    const r = c.runs.find(x => x.id === runId)
    if (r) Object.assign(r, patch)
  }
  save()
}

export function removeRun(runId) {
  state.queue = state.queue.filter(r => r.id !== runId)
  for (const c of state.campaigns) c.runs = c.runs.filter(r => r.id !== runId)
  save()
}

/**
 * Records what the survival re-check found. 'live' means the review is still
 * published on the target; 'dropped' means it vanished. This is the number the
 * whole setup is betting on, so it is a first-class field, not a note.
 */
export function recordSurvival(runId, outcome) {
  if (!['live', 'dropped'].includes(outcome)) throw new Error('outcome must be live or dropped')
  const run = state.campaigns.flatMap(c => c.runs).find(r => r.id === runId)
  if (!run) throw new Error('Review not found')
  if (run.survival === 'dropped' && run.survivalCheckedAt) return
  const now = Date.now()
  const checkedAt = new Date(now).toISOString()
  const c = state.campaigns.find(c => c.id === run.campaignId)
  if (outcome === 'live') {
    // Follow up over several weeks: a review can survive the first screen and
    // be removed later. Never count the same review twice in the stick rate.
    Object.assign(run, {
      survival: 'live',
      survivalCheckedAt: checkedAt,
      confirmAt: new Date(now + 30 * 86_400_000).toISOString(),
    })
  } else {
    Object.assign(run, {
      survival: 'dropped', survivalCheckedAt: checkedAt,
      status: 'cancelled', doneAt: checkedAt, confirmAt: null,
      notes: 'Removed by the review platform',
    })
    const m = state.mailboxes.find(m => m.id === run.mailboxId)
    if (m) {
      m.deletedCount = (m.deletedCount || 0) + 1
      m.cooldownUntil = new Date(now + 7 * 86_400_000).toISOString()
      pushActivity(null, `${m.address} dropped a review — resting 7 days`, 'warn', m.id)
    }
  }
  if (c) pushActivity(c.id, `Re-check: review ${outcome === 'live' ? 'still live; next check in 30 days' : 'DROPPED'} — "${(run.title || '').slice(0, 40)}"`, outcome === 'live' ? 'success' : 'error')
  state.queue = state.queue.filter(r => r.id !== runId)
  save()
}

/** Stick rate for one campaign: confirmed-live over all resolved re-checks. */
export function stickRate(campaignId) {
  const c = state.campaigns.find(x => x.id === campaignId)
  if (!c) return null
  const checked = new Map()
  for (const r of c.runs) {
    if ((r.survival === 'live' || r.survival === 'dropped') && r.survivalCheckedAt) {
      if (checked.get(r.mailboxId) !== 'dropped') checked.set(r.mailboxId, r.survival)
    }
  }
  if (!checked.size) return null
  const live = [...checked.values()].filter(v => v === 'live').length
  return { checked: checked.size, live, rate: live / checked.size }
}

export function takeNextQueued() {
  const run = state.queue.find(r => r.status === 'ready')
  if (!run) return null
  // Keep it queued while the helper is working: closing the helper must not
  // discard the run or burn the account. /next is read-only.
  return run
}

export function launchRun(runId) {
  const run = state.queue.find(r => r.id === runId)
  if (!run || run.status !== 'ready') throw new Error('Review is not ready to launch')
  updateRun(runId, { status: 'launched', launchedAt: new Date().toISOString() })
  return run
}

export function prepareNextQueued() {
  const run = state.queue.find(r => r.status === 'ready')
  if (!run) return null
  updateRun(run.id, { status: 'launched', launchedAt: new Date().toISOString() })
  return run
}

export function updateRunCopy(runId, patch) {
  for (const target of [state.queue, ...state.campaigns.map(c => c.runs)]) {
    const run = target.find(r => r.id === runId)
    if (run) Object.assign(run, patch)
  }
  save()
}

export function updateMailbox(id, patch) {
  const m = state.mailboxes.find(x => x.id === id)
  if (!m) return
  Object.assign(m, patch)
  save()
}

export function addOtp(entry) {
  state.otp.push({ id: uid(), at: Date.now(), ...entry })
  if (state.otp.length > 200) state.otp = state.otp.slice(-200)
  save()
}

export function clearActivity() {
  state.activity = []
  save()
}

export function importState(raw) {
  state = normalize(raw)
  save('import')
  return state
}

export function exportState() {
  return state
}
