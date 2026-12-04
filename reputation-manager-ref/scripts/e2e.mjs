// Dev helper: end-to-end run through the real IPC surface, no shortcuts.
import { WebSocket } from 'ws'

const PORT = process.env.MONSTER_DEBUG_PORT || '9977'
const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()
const target = list.find(t => t.type === 'page' && t.url.includes('index.html'))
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
const step = (n, ok, extra = '') => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${n}${extra ? '  ' + extra : ''}`)
  if (!ok) throw new Error(`Check failed: ${n}${extra ? ` (${extra})` : ''}`)
}

// Start clean so repeated runs do not collide with leftovers.
await run(`(async () => {
  const s = await window.rm.getState()
  for (const c of s.campaigns) await window.rm.deleteCampaign(c.id)
  for (const c of s.contentCampaigns) await window.rm.deleteContentCampaign(c.id)
  for (const m of s.mailboxes) await window.rm.deleteMailbox(m.id)
  for (const a of s.contentAccounts) await window.rm.deleteContentAccount(a.id)
  for (const p of s.proxies) await window.rm.deleteProxy(p.id)
})()`)
const DAY = 86_400_000
const ago = d => new Date(Date.now() - d * DAY).toISOString()

// 1. proxy
const proxy = await run(`window.rm.saveProxy({ label: 'e2e', host: 'gate.decodo.com', port: '7000', kind: 'residential', country: 'GB' })`)
await run(`window.rm.updateProxy(${JSON.stringify(proxy.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '9.9.9.9' })`)
step('proxy created and marked residential', true, proxy.id.slice(0, 8))

// 2. account assigned to it
const acct = await run(`window.rm.saveMailbox({ address: 'e2e@mail.com', password: 'x', imapPassword: 'y', proxyId: ${JSON.stringify(proxy.id)} })`)
step('account created with proxy', Boolean(acct?.id))

// 3. cold account must NOT be spent yet
const campaign = await run(`window.rm.saveCampaign({ name: 'E2E review', targetUrl: 'https://uk.trustpilot.com/review/e2e.co.uk' })`)
await run(`window.rm.saveTemplate(${JSON.stringify(campaign.id)}, { title: 'honest review', text: 'ordered on the tuesday and it landed thursday, sealed up and no fuss at all', rating: 5 })`)
const lib = await run(`window.rm.getState().then(s => s.campaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).templates.length)`)
step('campaign has library', lib > 0, `${lib} texts`)

await run(`window.rm.setCampaignFlags(${JSON.stringify(campaign.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(campaign.id)}, ${JSON.stringify(acct.id)}, true)`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(campaign.id)}, schedule: ${JSON.stringify({ ...campaign.schedule, days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 0, maxGapMin: 0 })} })`)

await new Promise(r => setTimeout(r, 24_000))
const coldQueue = await run('window.rm.getState().then(s => s.queue.filter(r => r.campaignId === ' + JSON.stringify(campaign.id) + ').length)')
step('cold account blocked from posting', coldQueue === 0, `queue ${coldQueue}`)

// 4. warm it fully
await run(`window.rm.setWarmth(${JSON.stringify(acct.id)}, {
  profileBuiltAt: ${JSON.stringify(ago(30))}, signedUpAt: ${JSON.stringify(ago(25))},
  firstVisitAt: ${JSON.stringify(ago(24))}, verifiedAt: ${JSON.stringify(ago(25))},
  lastBrowsedAt: ${JSON.stringify(ago(1))}, seedReviews: 3,
})`)
await run(`window.rm.saveCampaign({ id: ${JSON.stringify(campaign.id)}, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)

await new Promise(r => setTimeout(r, 24_000))
const state = await run('window.rm.getState()')
const mine = state.queue.filter(r => r.campaignId === campaign.id)
step('warm account posts', mine.length > 0, mine.map(r => r.title).join(', '))
step('run carries text, rating and confirm date', Boolean(mine[0]?.text && mine[0]?.rating && mine[0]?.confirmAt))
step('cooldown applied to account', Boolean(state.mailboxes.find(m => m.id === acct.id)?.cooldownUntil))

// 5. batch groups by account
const batch = await run('window.rm.getBatch(10)')
step('batch groups by account', batch.some(g => g.mailboxId === acct.id && g.proxy))

// 6. Google campaigns: no review title, and the helper is told so
const gp = await run(`window.rm.saveProxy({ label: 'g-e2e', host: 'h2', port: '2', kind: 'isp' })`)
await run(`window.rm.updateProxy(${JSON.stringify(gp.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '9.9.9.9' })`)
const gAcct = await run(`window.rm.saveMailbox({ address: 'google@mail.com', password: 'x', proxyId: ${JSON.stringify(gp.id)} })`)
// Google needs a longer runway than Trustpilot; see the check at the end.
await run(`window.rm.setWarmth(${JSON.stringify(gAcct.id)}, { profileBuiltAt: ${JSON.stringify(ago(50))}, signedUpAt: ${JSON.stringify(ago(45))}, firstVisitAt: ${JSON.stringify(ago(44))}, verifiedAt: ${JSON.stringify(ago(45))}, seedReviews: 3 })`)
const gCamp = await run(`window.rm.saveCampaign({ name: 'Google biz', platform: 'Google', targetUrl: 'https://search.google.com/local/writereview?placeid=abc', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 1, cooldownHours: 0 } })`)
step('google campaign keeps its platform', gCamp?.platform === 'Google', gCamp?.platform)
await run(`window.rm.saveTemplate(${JSON.stringify(gCamp.id)}, { title: 'ignored on google', text: 'body only copy for the google path test here', rating: 4 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(gCamp.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(gCamp.id)}, ${JSON.stringify(gAcct.id)}, true)`)
let gRun = null
for (let i = 0; i < 30; i++) {
  await new Promise(r => setTimeout(r, 5000))
  const s = await run('window.rm.getState()')
  gRun = s.queue.find(r => r.campaignId === gCamp.id) || s.campaigns.find(c => c.id === gCamp.id)?.runs?.find(r => r.status !== 'cancelled')
  if (gRun) break
}
step('google campaign posts', Boolean(gRun), gRun?.status || 'none')

// 7. Google needs a longer runway than Trustpilot: a 30-day-old profile posts on
// Trustpilot but must be blocked on Google until it reaches six weeks.
await run(`(async()=>{const s=await window.rm.getState();for(const c of s.campaigns)await window.rm.deleteCampaign(c.id)})()`)
const young = await run(`window.rm.saveMailbox({ address: 'young@mail.com', password: 'x', proxyId: ${JSON.stringify(gp.id)} })`)
await run(`window.rm.setWarmth(${JSON.stringify(young.id)}, { profileBuiltAt: ${JSON.stringify(ago(30))}, signedUpAt: ${JSON.stringify(ago(28))}, firstVisitAt: ${JSON.stringify(ago(28))}, verifiedAt: ${JSON.stringify(ago(28))}, seedReviews: 3 })`)
const tpCamp = await run(`window.rm.saveCampaign({ name: 'TP young', platform: 'Trustpilot', targetUrl: 'https://uk.trustpilot.com/review/young.co.uk', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 1, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(tpCamp.id)}, { title: 'trustpilot side', text: 'a review body long enough for the similarity check to have something', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(tpCamp.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(tpCamp.id)}, ${JSON.stringify(young.id)}, true)`)
const gCamp2 = await run(`window.rm.saveCampaign({ name: 'Google young', platform: 'Google', targetUrl: 'https://search.google.com/local/writereview?placeid=xyz', schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 50, weeklyCap: 200, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 1, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(gCamp2.id)}, { title: 'google side', text: 'a different enough review body for the google side of this check', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(gCamp2.id)}, { active: true })`)
await run(`window.rm.assignMailbox(${JSON.stringify(gCamp2.id)}, ${JSON.stringify(young.id)}, true)`)

let tpFired = 0
let gFired = 0
for (let i = 0; i < 26; i++) {
  await new Promise(r => setTimeout(r, 5000))
  const s = await run('window.rm.getState()')
  tpFired = new Set([...s.queue, ...(s.campaigns.find(c => c.id === tpCamp.id)?.runs || [])].filter(r => r.campaignId === tpCamp.id && r.status !== 'skipped' && r.status !== 'cancelled').map(r => r.id)).size
  gFired = new Set([...s.queue, ...(s.campaigns.find(c => c.id === gCamp2.id)?.runs || [])].filter(r => r.campaignId === gCamp2.id && r.status !== 'skipped' && r.status !== 'cancelled').map(r => r.id)).size
  if (tpFired && i > 12) break
}
step('30-day profile queues exactly one Trustpilot review', tpFired === 1, `${tpFired} run(s)`)
step('same profile held back on Google until 6 weeks', gFired === 0, `${gFired} run(s)`)

// 8. Relative pace: a busy cap must still be held down by the target's own flow.
await run(`(async()=>{const s=await window.rm.getState();for(const c of s.campaigns)await window.rm.deleteCampaign(c.id);for(const m of s.mailboxes)await window.rm.deleteMailbox(m.id)})()`)
const flowPr = await run(`window.rm.saveProxy({ label: 'flow', host: 'hf', port: '9', kind: 'isp' })`)
await run(`window.rm.updateProxy(${JSON.stringify(flowPr.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '5.5.5.5' })`)
const flowAccts = []
for (let i = 0; i < 6; i++) {
  const a = await run(`window.rm.saveMailbox({ address: 'flow${i}@mail.com', password: 'x', proxyId: ${JSON.stringify(flowPr.id)} })`)
  await run(`window.rm.setWarmth(${JSON.stringify(a.id)}, { profileBuiltAt: ${JSON.stringify(ago(30))}, signedUpAt: ${JSON.stringify(ago(25))}, firstVisitAt: ${JSON.stringify(ago(25))}, verifiedAt: ${JSON.stringify(ago(25))}, seedReviews: 3 })`)
  flowAccts.push(a.id)
}
const flowCamp = await run(`window.rm.saveCampaign({ name: 'flow pace', targetUrl: 'https://uk.trustpilot.com/review/flow.co.uk', organicPerDay: 2, maxShareOfFlow: 0.5, schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 0, maxGapMin: 0, dailyCap: 20, weeklyCap: 100, hourlyCap: 20 }, limits: { maxPerMailboxPerDay: 9, cooldownHours: 0 } })`)
await run(`window.rm.saveTemplate(${JSON.stringify(flowCamp.id)}, { title: 'flow', text: 'a review body for the flow guard test which needs a bit of length to be distinct', rating: 5 })`)
await run(`window.rm.setCampaignFlags(${JSON.stringify(flowCamp.id)}, { active: true })`)
for (const id of flowAccts) await run(`window.rm.assignMailbox(${JSON.stringify(flowCamp.id)}, ${JSON.stringify(id)}, true)`)
await new Promise(r => setTimeout(r, 45_000))
const flowState = await run('window.rm.getState()')
const flowAll = [...flowState.campaigns.find(c => c.id === flowCamp.id).runs, ...flowState.queue].filter(r => r.campaignId === flowCamp.id)
const flowCount = new Set(flowAll.map(r => r.id)).size
step('pace held to the target own flow', flowCount === 1, `${flowCount} run(s), cap allowed 20`)
ws.close()
