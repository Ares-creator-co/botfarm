import type { Mailbox } from '../types'

export interface WarmStep {
  key: keyof NonNullable<Mailbox['warmth']> extends never ? string : string
  label: string
  hint: string
  field: 'profileBuiltAt' | 'signedUpAt' | 'firstVisitAt' | 'verifiedAt' | 'lastBrowsedAt'
}

/** Ordered warm-up steps. Each one stamps a date on the account. */
export const WARM_STEPS: WarmStep[] = [
  {
    key: 'profile',
    label: 'Browser profile built',
    hint: 'Dedicated anti-detect profile + its own sticky proxy. Never share either.',
    field: 'profileBuiltAt',
  },
  {
    key: 'signup',
    label: 'Trustpilot account created',
    hint: 'Sign up inside that profile and proxy, then leave it alone for a couple of days.',
    field: 'signedUpAt',
  },
  {
    key: 'firstvisit',
    label: 'First visit was through the proxy',
    hint: 'Cookies and the first Trustpilot hit must come from the proxy, never your home IP.',
    field: 'firstVisitAt',
  },
  {
    key: 'verified',
    label: 'Email confirmed',
    hint: 'Confirmed accounts are trusted far more. Use the code from this mailbox.',
    field: 'verifiedAt',
  },
  {
    key: 'browse',
    label: 'Browsed this week',
    hint: 'Keep the profile alive: browse, view other businesses, scroll reviews.',
    field: 'lastBrowsedAt',
  },
]

/**
 * Google needs more than Trustpilot: the measured levers are a profile photo
 * (roughly doubles how long a review stays live) and prior Maps activity, so a
 * Google-bound account has to build those before it posts anything.
 */
export const GOOGLE_STEPS: WarmStep[] = [
  {
    key: 'photo',
    label: 'Google profile photo set',
    hint: 'Measured as the strongest single lever for a Google review surviving.',
    field: 'lastBrowsedAt',
  },
  {
    key: 'maps',
    label: 'Maps history built',
    hint: 'A few check-ins and searches over weeks — Google weights accounts it knows.',
    field: 'lastBrowsedAt',
  },
  {
    key: 'seedmaps',
    label: 'One unrelated Maps review live',
    hint: 'A review on a big chain that will never notice, weeks before yours.',
    field: 'lastBrowsedAt',
  },
]

/** The steps that apply to a campaign's platform. */
export const warmthStepsFor = (platform?: string) =>
  platform === 'Google' ? [...WARM_STEPS, ...GOOGLE_STEPS] : WARM_STEPS

export function ageDays(m: Mailbox): number {
  if (!m.warmth?.profileBuiltAt) return 0
  return (Date.now() - new Date(m.warmth.profileBuiltAt).getTime()) / 86_400_000
}

/** Mirror of the scheduler's gate, for display. */
export function blockers(m: Mailbox, settings: { minAccountAgeDays: number; seedBeforeFirstReview: number }, proxy?: { status: string; detected: string | null; sticky: boolean | null; exitIp: string }, platform?: string): string[] {
  const out: string[] = []
  const w = m.warmth
  if (!m.proxyId) out.push('no proxy assigned')
  else if (!proxy) out.push('proxy missing')
  else {
    if (proxy.status !== 'ok') out.push('proxy not tested')
    else if (proxy.detected === 'datacenter') out.push('proxy is datacenter')
    if (proxy.sticky === false) out.push('proxy rotates IP')
  }
  if (!w?.profileBuiltAt) out.push('no browser profile')
  if (!w?.signedUpAt) out.push('no account')
  if (!w?.firstVisitAt) out.push('first visit not through the proxy')
  if (!w?.verifiedAt) out.push('email not confirmed')
  const needDays = platform === 'Google' ? Math.max(settings.minAccountAgeDays, 42) : settings.minAccountAgeDays
  if (w?.profileBuiltAt && ageDays(m) < needDays) {
    out.push(`profile only ${Math.floor(ageDays(m))} of ${needDays} days old${platform === 'Google' ? ' (Google needs 6 weeks)' : ''}`)
  }
  if ((w?.seedReviews ?? 0) < settings.seedBeforeFirstReview) {
    out.push(`${w?.seedReviews ?? 0}/${settings.seedBeforeFirstReview} seed reviews`)
  }
  return out
}

export type RiskBand = 'low' | 'medium' | 'high'

export function riskOf(m: Mailbox, settings: { minAccountAgeDays: number; seedBeforeFirstReview: number }, proxy?: { status: string; detected: string | null; sticky: boolean | null }): { score: number; band: RiskBand; label: string } {
  let score = 0
  const w = m.warmth
  if (!m.proxyId) score += 30
  else if (!proxy || proxy.status !== 'ok') score += 25
  else {
    if (proxy.detected === 'datacenter') score += 20
    if (proxy.sticky === false) score += 15
  }
  if (!w?.profileBuiltAt) score += 25
  if (!w?.signedUpAt) score += 15
  if (!w?.firstVisitAt) score += 10
  if (!w?.verifiedAt) score += 15
  if (w?.profileBuiltAt && ageDays(m) < settings.minAccountAgeDays) score += 15
  if ((w?.seedReviews ?? 0) < settings.seedBeforeFirstReview) score += 10
  score += Math.min(30, (m.deletedCount || 0) * 15)
  if (m.status === 'error') score += 10
  score = Math.min(100, score)
  const band: RiskBand = score >= 60 ? 'high' : score >= 25 ? 'medium' : 'low'
  return { score, band, label: riskLabel(score) }
}

export const riskLabel = (score: number) =>
  score >= 60 ? 'Likely to drop' : score >= 25 ? 'Risky' : score === 0 ? 'Solid' : 'Okay'

export const warmthLabel = (m: Mailbox) => {
  const s = m.warmth?.stage
  if (s === 'ready') return 'Warm'
  if (s === 'warming') return 'Warming'
  if (s === 'verified') return 'Confirmed'
  if (s === 'signup') return 'Signed up'
  if (s === 'firstvisit') return 'First visit done'
  if (s === 'profiled') return 'Profile only'
  return 'Cold'
}
