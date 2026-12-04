// Scheduling engine. Runs entirely locally on a 20s tick.
//
// Every campaign carries its own schedule (days, window, gaps, caps), its own
// limits (per-mailbox daily cap, cooldown) and its own list of assigned
// mailboxes. The engine only ever creates a run when *all* rules agree, then
// re-plans that campaign's next slot at a random point inside the allowed gap.
import * as store from './store.mjs'

const TICK_MS = 20_000
const DAY_MS = 86_400_000
const MINUTE_MS = 60_000

const emit = () => {}

export function start(onChange = emit) {
  const tick = () => {
    try {
      const changed = runTick()
      if (changed) onChange()
    } catch (err) {
      console.error('scheduler tick failed:', err)
    }
  }
  tick()
  const handle = setInterval(tick, TICK_MS)
  return () => clearInterval(handle)
}

const text0 = (t) => t.text

const toMinutes = (hhmm) => {
  const [h, m] = String(hhmm || '00:00').split(':').map(Number)
  return (h || 0) * 60 + (m || 0)
}

function inWindow(date, schedule) {
  const now = date.getHours() * 60 + date.getMinutes()
  let start = toMinutes(schedule.windowStart)
  let end = toMinutes(schedule.windowEnd)
  if (end <= start) end += 24 * 60 // overnight window
  const adjusted = now < start && end > 24 * 60 ? now + 24 * 60 : now
  return { inside: adjusted >= start && adjusted <= end, start, end, now }
}

function nextInWindow(from, schedule) {
  const start = toMinutes(schedule.windowStart)
  const endRaw = toMinutes(schedule.windowEnd)
  const end = endRaw <= start ? endRaw + 24 * 60 : endRaw
  const cursor = new Date(from)
  for (let dayOffset = 0; dayOffset < 21; dayOffset++) {
    cursor.setDate(cursor.getDate() + dayOffset)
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

const isActiveNow = (c, now) => {
  if (!c.active || c.paused) return false
  if (c.startDate && new Date(c.startDate + 'T00:00:00') > now) return false
  if (c.endDate && new Date(c.endDate + 'T23:59:59') < now) return false
  return true
}

const countRuns = (c, since) => c.runs.filter(r => r.status !== 'cancelled' && new Date(r.slotAt) >= since).length

function mailboxEligible(mailbox, c, now, reserved, usedToday) {
  if (!mailbox || mailbox.status === 'disabled' || mailbox.status === 'error') return false
  if (usedToday.has(mailbox.id)) return false
  // Warm-up gate: never burn a cold account on a client review.
  const settings = store.getState().settings
  if (settings.requireWarmAccount) {
    const w = mailbox.warmth || {}
    if (!w.profileBuiltAt || !w.signedUpAt || !w.firstVisitAt || !w.verifiedAt) return false
    const ageDays = (now - new Date(w.profileBuiltAt)) / DAY_MS
    // Google filters a review from an account it has no history for, so it needs
    // longer than Trustpilot does — a name, a photo and prior Maps reviews.
    const needDays = c?.platform === 'Google'
      ? Math.max(settings.minAccountAgeDays, 42)
      : settings.minAccountAgeDays
    if (ageDays < needDays) return false
    if ((w.seedReviews || 0) < (settings.seedBeforeFirstReview || 0)) return false
    const proxy = store.getState().proxies.find(p => p.id === mailbox.proxyId)
    if (!proxy) return false
    // First contact must come from a residential/mobile exit, never datacenter.
    if (!proxy.exitIp || proxy.status !== 'ok') return false
    // ISP proxies sit in datacenters under ISP ASNs. Either the detector says
    // residential, or you have confirmed the range with the vendor.
    if (proxy.detected === 'datacenter' && !proxy.ispOverride) return false
    if (proxy.sticky === false || proxy.dnsOk !== true) return false
  }
  if (reserved?.has(mailbox.id)) return false
  if (!c.mailboxes.includes(mailbox.id)) return false
  // An account reviews a business once, then is spent there but free elsewhere.
  // Google is the exception: its rule is one review per *location*, so the same
  // account may legitimately review the same Google business again later, and
  // on Trustpilot it may add a second review on a new location page. Keying on
  // the campaign (not the business) keeps both honest.
  const alreadyHere = c.runs.some(r =>
    r.mailboxId === mailbox.id && r.status !== 'cancelled' && r.status !== 'skipped')
  if (alreadyHere) return false
  if (mailbox.cooldownUntil && new Date(mailbox.cooldownUntil) > now) return false
  const dayStart = new Date(now); dayStart.setHours(0, 0, 0, 0)
  const todayRuns = c.runs.filter(r => r.mailboxId === mailbox.id && r.status !== 'cancelled' && new Date(r.slotAt) >= dayStart).length
  if (todayRuns >= c.limits.maxPerMailboxPerDay) return false
  if (mailbox.lastUsedAt && (now - new Date(mailbox.lastUsedAt)) < c.limits.cooldownHours * 3600_000) return false
  return true
}

function pickMailbox(c, candidates, now, reserved, usedToday) {
  const eligible = candidates.filter(m => mailboxEligible(m, c, now, reserved, usedToday))
  if (!eligible.length) return null
  return eligible.sort((a, b) => {
    const aT = a.lastUsedAt ? new Date(a.lastUsedAt).getTime() : 0
    const bT = b.lastUsedAt ? new Date(b.lastUsedAt).getTime() : 0
    return aT - bT
  })[0]
}

function pickTemplate(c) {
  const enabled = c.templates.filter(t => t.enabled && t.text.trim())
  if (!enabled.length) return null
  const previousId = c.runs.at(-1)?.templateId
  const base = enabled.length > 1 ? enabled.filter(t => t.id !== previousId) : enabled
  const cap = store.getState().settings.maxSimilarity || 0

  // Prefer text that is least similar to everything already posted here.
  const posted = c.runs.filter(r => r.status === 'posted' || r.status === 'ready').map(r => r.text)
  const scored = base.map(t => ({
    t,
    worst: posted.length ? Math.max(...posted.map(p => store.similarity(t.text, p))) : 0,
  }))
  const fresh = scored.filter(x => x.worst <= cap)
  // Never bypass the configured cap just because every remaining template is
  // too similar: retry after fresh copy is added instead of posting a repeat.
  let pool = fresh.map(x => x.t)

  // Two reviews opening the same way is the most visible template tell.
  const openers = new Set(c.runs.map(r => store.opener(r.text)).filter(Boolean))
  const distinct = pool.filter(t => !openers.has(store.opener(t.text)))
  if (distinct.length) pool = distinct
  return pool.sort((a, b) => a.usedCount - b.usedCount)[0]
}

function planNext(c, from, onChange) {
  const schedule = c.schedule
  if (!schedule.days?.length) { c.nextRunAt = null; return }
  const base = nextInWindow(from, schedule)
  if (!base) { c.nextRunAt = null; return }
  const gap = schedule.minGapMin + Math.random() * Math.max(0, schedule.maxGapMin - schedule.minGapMin)
  let next = new Date(base.getTime() + gap * MINUTE_MS)
  const w = inWindow(next, schedule)
  if (!w.inside) {
    const rescheduled = nextInWindow(new Date(base), schedule)
    next = rescheduled || base
  }
  c.nextRunAt = next.toISOString()
  onChange?.()
}

// Rotates each tick so a campaign that loses a contested account one tick
// goes first the next one, instead of starving behind the same rival forever.
let rotation = 0

/** Retry shortly rather than treating this as the next planned slot. */
function retrySoon(c, ms) {
  c.nextRunAt = new Date(Date.now() + ms).toISOString()
}

export function runTick() {
  const state = store.getState()
  if (!state) return false
  const now = new Date()
  let changed = false
  // Mailboxes claimed earlier in this tick: two campaigns coming due together
  // must not both take the same mailbox before its cooldown is written.
  const reserved = new Set()
  const dayStart = new Date(now); dayStart.setHours(0, 0, 0, 0)
  // This pool-wide daily budget survives campaign boundaries and process
  // restarts: an account used on business A cannot also post to B today.
  const usedToday = new Set(state.campaigns.flatMap(c => c.runs)
    .filter(r => r.status !== 'cancelled' && r.status !== 'skipped' && new Date(r.slotAt) >= dayStart)
    .map(r => r.mailboxId))

  const order = state.campaigns.slice()
  if (order.length > 1) {
    rotation = (rotation + 1) % order.length
    order.push(...order.splice(0, rotation))
  }

  for (const c of order) {
    if (!isActiveNow(c, now)) {
      if (c.nextRunAt && !c.paused && !c.active) { c.nextRunAt = null; changed = true }
      continue
    }

    const candidates = c.mailboxes.length
      ? state.mailboxes.filter(m => c.mailboxes.includes(m.id))
      : []
    if (!candidates.length) continue

    // caps
    const hourStart = new Date(now.getTime() - 3600_000)
    const dayStart = new Date(now); dayStart.setHours(0, 0, 0, 0)
    const weekStart = new Date(now.getTime() - 7 * DAY_MS)
    if (countRuns(c, hourStart) >= c.schedule.hourlyCap) continue
    if (countRuns(c, dayStart) >= c.schedule.dailyCap) continue
    if (countRuns(c, weekStart) >= c.schedule.weeklyCap) continue
    // Relative guard: the trigger Trustpilot and Google both watch is velocity
    // well above the business's own normal inflow, so a fixed cap alone cannot
    // express it. If you record the profile's organic reviews per day, never let
    // our own share of the daily total exceed this fraction.
    if (c.organicPerDay > 0 && c.schedule.dailyCap > 0) {
      const limit = Math.max(1, Math.floor(c.organicPerDay * (c.maxShareOfFlow ?? 0.5)))
      if (countRuns(c, dayStart) >= limit) continue
    }

    const due = !c.nextRunAt || new Date(c.nextRunAt) <= now
    if (!due) continue

    const w = inWindow(now, c.schedule)
    if (!w.inside || !c.schedule.days.includes(now.getDay())) {
      planNext(c, now)
      changed = true
      continue
    }

    const template = pickTemplate(c)
    const mailbox = pickMailbox(c, candidates, now, reserved, usedToday)
    if (!template || !mailbox) {
      if (!template) store.pushActivity(c.id, `Campaign "${c.name}" is due but has no enabled review text.`, 'warn')
      else if (!candidates.some(m => mailboxEligible(m, c, now, reserved, usedToday))) {
        const notWarm = candidates.filter(m => !mailboxEligible(m, c, now, reserved, usedToday)).length
        store.pushActivity(c.id, `No eligible account for "${c.name}" — ${notWarm} assigned account(s) are spent here, cold, cooling, at cap or missing a proxy.`, 'warn')
      }
      // Another campaign may free an account within minutes, so retry soon
      // instead of pushing this back by a whole gap.
      retrySoon(c, 2 * MINUTE_MS)
      changed = true
      continue
    }

    const worst = c.runs.length ? Math.max(...c.runs.map(r => store.similarity(text0(template), r.text))) : 0
    const run = {
      id: store.uid(),
      campaignId: c.id,
      templateId: template.id,
      mailboxId: mailbox.id,
      title: template.title,
      text: template.text,
      rating: template.rating,
      author: template.author,
      slotAt: now.toISOString(),
      createdAt: now.toISOString(),
      status: 'ready',
      otp: null,
      doneAt: null,
      notes: '',
      confirmAt: new Date(now.getTime() + (store.getState().settings.confirmAfterDays || 5) * DAY_MS).toISOString(),
      similarity: Math.round(worst * 100) / 100,
    }
    reserved.add(mailbox.id)
    usedToday.add(mailbox.id)
    store.addRun(run)
    template.usedCount += 1
    mailbox.lastUsedAt = now.toISOString()
    if (c.limits.cooldownHours > 0) mailbox.cooldownUntil = new Date(now.getTime() + c.limits.cooldownHours * 3600_000).toISOString()
    store.pushActivity(c.id, `Ready: "${template.title || 'review'}" queued for ${mailbox.address}`, 'success', mailbox.id)
    planNext(c, now)
    changed = true
  }

  if (changed) store.save()
  return changed
}

/** Why an account is or is not usable for a campaign — for the UI and tests. */
export function explain(c, mailboxId, now = new Date()) {
  const state = store.getState()
  const m = state.mailboxes.find(x => x.id === mailboxId)
  const c2 = state.campaigns.find(x => x.id === c.id)
  if (!m || !c2) return ['not found']
  const reasons = []
  if (m.status === 'disabled' || m.status === 'error') reasons.push(`status ${m.status}`)
  const w = m.warmth || {}
  if (state.settings.requireWarmAccount) {
    if (!w.profileBuiltAt) reasons.push('no profile')
    if (!w.signedUpAt) reasons.push('no signup')
    if (!w.firstVisitAt) reasons.push('no first visit')
    if (!w.verifiedAt) reasons.push('not verified')
    if (w.profileBuiltAt && (now - new Date(w.profileBuiltAt)) / DAY_MS < state.settings.minAccountAgeDays) reasons.push('too new')
    if ((w.seedReviews || 0) < state.settings.seedBeforeFirstReview) reasons.push('not enough seeds')
    const proxy = state.proxies.find(p => p.id === m.proxyId)
    if (!proxy) reasons.push('no proxy')
    else {
      if (!proxy.exitIp || proxy.status !== 'ok') reasons.push('proxy untested')
      if (proxy.detected === 'datacenter' && !proxy.ispOverride) reasons.push('datacenter proxy')
      if (proxy.sticky === false) reasons.push('proxy rotates')
      if (proxy.dnsOk !== true) reasons.push('DNS not verified through proxy')
    }
  }
  if (c2.runs.some(r => r.mailboxId === m.id && r.status !== 'cancelled' && r.status !== 'skipped')) reasons.push('spent here')
  if (m.cooldownUntil && new Date(m.cooldownUntil) > now) reasons.push(`cooldown until ${m.cooldownUntil}`)
  const dayStart = new Date(now); dayStart.setHours(0, 0, 0, 0)
  const usedToday = c2.runs.filter(r => r.mailboxId === m.id && r.status !== 'cancelled' && new Date(r.slotAt) >= dayStart).length
  if (usedToday >= c2.limits.maxPerMailboxPerDay) reasons.push('daily cap')
  if (m.lastUsedAt && (now - new Date(m.lastUsedAt)) < c2.limits.cooldownHours * 3600_000) reasons.push('per-campaign cooldown')
  return reasons
}

export function describeNext(c) {
  if (!c.active) return 'inactive'
  if (c.paused) return 'paused'
  if (!c.nextRunAt) return 'not scheduled'
  const t = new Date(c.nextRunAt)
  if (Number.isNaN(t.getTime())) return 'not scheduled'
  const mins = Math.round((t - Date.now()) / MINUTE_MS)
  if (mins <= 0) return 'due now'
  if (mins < 60) return `in ${mins} min`
  if (mins < 60 * 48) return `in ${Math.round(mins / 60)} h`
  return t.toLocaleDateString()
}
