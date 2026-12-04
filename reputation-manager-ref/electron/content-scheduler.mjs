// Content engine. Same protections as the review engine, but for posting
// library material across social accounts: warm-up gate, one proxy per account,
// per-account caps, cooldowns, randomised gaps and a variant pool that rotates.
import * as store from './store.mjs'

const TICK_MS = 20_000
const DAY_MS = 86_400_000
const MINUTE_MS = 60_000

const toMinutes = (hhmm) => {
  const [h, m] = String(hhmm || '00:00').split(':').map(Number)
  return (h || 0) * 60 + (m || 0)
}

function inWindow(date, schedule) {
  const now = date.getHours() * 60 + date.getMinutes()
  const start = toMinutes(schedule.windowStart)
  let end = toMinutes(schedule.windowEnd)
  if (end <= start) end += 24 * 60
  const adjusted = now < start && end > 24 * 60 ? now + 24 * 60 : now
  return { inside: adjusted >= start && adjusted <= end }
}

function nextInWindow(from, schedule) {
  const start = toMinutes(schedule.windowStart)
  const endRaw = toMinutes(schedule.windowEnd)
  const end = endRaw <= start ? endRaw + 24 * 60 : endRaw
  const cursor = new Date(from)
  for (let i = 0; i < 21; i++) {
    cursor.setDate(cursor.getDate() + i)
    if (!schedule.days.includes(cursor.getDay())) continue
    const base = new Date(cursor)
    base.setHours(0, 0, 0, 0)
    const earliest = new Date(base.getTime() + start * MINUTE_MS)
    const latest = new Date(base.getTime() + end * MINUTE_MS)
    if (latest <= from) continue
    const slot = new Date(Math.max(from.getTime(), earliest.getTime()))
    slot.setSeconds(0, 0)
    return slot
  }
  return null
}

// Rotates so contested accounts are shared fairly between channels.
let rotation = 0

const countPosts = (c, since) => c.posts.filter(p => p.status !== 'cancelled' && new Date(p.slotAt) >= since).length

function planNext(c, from, onChange) {
  if (!c.schedule.days?.length) { c.nextRunAt = null; return }
  const base = nextInWindow(from, c.schedule)
  if (!base) { c.nextRunAt = null; return }
  const gap = c.schedule.minGapMin + Math.random() * Math.max(0, c.schedule.maxGapMin - c.schedule.minGapMin)
  let next = new Date(base.getTime() + gap * MINUTE_MS)
  if (!inWindow(next, c.schedule).inside) next = nextInWindow(new Date(base), c.schedule) || base
  c.nextRunAt = next.toISOString()
  onChange?.()
}

function accountEligible(account, c, now, reserved, usedToday) {
  if (!account || account.status === 'banned' || account.status === 'resting') return false
  if (usedToday.has(account.id)) return false
  if (reserved.has(account.id)) return false
  // Warm-up gate, mirroring the review engine: no cold account on a first post.
  const settings = store.getState().settings
  if (settings.requireWarmAccount) {
    const w = account.warmth || {}
    if (!w.profileBuiltAt || !w.signedUpAt || !w.firstVisitAt || !w.verifiedAt) return false
    if ((now - new Date(w.profileBuiltAt)) / DAY_MS < settings.minAccountAgeDays) return false
  }
  const proxy = store.getState().proxies.find(p => p.id === account.proxyId)
  if (!proxy || proxy.status !== 'ok') return false
  if (proxy.detected === 'datacenter' && !proxy.ispOverride) return false
  if (proxy.sticky === false || proxy.dnsOk !== true) return false
  if (!c.accounts.includes(account.id)) return false
  if (account.lastPostedAt && now - new Date(account.lastPostedAt) < c.limits.cooldownHours * 3600_000) return false
  const dayStart = new Date(now)
  dayStart.setHours(0, 0, 0, 0)
  const today = c.posts.filter(p => p.accountId === account.id && p.status !== 'cancelled' && new Date(p.slotAt) >= dayStart).length
  return today < c.limits.maxPerAccountPerDay
}

const pickAccount = (c, accounts, now, reserved, usedToday) => accounts
  .filter(a => accountEligible(a, c, now, reserved, usedToday))
  .sort((a, b) => {
    const at = a.lastPostedAt ? new Date(a.lastPostedAt).getTime() : 0
    const bt = b.lastPostedAt ? new Date(b.lastPostedAt).getTime() : 0
    return at - bt
  })[0] || null

export function runContentTick() {
  const state = store.getState()
  if (!state) return false
  const now = new Date()
  let changed = false
  const reserved = new Set()
  const dayStart = new Date(now); dayStart.setHours(0, 0, 0, 0)
  const usedToday = new Set(state.contentCampaigns.flatMap(c => c.posts)
    .filter(p => p.status !== 'cancelled' && p.status !== 'skipped' && new Date(p.slotAt) >= dayStart)
    .map(p => p.accountId))

  const order = state.contentCampaigns.slice()
  if (order.length > 1) {
    rotation = (rotation + 1) % order.length
    order.push(...order.splice(0, rotation))
  }

  for (const c of order) {
    if (!c.active || c.paused) continue
    const accounts = c.accounts.length
      ? state.contentAccounts.filter(a => c.accounts.includes(a.id))
      : []
    if (!accounts.length || !c.variants.length) continue

    if (countPosts(c, new Date(now.getTime() - 3600_000)) >= c.schedule.hourlyCap) continue
    const dayStart = new Date(now)
    dayStart.setHours(0, 0, 0, 0)
    if (countPosts(c, dayStart) >= c.schedule.dailyCap) continue
    if (countPosts(c, new Date(now.getTime() - 7 * DAY_MS)) >= c.schedule.weeklyCap) continue
    // Relative pace, same as the review engine: a channel's own posting rate is
    // what makes ours look natural or sudden.
    if (c.organicPerDay > 0 && c.schedule.dailyCap > 0) {
      const limit = Math.max(1, Math.floor(c.organicPerDay * (c.maxShareOfFlow ?? 0.5)))
      if (countPosts(c, dayStart) >= limit) continue
    }

    if (c.nextRunAt && new Date(c.nextRunAt) > now) continue
    if (!inWindow(now, c.schedule).inside || !c.schedule.days.includes(now.getDay())) {
      planNext(c, now)
      changed = true
      continue
    }

    const account = pickAccount(c, accounts, now, reserved, usedToday)
    const variant = store.pickVariant(c)
    if (!account || !variant) {
      if (!account) store.pushActivity(c.id, `Content campaign "${c.name}" due but no eligible account.`, 'warn')
      planNext(c, new Date(now.getTime() + 10 * MINUTE_MS))
      changed = true
      continue
    }

    reserved.add(account.id)
    usedToday.add(account.id)
    c.posts.push({
      id: store.uid(), campaignId: c.id, variantId: variant.id, accountId: account.id,
      hook: variant.hook, caption: variant.caption,
      slotAt: now.toISOString(), status: 'ready', doneAt: null,
      metric: { views: 0, likes: 0, comments: 0 },
    })
    variant.usedCount += 1
    const asset = c.assets.find(a => a.id === variant.assetId)
    if (asset) asset.usedCount += 1
    account.lastPostedAt = now.toISOString()
    store.pushActivity(c.id, `Content ready: "${variant.hook}" for ${account.handle}`, 'success')
    planNext(c, now)
    changed = true
  }

  if (changed) store.save()
  return changed
}

export function startContent(onChange = () => {}) {
  const tick = () => { try { if (runContentTick()) onChange() } catch (err) { console.error(err) } }
  tick()
  const handle = setInterval(tick, TICK_MS)
  return () => clearInterval(handle)
}
