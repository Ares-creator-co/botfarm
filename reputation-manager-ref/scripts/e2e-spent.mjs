// One-account-per-business and one-post-per-account-per-day regression.
// Runs only through the isolated app's real IPC, with synthetic fixtures.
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
const ago = d => new Date(Date.now() - d * 86_400_000).toISOString()

await run(`(async () => {
  const s = await window.rm.getState()
  for (const c of s.campaigns) await window.rm.deleteCampaign(c.id)
  for (const m of s.mailboxes) await window.rm.deleteMailbox(m.id)
  for (const p of s.proxies) await window.rm.deleteProxy(p.id)
})()`)
const proxy = await run(`window.rm.saveProxy({ label: 'spent synthetic', host: '127.0.0.3', port: '1', kind: 'isp' })`)
await run(`window.rm.updateProxy(${JSON.stringify(proxy.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '7.7.7.7' })`)
const acct = await run(`window.rm.saveMailbox({ address: 'spent@example.invalid', password: 'synthetic', proxyId: ${JSON.stringify(proxy.id)} })`)
await run(`window.rm.setWarmth(${JSON.stringify(acct.id)}, { profileBuiltAt: ${JSON.stringify(ago(60))}, signedUpAt: ${JSON.stringify(ago(55))}, firstVisitAt: ${JSON.stringify(ago(54))}, verifiedAt: ${JSON.stringify(ago(53))}, seedReviews: 3 })`)

const campaign = await run(`window.rm.saveCampaign({ name: 'Synthetic spend', targetUrl: 'https://example.invalid/review', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 9, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(campaign.id)}, { title: 'Synthetic review', text: 'Synthetic copy for verifying the account spend and daily pacing rules.', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(campaign.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(campaign.id)}, ${JSON.stringify(acct.id)}, true)`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(campaign.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)

let first = null
for (let i = 0; i < 20 && !first; i++) {
  await new Promise(r => setTimeout(r, 3000))
  const s = await run('window.rm.getState()')
  first = s.campaigns.find(c => c.id === campaign.id)?.runs[0]
}
step('account used once on its business', Boolean(first))
step('a spent account is not reused on the same business', (await run(`window.rm.explain(${JSON.stringify(campaign.id)}, ${JSON.stringify(acct.id)})`)).includes('spent here'))

await run(`window.rm.skipRun(${JSON.stringify(first.id)}, 'synthetic spend cleanup')`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(campaign.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
await new Promise(r => setTimeout(r, 22000))
let state = await run('window.rm.getState()')
step('skipping does not free a spent account for the same business', state.campaigns.find(c => c.id === campaign.id).runs.filter(r => r.status !== 'skipped' && r.status !== 'cancelled').length === 1)
step('the spend blocker is explained on demand', (await run(`window.rm.explain(${JSON.stringify(campaign.id)}, ${JSON.stringify(acct.id)})`)).includes('spent here'))

// Reset only this synthetic fixture, then prove a second business cannot use
// the same account again today even when both campaigns are otherwise due.
await run(`window.rm.deleteCampaign(${JSON.stringify(campaign.id)})`)
const a = await run(`window.rm.saveCampaign({ name: 'Synthetic business A', targetUrl: 'https://example.invalid/a', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 9, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(a.id)}, { title: 'A', text: 'Synthetic review copy for business A only.', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(a.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(a.id)}, ${JSON.stringify(acct.id)}, true)`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(a.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
let firstToday = false
for (let i = 0; i < 20 && !firstToday; i++) {
  await new Promise(r => setTimeout(r, 3000))
  firstToday = (await run('window.rm.getState()')).campaigns.find(c => c.id === a.id).runs.length === 1
}
step('first business queued for daily pacing test', firstToday)
const b = await run(`window.rm.saveCampaign({ name: 'Synthetic business B', targetUrl: 'https://example.invalid/b', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 9, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(b.id)}, { title: 'B', text: 'Synthetic review copy for business B only.', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(b.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(b.id)}, ${JSON.stringify(acct.id)}, true)`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(b.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
await new Promise(r => setTimeout(r, 22000))
state = await run('window.rm.getState()')
step('one account posts at most once across all businesses per day', state.campaigns.flatMap(c => c.runs).filter(r => r.mailboxId === acct.id && r.status !== 'skipped' && r.status !== 'cancelled').length === 1)
ws.close()
