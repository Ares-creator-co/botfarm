// Review lifecycle through the real isolated IPC and console-helper HTTP API.
// Synthetic accounts only: no real credentials, external browser, or live post.
import { WebSocket } from 'ws'

const PORT = process.env.MONSTER_DEBUG_PORT || '9977'
const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()
const target = list.find(t => t.type === 'page' && t.url.includes('index.html'))
if (!target) throw new Error('Isolated Monster window not found')
const ws = new WebSocket(target.webSocketDebuggerUrl, { maxPayload: 64 * 1024 * 1024 })
let id = 0
const pending = new Map()
ws.on('message', raw => {
  const m = JSON.parse(raw.toString())
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id) }
})
await new Promise(r => ws.on('open', r))
const send = (method, params = {}) => new Promise((res, reject) => {
  const i = ++id
  const timer = setTimeout(() => { pending.delete(i); reject(new Error(`CDP timed out: ${method}`)) }, 15000)
  pending.set(i, result => { clearTimeout(timer); res(result) })
  ws.send(JSON.stringify({ id: i, method, params }))
})
const run = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true })
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text)
  return r.result?.result?.value
}
const step = (name, ok, detail = '') => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  ${detail}` : ''}`)
  if (!ok) throw new Error(`Check failed: ${name}`)
}
const api = async (route, body) => {
  const res = await fetch(`http://127.0.0.1:47611${route}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${route}: HTTP ${res.status}: ${await res.text()}`)
  return res.status === 204 ? null : res.json()
}

await run(`(async () => {
  const s = await window.rm.getState()
  for (const c of s.campaigns) await window.rm.deleteCampaign(c.id)
  for (const m of s.mailboxes) await window.rm.deleteMailbox(m.id)
  for (const p of s.proxies) await window.rm.deleteProxy(p.id)
})()`)
const DAY = 86_400_000
const ago = days => new Date(Date.now() - days * DAY).toISOString()
const proxy = await run(`window.rm.saveProxy({ label: 'lifecycle synthetic', host: '127.0.0.2', port: '1', kind: 'isp' })`)
await run(`window.rm.updateProxy(${JSON.stringify(proxy.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '9.9.9.9' })`)
const accounts = []
for (let i = 0; i < 2; i++) {
  const account = await run(`window.rm.saveMailbox({ address: 'lifecycle${i}@example.invalid', password: 'synthetic', proxyId: ${JSON.stringify(proxy.id)} })`)
  await run(`window.rm.setWarmth(${JSON.stringify(account.id)}, { profileBuiltAt: ${JSON.stringify(ago(60))}, signedUpAt: ${JSON.stringify(ago(55))}, firstVisitAt: ${JSON.stringify(ago(54))}, verifiedAt: ${JSON.stringify(ago(53))}, seedReviews: 3 })`)
  accounts.push(account)
}
const campaign = await run(`window.rm.saveCampaign({ name: 'Synthetic lifecycle', targetUrl: 'https://example.invalid/review', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 20, weeklyCap: 100, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 1, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(campaign.id)}, { title: 'Synthetic review', text: 'A synthetic review body used only for lifecycle testing.', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(campaign.id)}, { active: true })`)
for (const account of accounts) await run(`window.rm.assignMailbox(${JSON.stringify(campaign.id)}, ${JSON.stringify(account.id)}, true)`)

let first = null
for (let i = 0; i < 16 && !first; i++) {
  await new Promise(r => setTimeout(r, 5000))
  const s = await run('window.rm.getState()')
  first = s.campaigns.find(c => c.id === campaign.id)?.runs[0]
}
step('synthetic review queued', Boolean(first))
const nextResponse = await fetch('http://127.0.0.1:47611/next')
step('missing profile does not hand over or discard the next review', nextResponse.status === 409)
let state = await run('window.rm.getState()')
step('failed profile launch returns work to ready', state.queue.some(r => r.id === first.id && r.status === 'ready'))
await run(`window.rm.saveMailbox({ id: ${JSON.stringify(first.mailboxId)}, address: ${JSON.stringify(accounts[0].address)}, launchCmd: 'cmd.exe /c exit 0' })`)
const next = await api('/next')
step('helper next identifies the run and assigned account', next.run.id === first.id && next.mailbox.id === first.mailboxId)
state = await run('window.rm.getState()')
step('helper keeps launched work in history', state.queue.some(r => r.id === first.id && r.status === 'launched') && state.campaigns[0].runs.some(r => r.id === first.id && r.status === 'launched'))

await api('/complete', { runId: first.id, notes: 'Synthetic helper completion' })
state = await run('window.rm.getState()')
const completed = state.campaigns.find(c => c.id === campaign.id).runs.find(r => r.id === first.id)
step('helper completion records posted history and a survival check', completed.status === 'posted' && Boolean(completed.doneAt) && new Date(completed.confirmAt) > new Date(Date.now() + 4 * DAY))
step('completed work leaves the active queue', !state.queue.some(r => r.id === first.id))


await run(`window.rm.saveCampaign({ id: ${JSON.stringify(campaign.id)}, notes: 'ordinary campaign edit' })`)
state = await run('window.rm.getState()')
step('campaign edit preserves run history', state.campaigns.find(c => c.id === campaign.id).runs.some(r => r.id === first.id && r.status === 'posted'))

await run(`window.rm.survivedRun(${JSON.stringify(first.id)})`)
state = await run('window.rm.getState()')
const live = state.campaigns.find(c => c.id === campaign.id).runs.find(r => r.id === first.id)
step('live recheck schedules a later follow-up', live.survival === 'live' && new Date(live.confirmAt) > new Date(Date.now() + 29 * DAY))
step('stick rate reflects the first live check', (await run(`window.rm.stickRate(${JSON.stringify(campaign.id)})`))?.rate === 1)

// Separate synthetic campaign: skip is independent of the completed campaign's
// cooldown and relative-flow limits.
const skipCampaign = await run(`window.rm.saveCampaign({ name: 'Synthetic helper skip', targetUrl: 'https://example.invalid/skip', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 20, weeklyCap: 100, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 1, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(skipCampaign.id)}, { title: 'Skip synthetic', text: 'Synthetic copy used solely to verify helper skipping.', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(skipCampaign.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(skipCampaign.id)}, ${JSON.stringify(accounts[1].id)}, true)`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(skipCampaign.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
let second = null
for (let i = 0; i < 20 && !second; i++) {
  await new Promise(r => setTimeout(r, 3000))
  const s = await run('window.rm.getState()')
  second = s.campaigns.find(c => c.id === skipCampaign.id).runs.find(r => r.status === 'ready')
}
step('second synthetic review queued for skip', Boolean(second))
await api('/_test-restore')
state = await run('window.rm.getState()')
step('restart restores unfinished work from campaign history', state.queue.some(r => r.id === second.id))
await api('/skip', { runId: second.id, reason: 'Synthetic helper skip' })
state = await run('window.rm.getState()')
step('helper skip persists history without deleting the record', state.campaigns.find(c => c.id === skipCampaign.id).runs.some(r => r.id === second.id && r.status === 'skipped' && !r.confirmAt))
step('skipped work leaves the active queue', !state.queue.some(r => r.id === second.id))

await run(`window.rm.droppedRun(${JSON.stringify(first.id)})`)
state = await run('window.rm.getState()')
const dropped = state.campaigns.find(c => c.id === campaign.id).runs.find(r => r.id === first.id)
step('late removal updates status and stick rate', dropped.status === 'cancelled' && dropped.survival === 'dropped' && (await run(`window.rm.stickRate(${JSON.stringify(campaign.id)})`))?.rate === 0)
step('drop rests and flags the account once', state.mailboxes.find(m => m.id === first.mailboxId).deletedCount === 1 && Boolean(state.mailboxes.find(m => m.id === first.mailboxId).cooldownUntil))
await run(`window.rm.droppedRun(${JSON.stringify(first.id)})`)
step('a resolved drop is idempotent', (await run('window.rm.getState()')).mailboxes.find(m => m.id === first.mailboxId).deletedCount === 1)

const browser = await fetch('http://127.0.0.1:47611/next', { headers: { origin: 'https://example.invalid', 'sec-fetch-site': 'cross-site' } })
step('helper API does not expose credentials to website origins', browser.status === 403)
const browserNavigation = await fetch('http://127.0.0.1:47611/next', { headers: { 'sec-fetch-dest': 'document', 'sec-fetch-mode': 'navigate' } })
step('helper API does not expose credentials to browser navigation', browserNavigation.status === 403)
ws.close()
