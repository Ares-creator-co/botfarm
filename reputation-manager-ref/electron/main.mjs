// Electron main process — desktop shell for Monster.
import { app, BrowserWindow, Menu, Tray, clipboard, dialog, ipcMain, nativeImage, Notification, shell } from 'electron'
import http from 'node:http'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import * as store from './store.mjs'
import * as scheduler from './scheduler.mjs'
import { startContent } from './content-scheduler.mjs'
import { bridgeAvailable, latestOtp, openBridge } from './automation.mjs'
import { classify, dnsLeak, proxyString, testProxy } from './proxy.mjs'
import * as byteful from './byteful.mjs'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DEV_URL = process.env.VITE_DEV_SERVER_URL
const API_PORT = Number(process.env.MONSTER_API_PORT) || 47610

let win = null
let tray = null
let quitting = false
let apiServer = null
let stopScheduler = null
let stopContent = null
let stopRecheck = null
let lastNotifiedRun = null

const NL = String.fromCharCode(10)

app.setAppUserModelId('com.monster.desktop')

/* -------------------------------- window ---------------------------------- */

function createWindow() {
  win = new BrowserWindow({
    width: 1320,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: '#0f1115',
    show: false,
    autoHideMenuBar: true,
    title: 'Monster',
    icon: path.join(__dirname, '..', 'build', 'icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      spellcheck: true,
    },
  })

  win.once('ready-to-show', () => {
    win.show()
    if (store.getState()?.settings.startMinimized) win.minimize()
  })

  win.on('close', (e) => {
    if (quitting) return
    if (store.getState()?.settings.closeToTray) {
      e.preventDefault()
      win.hide()
      tray?.displayBalloon?.({ title: 'Monster', content: 'Still running — campaigns stay scheduled in the tray.' })
    }
  })

  win.on('closed', () => { win = null })

  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:/i.test(url)) { shell.openExternal(url); return { action: 'deny' } }
    return { action: 'allow' }
  })

  if (DEV_URL) win.loadURL(DEV_URL)
  else win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'))
}

/** Best-effort lookup of common antidetect launchers in LOCALAPPDATA. */
/**
 * Last-resort browser guess. Uses the same path table as the named lookups, so
 * a tool installed under Program Files is found — this used to search only
 * %LOCALAPPDATA%\Programs and so missed every default install location.
 */
function findAntidetectExe() {
  for (const tool of KNOWN_TOOLS) {
    const exe = toolExe(tool)
    if (exe) return exe
  }
  return ''
}

function focusWindow() {
  if (!win) createWindow()
  else {
    if (win.isMinimized()) win.restore()
    win.show()
    win.focus()
  }
}

/* --------------------------------- tray ----------------------------------- */

function buildTray() {
  const icon = nativeImage.createFromPath(path.join(__dirname, '..', 'build', 'tray.png'))
  tray = new Tray(icon.isEmpty() ? nativeImage.createEmpty() : icon)
  tray.setToolTip('Monster')
  const refresh = () => {
    const s = store.getState()
    const ready = (s?.queue.filter(q => q.status === 'ready').length || 0)
      + (s?.contentCampaigns.flatMap(c => c.posts).filter(p => p.status === 'ready').length || 0)
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: `Ready reviews: ${ready}`, enabled: false },
      { type: 'separator' },
      { label: 'Open dashboard', click: focusWindow },
      { label: 'Copy latest OTP', click: copyLatestOtp },
      { type: 'separator' },
      { label: 'Quit', click: () => { quitting = true; app.quit() } },
    ]))
  }
  refresh()
  tray.on('click', focusWindow)
  tray.on('double-click', focusWindow)
  return refresh
}

async function copyLatestOtp() {
  const state = store.getState()
  const latest = state?.otp.at(-1)
  if (!latest) {
    if (Notification.isSupported()) new Notification({ title: 'No OTP yet', body: 'Fetch one from the dashboard first.' }).show()
    return
  }
  clipboard.writeText(latest.code)
  store.pushActivity(null, `OTP ${latest.code} copied to clipboard`, 'info')
  if (Notification.isSupported()) new Notification({ title: 'OTP copied', body: latest.code }).show()
  notifyRenderer()
}

/* --------------------------------- IPC ------------------------------------ */

function notifyRenderer() {
  if (win && !win.isDestroyed()) win.webContents.send('state:changed')
}

/** Byteful keys from settings, falling back to the environment. */
function bytefulKeys() {
  const s = store.getState()?.settings || {}
  return {
    publicKey: String(process.env.MONSTER_BYTEFUL_PUBLIC || s.bytefulPublicKey || '').trim(),
    privateKey: String(process.env.MONSTER_BYTEFUL_PRIVATE || s.bytefulPrivateKey || '').trim(),
  }
}

/** Trial/plan bytes left, or a reason the UI can show instead of guessing. */
async function providerBalance() {
  const { publicKey, privateKey } = bytefulKeys()
  try {
    const s = await byteful.summary(publicKey, privateKey)
    return { ok: true, ...s, gb: s.left / 1e9 }
  } catch (err) {
    return { ok: false, error: err.message }
  }
}

function registerIpc() {
  ipcMain.handle('app:info', () => ({
    version: app.getVersion(),
    paths: store.dataPaths(),
    bridge: bridgeAvailable(),
    loginItem: app.getLoginItemSettings().openAtLogin,
    platform: process.platform,
  }))

  ipcMain.handle('state:get', () => store.getState())
  ipcMain.handle('settings:save', (_e, patch) => {
    const s = store.saveSettings(patch)
    if ('runAtLogin' in patch) app.setLoginItemSettings({ openAtLogin: Boolean(patch.runAtLogin), args: ['--hidden'] })
    notifyRenderer()
    return s
  })

  ipcMain.handle('content:account-save', (_e, input) => { const a = store.upsertContentAccount(input); notifyRenderer(); return a })
  ipcMain.handle('content:account-delete', (_e, id) => { store.deleteContentAccount(id); notifyRenderer() })
  ipcMain.handle('content:persona-history', (_e, id, kind, detail) => { store.addPersonaHistory(id, kind, detail); notifyRenderer() })
  ipcMain.handle('content:account-warmth', (_e, id, patch) => { store.setContentWarmth(id, patch); notifyRenderer() })
  ipcMain.handle('content:campaign-save', (_e, input) => { const c = store.upsertContentCampaign(input); notifyRenderer(); return c })
  ipcMain.handle('content:campaign-delete', (_e, id) => { store.deleteContentCampaign(id); notifyRenderer() })
  ipcMain.handle('content:asset-save', (_e, campaignId, input) => { const a = store.saveAsset(campaignId, input); notifyRenderer(); return a })
  ipcMain.handle('content:asset-delete', (_e, campaignId, assetId) => { store.deleteAsset(campaignId, assetId); notifyRenderer() })
  ipcMain.handle('content:variants-generate', (_e, campaignId, per) => { const n = store.generateVariants(campaignId, per); notifyRenderer(); return n })
  ipcMain.handle('content:post-complete', (_e, postId) => { store.completeContentPost(postId); notifyRenderer() })
  ipcMain.handle('content:post-skip', (_e, postId) => { store.skipContentPost(postId); notifyRenderer() })
  ipcMain.handle('content:variant-metric', (_e, variantId, v, l, c) => { store.updateVariantMetric(variantId, v, l, c); notifyRenderer() })
  ipcMain.handle('content:open-asset', (_e, path) => { if (path) shell.openPath(path) })
  ipcMain.handle('content:pick-asset', async () => {
    const res = await dialog.showOpenDialog(win, {
      title: 'Add media',
      properties: ['openFile', 'multiSelections'],
      filters: [
        { name: 'Media', extensions: ['mp4', 'mov', 'webm', 'jpg', 'jpeg', 'png', 'heic'] },
        { name: 'All files', extensions: ['*'] },
      ],
    })
    return res.canceled ? [] : res.filePaths
  })

  ipcMain.handle('octo:test', async () => {
    const token = String(store.getState().settings.octoToken || '').trim()
    try {
      const res = await fetch('http://127.0.0.1:58888/api/profiles/start', {
        method: 'POST',
        headers: { 'content-type': 'application/json', 'x-octo-api-token': token, authorization: `Bearer ${token}` },
        body: JSON.stringify({ uuid: '00000000000000000000000000000000' }),
        signal: AbortSignal.timeout(8000),
      })
      await res.text()
      // 401 means the Octo desktop app is not signed in; anything else means the
      // local session is live and the profile id was simply not found.
      return res.status === 401
        ? { ok: false, detail: 'Octo is not signed in — open the app and log in' }
        : { ok: true, detail: `API answering (HTTP ${res.status})` }
    } catch (err) {
      return { ok: false, detail: err.message }
    }
  })

  ipcMain.handle('proxy:save', (_e, input) => { const p = store.upsertProxy(input); notifyRenderer(); return p })
  ipcMain.handle('proxy:delete', (_e, id) => { store.deleteProxy(id); notifyRenderer() })
  ipcMain.handle('proxy:update', (_e, id, patch) => { store.updateProxy(id, patch); notifyRenderer() })
  ipcMain.handle('proxy:string', (_e, id) => {
    const p = store.getState().proxies.find(x => x.id === id)
    return p ? proxyString(p) : ''
  })
  ipcMain.handle('proxy:test', async (_e, id) => runProxyTest(id))

  ipcMain.handle('proxy:recheck-all', async () => {
    const all = store.getState().proxies.map(p => p.id)
    let ok = 0
    for (const id of all) {
      try { const r = await runProxyTest(id); if (r.ok) ok++ } catch {}
      await new Promise(res => setTimeout(res, 1200))
    }
    return { tested: all.length, ok }
  })

  async function runProxyTest(id) {
    const p = store.getState().proxies.find(x => x.id === id)
    if (!p) throw new Error('Proxy not found')
    let result
    try {
      result = await testProxy(p)
    } catch (err) {
      result = { ok: false, ip: '', status: 0, ms: 0, error: err.message }
    }
    let detected = null
    let leak = null
    if (result.ok) {
      leak = await dnsLeak(p)
      detected = await classify(result.ip)
      // Sticky check: a rotating session hands out a new IP every request.
      try {
        const again = await testProxy(p)
        result.sticky = again.ok && again.ip === result.ip
      } catch {
        result.sticky = false
      }
    }

    const warnings = []
    const isIsp = p.kind === 'isp' || p.kind === 'residential'
    if (detected?.kind === 'datacenter' && !p.ispOverride) {
      warnings.push(isIsp
        ? 'classed as datacenter — if the vendor sold this as static residential, tick ISP and re-test'
        : 'datacenter IP — reviews get filtered from these')
    }
    if (detected?.country && detected.country !== p.country) warnings.push(`exit is ${detected.country}, expected ${p.country}`)
    if (result.sticky === false) warnings.push('IP changed between requests — session is not sticky')
    if (detected?.proxyFlag) warnings.push('listed as a known proxy')
    if (detected?.asn && detected.asn === 'AS-') warnings.push('no ASN reported')
    if (leak && !leak.ok) warnings.push('target did not resolve or respond through the proxy tunnel')

    store.updateProxy(id, {
      status: result.ok && leak?.ok && result.sticky !== false ? 'ok' : 'failing',
      lastCheckedAt: new Date().toISOString(),
      lastError: result.ok ? warnings.join('; ') : (result.error || `HTTP ${result.status}`),
      detected: detected?.kind || 'unknown',
      exitIp: result.ip,
      exitAsn: detected?.asn || '',
      exitIsp: detected?.isp || '',
      sticky: result.sticky ?? null,
      dnsOk: leak?.ok ?? null,
    })
    store.pushActivity(null, result.ok
      ? `Proxy ${p.label}: ${detected?.kind || 'unknown'} (${detected?.isp || '?'} ${detected?.asn || ''}), exit ${result.ip}${result.sticky === false ? ', NOT sticky' : ''}`
      : `Proxy ${p.label} failed: ${result.error || `HTTP ${result.status}`}`,
    !result.ok ? 'error' : warnings.length ? 'warn' : 'success')
    notifyRenderer()
    return { ...result, detected, warnings }
  }

  ipcMain.handle('browser:launch', async (_e, kind, id) => {
    const state = store.getState()
    const entity = kind === 'content'
      ? state.contentAccounts.find(x => x.id === id)
      : state.mailboxes.find(x => x.id === id)
    if (!entity) throw new Error('Account not found')

    const proxy = state.proxies.find(p => p.id === entity.proxyId)
    const label = entity.address || entity.handle
    const ok = await launchProfile(entity)
    if (!ok) return { launched: false }

    store.pushActivity(null, proxy
      ? `Profile launched — ${label}, proxy ${proxy.label}`
      : `Profile launched — ${label} (no proxy assigned!)`,
    proxy ? 'info' : 'warn', id)
    notifyRenderer()
    return { launched: true }
  })

  ipcMain.handle('alias:clusters', () => store.aliasClusters())
  ipcMain.handle('octo:csv', async () => {
    const { csv, count } = store.octoImportCsv()
    if (!count) return { saved: null, count }
    const res = await dialog.showSaveDialog(win, {
      title: 'Save Octo import file',
      defaultPath: `octo-profiles-${new Date().toISOString().slice(0, 10)}.csv`,
      filters: [{ name: 'CSV', extensions: ['csv'] }],
    })
    if (res.canceled || !res.filePath) return { saved: null, count }
    fs.writeFileSync(res.filePath, csv, 'utf8')
    store.pushActivity(null, `Octo import file written with ${count} profile(s)`, 'success')
    notifyRenderer()
    return { saved: res.filePath, count }
  })

  /** Creates the account records the bulk CSV implies, one per free proxy. */
  ipcMain.handle('octo:bulk-accounts', (_e, input) => {
    const res = store.bulkCreateAccounts(input || {})
    notifyRenderer()
    return res
  })

  /** Writes the profile roster: the names Octo will get, to paste ids back onto. */
  ipcMain.handle('octo:roster', async () => {
    const names = store.getState().mailboxes
      .filter(m => m.profileName && !m.profileId)
      .map(m => `${m.profileName},`)
    if (!names.length) return { saved: null, count: 0 }
    const res = await dialog.showSaveDialog(win, {
      title: 'Save profile roster',
      defaultPath: `octo-roster-${new Date().toISOString().slice(0, 10)}.csv`,
      filters: [{ name: 'CSV', extensions: ['csv'] }],
    })
    if (res.canceled || !res.filePath) return { saved: null, count: 0 }
    fs.writeFileSync(res.filePath, `profile,id${String.fromCharCode(13, 10)}${names.join(String.fromCharCode(13, 10))}`, 'utf8')
    return { saved: res.filePath, count: names.length }
  })

  ipcMain.handle('octo:attach-ids', (_e, text) => {
    const res = store.attachProfileIds(text)
    notifyRenderer()
    return res
  })

  ipcMain.handle('proxy:diversity', () => store.networkDiversity())

  ipcMain.handle('byteful:summary', () => providerBalance())

  /** Pull static IPs already bought, skipping any already in the list. */
  ipcMain.handle('byteful:owned', async () => {
    const { publicKey, privateKey } = bytefulKeys()
    const rows = await byteful.ownedStatic({ publicKey, privateKey })
    const seen = new Set(store.getState().proxies.map(p => `${p.host}:${p.port}`))
    const fresh = rows.filter(r => !seen.has(`${r.host}:${r.port}`))
    for (const row of fresh) store.upsertProxy(row)
    if (fresh.length) {
      store.pushActivity(null, `Imported ${fresh.length} bought Byteful static IP(s) — test each before assigning`, 'success')
      notifyRenderer()
    }
    return { added: fresh.length, found: rows.length }
  })

  /** Build sticky sessions straight into the proxy list, unassigned. */
  ipcMain.handle('byteful:build', async (_e, input) => {
    const { publicKey, privateKey } = bytefulKeys()
    const rows = await byteful.buildSessions({ ...input, publicKey, privateKey })
    for (const row of rows) store.upsertProxy(row)
    store.pushActivity(null, `Byteful issued ${rows.length} sticky session(s) — test each before assigning`, 'success')
    notifyRenderer()
    return { added: rows.length }
  })

  ipcMain.handle('seed:add', (_e, mailboxId, input) => { store.addSeed(mailboxId, input); notifyRenderer() })
  ipcMain.handle('seed:remove', (_e, mailboxId, seedId) => { store.removeSeed(mailboxId, seedId); notifyRenderer() })

  ipcMain.handle('warmth:set', (_e, mailboxId, patch) => { store.setWarmth(mailboxId, patch); notifyRenderer() })

  ipcMain.handle('mailbox:google-signin', (_e, mailboxId) => {
    const res = store.markGoogleSignin(mailboxId)
    if (res.ok) notifyRenderer()
    return res
  })

  ipcMain.handle('mailbox:import', (_e, lines, provider) => {
    const res = store.importAccounts(lines, provider)
    notifyRenderer()
    return res
  })
  ipcMain.handle('mailbox:autopair', () => {
    const res = store.autoAssignProxies()
    notifyRenderer()
    return res
  })
  ipcMain.handle('mailbox:save', (_e, input) => { const m = store.upsertMailbox(input); notifyRenderer(); return m })
  ipcMain.handle('mailbox:delete', (_e, id) => { store.deleteMailbox(id); notifyRenderer() })
  ipcMain.handle('mailbox:update', (_e, id, patch) => { store.updateMailbox(id, patch); notifyRenderer() })

  ipcMain.handle('campaign:save', (_e, input) => { const c = store.upsertCampaign(input); notifyRenderer(); return c })
  ipcMain.handle('campaign:delete', (_e, id) => { store.deleteCampaign(id); notifyRenderer() })
  ipcMain.handle('campaign:flags', (_e, id, patch) => { store.setCampaignFlags(id, patch); notifyRenderer() })
  ipcMain.handle('campaign:assign', (_e, campaignId, mailboxId, on) => { store.assignMailbox(campaignId, mailboxId, on); notifyRenderer() })

  ipcMain.handle('template:save', (_e, campaignId, input) => { const t = store.upsertTemplate(campaignId, input); notifyRenderer(); return t })
  ipcMain.handle('template:delete', (_e, campaignId, templateId) => { store.deleteTemplate(campaignId, templateId); notifyRenderer() })

  ipcMain.handle('otp:fetch', async (_e, mailboxId) => {
    const state = store.getState()
    const mailbox = state.mailboxes.find(m => m.id === mailboxId)
    if (!mailbox) throw new Error('Mailbox not found')
    const code = await latestOtp(mailbox)
    if (code) {
      store.addOtp({ mailboxId, code, source: 'dashboard' })
      store.pushActivity(null, `Verification code ${code} received for ${mailbox.address}`, 'success', mailboxId)
      notifyRenderer()
      if (Notification.isSupported()) new Notification({ title: 'Verification code found', body: code }).show()
    }
    return code
  })

  ipcMain.handle('otp:copy', (_e, code) => { clipboard.writeText(String(code)); store.pushActivity(null, `OTP ${code} copied to clipboard`, 'info'); notifyRenderer() })

  ipcMain.handle('run:launch', (_e, runId) => launchRun(runId))

  ipcMain.handle('run:update', (_e, runId, patch) => {
    store.updateRunCopy(runId, { title: patch.title ?? '', text: patch.text ?? '' })
    notifyRenderer()
  })

  ipcMain.handle('run:complete', (_e, runId, notes) => {
    store.completeRun(runId, notes || '')
    notifyRenderer()
  })

  ipcMain.handle('run:skip', (_e, runId, reason) => {
    store.skipRun(runId, reason || '')
    notifyRenderer()
  })

  ipcMain.handle('run:reschedule', (_e, runId, when) => {
    store.rescheduleRun(runId, when)
    notifyRenderer()
  })

  ipcMain.handle('run:survived', (_e, runId) => {
    store.recordSurvival(runId, 'live')
    notifyRenderer()
  })

  ipcMain.handle('run:dropped', (_e, runId) => {
    store.recordSurvival(runId, 'dropped')
    notifyRenderer()
  })

  ipcMain.handle('campaign:stickrate', (_e, campaignId) => store.stickRate(campaignId))

  ipcMain.handle('campaign:explain', (_e, campaignId, mailboxId) => {
    const c = store.getState().campaigns.find(x => x.id === campaignId)
    return c ? scheduler.explain(c, mailboxId) : []
  })
  ipcMain.handle('batch:get', (_e, n) => store.batch(n || 10))
  ipcMain.handle('batch:copy', (_e, n) => {
    const groups = store.batch(n || 10)
    const text = groups.map(g => [
      `ACCOUNT ${g.address}`,
      g.proxy ? `proxy ${g.proxy}` : 'no proxy',
      ...g.items.map(i => `--- ${i.campaign} (${i.rating}★) ---${NL}${i.title}${NL}${i.text}${NL}${i.targetUrl}`),
    ].join(NL)).join(NL + NL)
    clipboard.writeText(text)
    store.pushActivity(null, `Copied a batch of ${groups.reduce((a, g) => a + g.items.length, 0)} review(s)`, 'info')
    notifyRenderer()
    return text
  })

  ipcMain.handle('activity:clear', () => { store.clearActivity(); notifyRenderer() })

  ipcMain.handle('clipboard:write', (_e, text) => { clipboard.writeText(String(text)); store.pushActivity(null, 'Copied to clipboard', 'info'); notifyRenderer() })

  ipcMain.handle('data:export', async () => {
    const res = await dialog.showSaveDialog(win, {
      title: 'Export Monster data',
      defaultPath: `monster-${new Date().toISOString().slice(0, 10)}.json`,
      filters: [{ name: 'JSON', extensions: ['json'] }],
    })
    if (res.canceled || !res.filePath) return null
      fs.writeFileSync(res.filePath, JSON.stringify(store.exportState(), null, 2))
    store.pushActivity(null, `Data exported to ${res.filePath}`, 'success')
    notifyRenderer()
    return res.filePath
  })

  ipcMain.handle('data:backup', () => {
    const file = store.snapshot('manual')
    store.pushActivity(null, 'Manual backup created', 'success')
    notifyRenderer()
    return file
  })

  ipcMain.handle('data:import', async () => {
    const res = await dialog.showOpenDialog(win, { title: 'Import backup', filters: [{ name: 'JSON', extensions: ['json'] }], properties: ['openFile'] })
    if (res.canceled || !res.filePaths[0]) return null
      const raw = JSON.parse(fs.readFileSync(res.filePaths[0], 'utf8'))
    if (!raw || typeof raw !== 'object' || !Array.isArray(raw.campaigns)) throw new Error('Not a Monster backup')
    store.importState(raw)
    notifyRenderer()
    return true
  })

  ipcMain.handle('data:opendir', () => shell.openPath(store.dataPaths().dir))
  ipcMain.handle('data:opensub', (_e, sub) => shell.openPath(sub))

  ipcMain.handle('shell:external', (_e, url) => {
    if (/^https?:/i.test(url)) shell.openExternal(url)
  })

  ipcMain.handle('window:open-bridge', (_e, runId, campaignId) => openHelper(runId, campaignId))
}

/**
 * Opens an account's browser profile. Most reliable route first: a recorded
 * launch command with %PROFILE% substituted, then a known vendor CLI by id,
 * then the profile folder or the vendor app.
 */
async function launchProfile(entity) {
  const spawnDetached = (bin, args) => spawn(bin, args, { detached: true, stdio: 'ignore' }).unref()

  const cmd = String(entity.launchCmd || '').trim()
  if (cmd) {
    const filled = cmd.replace(/%PROFILE%/g, entity.profileId || entity.profilePath || '')
    spawn('cmd.exe', ['/c', filled], { detached: true, stdio: 'ignore' }).unref()
    return true
  }

  if (entity.profileId) {
    const tool = KNOWN_TOOLS.find(t => t.name.toLowerCase() === String(entity.browserTool || '').toLowerCase())
    if (tool) {
      // The vendor's local API launches the exact profile; the exe flag is a
      // fallback for when that app is not running or the tier lacks the API.
      if (tool.api && await callLocalApi(tool, entity.profileId)) return true
      const exe = toolExe(tool)
      if (exe) {
        spawnDetached(exe, tool.args(entity.profileId))
        return true
      }
    }
  }

  const folder = String(entity.profilePath || '')
  if (folder && fs.existsSync(folder)) {
    if (folder.toLowerCase().endsWith('.exe')) spawnDetached(folder, [])
    else {
      const exe = fs.readdirSync(folder).find(f => /\.exe$/i.test(f)) || findAntidetectExe()
      if (exe) spawnDetached(exe, [`--user-data-dir=${folder}`])
    }
    return true
  }

  // Never guess a browser for posting. Opening an installed vendor's default
  // window would put the account on the wrong profile, session and exit IP.
  return false
}

/** Calls a vendor's localhost API to open one profile. Silent on failure. */
async function callLocalApi(tool, profileId) {
  // Octo authenticates its localhost API through the logged-in desktop session,
  // so normally no token is needed. An optional token is still sent if present.
  const token = String(process.env.MONSTER_OCTO_TOKEN || store.getState()?.settings.octoToken || '').trim()
  try {
    const req = tool.api(profileId)
    const headers = {}
    if (req.body) headers['content-type'] = 'application/json'
    // Octo gates its local API behind a logged-in token (SA13 / 401).
    if (token) {
      headers['x-octo-api-token'] = token
      headers.authorization = `Bearer ${token}`
    }
    const res = await fetch(`http://127.0.0.1:${req.port}${req.path}`, {
      method: req.method,
      headers,
      body: req.body ? JSON.stringify(req.body) : undefined,
      signal: AbortSignal.timeout(8000),
    })
    return res.ok
  } catch {
    return false
  }
}

/** Antidetect vendors the launcher knows: local API, install path, CLI args. */
// Order matters: the last-resort fallback takes the first one installed, and
// this machine runs Octo by choice, so Octo leads the list.
const KNOWN_TOOLS = [
  {
    name: 'Octo Browser',
    dirs: [['Programs', 'Octo Browser', 'Octo Browser.exe'], ['Octo Browser', 'Octo Browser.exe']],
    api: id => ({ port: 58888, path: '/api/profiles/start', method: 'POST', body: { uuid: id } }),
    args: id => [`--profile-id=${id}`],
  },
  {
    name: 'Dolphin Anty',
    dirs: [['Programs', 'Dolphin Anty', 'Dolphin Anty.exe'], ['Dolphin Anty', 'Dolphin Anty.exe']],
    api: id => ({ port: 3001, path: `/v1/profiles/start/${id}`, method: 'POST' }),
    args: id => ['--profile-id', id],
  },
  {
    name: 'AdsPower Global',
    dirs: [['Programs', 'AdsPower Global', 'AdsPower Global.exe'], ['AdsPower Global', 'AdsPower Global.exe']],
    api: id => ({ port: 50325, path: `/api/v1/browser/start?user_id=${id}`, method: 'GET' }),
    args: id => ['--profile-id', id],
  },
  {
    name: 'Incogniton',
    dirs: [['Programs', 'Incogniton', 'Incogniton.exe'], ['Incogniton', 'Incogniton.exe']],
    api: id => ({ port: 35000, path: `/profile/launch/${id}`, method: 'GET' }),
    args: id => ['--profile-id', id],
  },
  {
    name: 'Multilogin',
    dirs: [['Programs', 'Multilogin', 'Multilogin.exe'], ['Multilogin', 'Multilogin.exe']],
    api: id => ({ port: 45000, path: `/api/v1/local/profile/${id}/start`, method: 'GET' }),
    args: id => ['--profile-id', id],
  },
]

/** Resolves a vendor's install path from its candidate subdirectories. */
function toolExe(tool) {
  const roots = [process.env.LOCALAPPDATA || '', process.env.ProgramFiles || '', process.env['ProgramFiles(x86)'] || '']
  for (const root of roots) {
    if (!root) continue
    for (const parts of tool.dirs) {
      const full = path.join(root, ...parts)
      if (fs.existsSync(full)) return full
    }
  }
  return ''
}

/** Opens the console helper even when nothing is queued yet. */
async function openHelper(runId, campaignId) {
  const state = store.getState()
  const queued = runId ? [...state.queue, ...state.campaigns.flatMap(c => c.runs)].find(r => r.id === runId) : null
  if (queued) return launchRun(queued.id, true)

  const campaign = state.campaigns.find(c => c.id === campaignId)
  const mailbox = state.mailboxes.find(m => campaign?.mailboxes.includes(m.id))
  if (!campaign || !mailbox) {
    store.pushActivity(campaignId ?? null, 'Cannot open the helper: add a mail.com account first.', 'warn')
    notifyRenderer()
    return null
  }
  if (campaign.targetUrl) shell.openExternal(campaign.targetUrl)
  openBridge({ id: '', campaignId: campaign.id }, campaign, null, mailbox)
  return null
}

async function launchRun(runId, external) {
  if (!runId) return null
  const state = store.getState()
  const run = [...state.queue, ...state.campaigns.flatMap(c => c.runs)].find(r => r.id === runId)
  if (!run) return null
  const campaign = state.campaigns.find(c => c.id === run.campaignId)
  const mailbox = state.mailboxes.find(m => m.id === run.mailboxId)
  const template = campaign?.templates.find(t => t.id === run.templateId)
    || { title: run.title, text: run.text, rating: run.rating }

  store.launchRun(runId)
  store.pushActivity(run.campaignId, `Opened review form for ${mailbox?.address || 'mailbox'}`, 'info', run.mailboxId)
  notifyRenderer()

  if (mailbox && !external) {
    if (!await launchProfile(mailbox)) {
      store.updateRun(runId, { status: 'ready', launchedAt: null })
      store.pushActivity(run.campaignId, 'The assigned browser profile could not be opened — not falling back to a different browser', 'error', mailbox.id)
      notifyRenderer()
      return { launched: false }
    }
  }
  if (campaign?.targetUrl && !external) shell.openExternal(campaign.targetUrl)
  if (bridgeAvailable() && mailbox) {
    openBridge(run, campaign || {}, template, mailbox)
  } else if (!bridgeAvailable()) {
    store.pushActivity(run.campaignId, 'Console helper missing — opened the URL only', 'warn')
    notifyRenderer()
  }
  return { launched: true, runId }
}

/* ------------------------------- local API -------------------------------- */
// Used by the console helper window: poll the next ready run, push an OTP,
// report completion.

function startApi() {
  apiServer = http.createServer(async (req, res) => {
    const url = new URL(req.url, `http://127.0.0.1:${API_PORT}`)
    const json = (code, body) => {
      res.writeHead(code, { 'content-type': 'application/json' })
      res.end(JSON.stringify(body))
    }
    const read = async () => {
      let raw = ''
      for await (const chunk of req) raw += chunk
      return raw ? JSON.parse(raw) : {}
    }

    try {
      if (url.pathname === '/health') return json(200, { ok: true })
      if (process.env.MONSTER_DATA_DIR && url.pathname === '/_test-restore') {
        store.flush()
        store.load()
        notifyRenderer()
        return json(200, { ok: true })
      }
      // Helper calls come from the local PowerShell client, not a website.
      // Reject browser cross-origin requests: a web page could otherwise read
      // credentials or complete a queued review through this loopback API.
      if (req.headers.origin) return json(403, { error: 'browser access is not allowed' })
      if (req.method === 'GET' && url.pathname !== '/health') {
        if (req.headers['sec-fetch-dest'] === 'document' || req.headers['sec-fetch-mode'] === 'navigate' || req.headers.upgrade) {
          return json(403, { error: 'local helper client required' })
        }
      }
      if (url.pathname === '/next') {
        const run = store.takeNextQueued()
        if (!run) return json(204, {})
        const state = store.getState()
        const campaign = state.campaigns.find(c => c.id === run.campaignId)
        const mailbox = state.mailboxes.find(m => m.id === run.mailboxId)
        store.prepareNextQueued(run.id)
        if (!mailbox || !await launchProfile(mailbox)) {
          store.updateRun(run.id, { status: 'ready', launchedAt: null })
          return json(409, { error: 'Could not open the next account\'s assigned browser profile' })
        }
        notifyRenderer()
        return json(200, {
          run,
          campaign: campaign ? {
            id: campaign.id, name: campaign.name, targetUrl: campaign.targetUrl,
            platform: campaign.platform, businessName: campaign.businessName,
            requiresTitle: campaign.platform !== 'Google',
          } : null,
          mailbox: mailbox ? { id: mailbox.id, address: mailbox.address, password: mailbox.password } : null,
        })
      }
      if (url.pathname === '/otp' && req.method === 'POST') {
        const body = await read()
        const state = store.getState()
        const mailbox = state.mailboxes.find(m => m.address === body.mailboxId)
        if (!mailbox) return json(404, { error: 'mailbox not found' })
        const code = await latestOtp(mailbox)
        if (code) {
          store.addOtp({ mailboxId: mailbox.id, code, source: 'helper' })
          store.pushActivity(null, `Verification code ${code} received for ${mailbox.address}`, 'success', mailbox.id)
          notifyRenderer()
          if (Notification.isSupported()) new Notification({ title: 'Verification code', body: `${code} — from ${mailbox.address}` }).show()
        }
        return json(200, { code })
      }
      if (url.pathname === '/secure-copy-toast') {
        const body = await read()
        if (body.code) {
          clipboard.writeText(String(body.code))
          store.addOtp({ mailboxId: body.mailboxId, code: String(body.code), source: 'helper-copy' })
          notifyRenderer()
          if (Notification.isSupported()) new Notification({ title: 'OTP copied', body: String(body.code) }).show()
        }
        return json(200, { ok: true })
      }
      if (url.pathname === '/complete' && req.method === 'POST') {
        const body = await read()
        store.completeRun(body.runId, body.notes || '')
        notifyRenderer()
        return json(200, { ok: true })
      }
      if (url.pathname === '/skip' && req.method === 'POST') {
        const body = await read()
        store.skipRun(body.runId, body.reason || 'Skipped in helper')
        notifyRenderer()
        return json(200, { ok: true })
      }
      return json(404, { error: 'not found' })
    } catch (err) {
      return json(500, { error: err.message })
    }
  })
  apiServer.on('error', (err) => console.error('API server:', err.message))
  apiServer.listen(API_PORT, '127.0.0.1')
}

/* --------------------------------- lifecycle ------------------------------ */

function checkDueNotifications() {
  const state = store.getState()
  if (!state?.settings.notifyOnReady) return
  const ready = state.queue.filter(r => r.status === 'ready')
  const newest = ready.at(-1)
  if (newest && newest.id !== lastNotifiedRun) {
    lastNotifiedRun = newest.id
    if (Notification.isSupported()) {
      const n = new Notification({ title: 'Review ready to post', body: newest.title || 'A queued review is waiting', silent: false })
      n.on('click', focusWindow)
      n.show()
    }
    notifyRenderer()
  }
}

app.whenReady().then(() => {
  store.load()
  registerIpc()
  startApi()
  createWindow()
  const refreshTray = buildTray()
  stopScheduler = scheduler.start(() => {
    notifyRenderer()
    refreshTray()
    checkDueNotifications()
  })
  stopContent = startContent(() => {
    notifyRenderer()
    refreshTray()
  })

  // Weekly proxy recheck: IPs degrade and a datacenter reclassification poisons
  // every account on it, so the list is re-tested on a timer, gently, one per
  // 1.2s so the vendor is never hammered.
  let recheckTimeout = null
  const WEEK_MS = 7 * 24 * 3600_000
  const recheck = async () => {
    const all = store.getState().proxies
    if (!all.length) return
    store.pushActivity(null, `Weekly proxy recheck: ${all.length} proxy/proxies`, 'info')
    let ok = 0
    for (const p of all) {
      try { const r = await runProxyTest(p.id); if (r.ok) ok++ } catch {}
      await new Promise(res => setTimeout(res, 1200))
    }
    store.pushActivity(null, `Proxy recheck finished: ${ok}/${all.length} passing`, ok === all.length ? 'success' : 'warn')
    notifyRenderer()
  }
  let recheckRunning = false
  const recheckTimer = setInterval(() => {
    if (recheckRunning) return
    recheckRunning = true
    recheck().catch(() => {}).finally(() => { recheckRunning = false })
  }, WEEK_MS)
  stopRecheck = () => {
    clearInterval(recheckTimer)
    clearTimeout(recheckTimeout)
  }
  // First pass runs an hour after launch, not immediately — the user may still
  // be importing and testing by hand.
  recheckTimeout = setTimeout(() => {
    if (recheckRunning) return
    recheckRunning = true
    recheck().catch(() => {}).finally(() => { recheckRunning = false })
  }, 3600_000)

  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: 'File', submenu: [
      { label: 'Export data…', click: () => win?.webContents.send('menu:export') },
      { label: 'Back up now', click: () => store.snapshot('manual') },
      { type: 'separator' },
      { label: 'Quit', click: () => { quitting = true; app.quit() } },
    ] },
    { label: 'View', submenu: [
      { role: 'reload' }, { role: 'toggleDevTools' }, { type: 'separator' },
      { role: 'resetZoom' }, { role: 'zoomIn' }, { role: 'zoomOut' }, { type: 'separator' }, { role: 'togglefullscreen' },
    ] },
    { label: 'Help', submenu: [{ label: 'Data folder', click: () => shell.openPath(store.dataPaths().dir) }] },
  ]))

  if (process.argv.includes('--hidden')) win?.hide()

  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow() })
})

app.on('before-quit', () => {
  quitting = true
  stopScheduler?.()
  stopContent?.()
  stopRecheck?.()
  apiServer?.close()
  store.flush()
})

app.on('window-all-closed', () => {
  if (!store.getState()?.settings.closeToTray) app.quit()
})
