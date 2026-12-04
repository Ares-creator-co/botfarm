// Dev helper: end-to-end test of the content engine.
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

const proxy = await run(`window.rm.saveProxy({ label: 'c-e2e', host: 'h', port: '1', kind: 'isp', country: 'GB' })`)
await run(`window.rm.updateProxy(${JSON.stringify(proxy.id)}, { status: 'ok', detected: 'residential', sticky: true, dnsOk: true, exitIp: '8.8.4.4' })`)

const acct = await run(`window.rm.saveContentAccount({ handle: '@test_acct', platform: 'TikTok', proxyId: ${JSON.stringify(proxy.id)} })`)
step('content account created', Boolean(acct?.id))

const campaign = await run(`window.rm.saveContentCampaign({ name: 'E2E channel', platform: 'TikTok' })`)
await run(`window.rm.saveAsset(${JSON.stringify(campaign.id)}, { name: 'clip1.mp4', kind: 'video', caption: 'batch testing clip' })`)
await run(`window.rm.saveAsset(${JSON.stringify(campaign.id)}, { name: 'clip2.mp4', kind: 'video', caption: 'second clip' })`)
const made = await run(`window.rm.generateVariants(${JSON.stringify(campaign.id)}, 3)`)
step('variants generated (2 assets x 3)', made === 6, `made ${made}`)

const dupes = await run(`(async () => {
  const s = await window.rm.getState()
  const c = s.contentCampaigns.find(x => x.id === ${JSON.stringify(campaign.id)})
  const caps = c.variants.map(v => v.caption)
  return caps.length - new Set(caps).size
})()`)
step('no duplicate captions', dupes === 0, `${dupes} dupes`)

// cold account: channel active but nothing eligible yet
await run(`window.rm.saveContentCampaign({ id: ${JSON.stringify(campaign.id)}, active: true, accounts: [${JSON.stringify(acct.id)}],
  schedule: { days: [0,1,2,3,4,5,6], windowStart: '00:00', windowEnd: '23:59', minGapMin: 1, maxGapMin: 1, dailyCap: 20, weeklyCap: 100, hourlyCap: 20 }, limits: { maxPerAccountPerDay: 1, cooldownHours: 0 }, nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
await new Promise(r => setTimeout(r, 24_000))
const before = await run(`window.rm.getState().then(s => s.contentCampaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).posts.length)`)
step('cold account blocked from posting', before === 0, `posts ${before}`)

// warm + due
await run(`window.rm.setContentWarmth(${JSON.stringify(acct.id)}, { profileBuiltAt: ${JSON.stringify(ago(30))}, signedUpAt: ${JSON.stringify(ago(25))}, firstVisitAt: ${JSON.stringify(ago(24))}, verifiedAt: ${JSON.stringify(ago(25))}, lastBrowsedAt: ${JSON.stringify(ago(1))} })`)
await run(`window.rm.saveContentCampaign({ id: ${JSON.stringify(campaign.id)}, active: true, accounts: [${JSON.stringify(acct.id)}], nextRunAt: ${JSON.stringify(new Date(Date.now() - 1000).toISOString())} })`)
let posts = []
for (let i = 0; i < 24 && !posts.length; i++) {
  await new Promise(r => setTimeout(r, 5000))
  posts = await run(`window.rm.getState().then(s => s.contentCampaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).posts)`)
}

const state = await run('window.rm.getState()')
step('post queued after warm-up', posts.length > before, `${posts.length} total`)
step('post has hook, caption and account', Boolean(posts.at(-1)?.hook && posts.at(-1)?.caption && posts.at(-1)?.accountId))
step('account marked as used', Boolean(state.contentAccounts.find(a => a.id === acct.id)?.lastPostedAt))

const used = await run(`(async () => {
  const s = await window.rm.getState()
  const c = s.contentCampaigns.find(x => x.id === ${JSON.stringify(campaign.id)})
  return c.variants.filter(v => v.usedCount > 0).length
})()`)
step('picked variants incremented', used > 0, `${used} used`)

// metric lifting affects selection
await run(`window.rm.setVariantMetric(${JSON.stringify(campaign.id)}, 1000, 500, 20).catch(() => {})`)
const variantId = await run(`window.rm.getState().then(s => s.contentCampaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).variants[0].id)`)
await run(`window.rm.setVariantMetric(${JSON.stringify(variantId)}, 5000, 900, 40)`)
const metric = await run(`window.rm.getState().then(s => s.contentCampaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).variants[0].metric.likes)`)
step('variant metrics stored', metric === 900, `likes ${metric}`)

// completion
await run(`window.rm.completeContentPost(${JSON.stringify(posts.at(-1).id)})`)
const status = await run(`window.rm.getState().then(s => s.contentCampaigns.find(c => c.id === ${JSON.stringify(campaign.id)}).posts.at(-1).status)`)
step('post can be completed', status === 'posted', status)
ws.close()
