export type Platform = 'Trustpilot' | 'Google' | 'Facebook' | 'Reddit' | 'Other'

export type ContentPlatform = 'TikTok' | 'Instagram' | 'YouTube' | 'X' | 'Facebook' | 'Reddit' | 'Other'
export type MediaKind = 'video' | 'image' | 'text'

/** A piece of source material in the content library. */
export interface Asset {
  id: string
  name: string
  kind: MediaKind
  path: string
  accountId: string | null
  caption: string
  usedCount: number
  createdAt: string
}

export interface Variant {
  id: string
  assetId: string
  hook: string
  caption: string
  usedCount: number
  metric: { views: number; likes: number; comments: number }
}

export interface ContentPost {
  id: string
  campaignId: string
  variantId: string
  accountId: string
  hook: string
  caption: string
  slotAt: string
  status: RunStatus
  doneAt: string | null
  metric: { views: number; likes: number; comments: number }
}

export interface ContentCampaign {
  id: string
  name: string
  platform: ContentPlatform
  profileUrl: string
  notes: string
  active: boolean
  paused: boolean
  schedule: {
    days: number[]
    windowStart: string
    windowEnd: string
    minGapMin: number
    maxGapMin: number
    dailyCap: number
    weeklyCap: number
    hourlyCap: number
  }
  limits: { maxPerAccountPerDay: number; cooldownHours: number }
  /** The channel's own posts per day, so our pace can be a fraction of it. */
  organicPerDay: number
  maxShareOfFlow: number
  accounts: string[]
  assets: Asset[]
  variants: Variant[]
  nextRunAt: string | null
  posts: ContentPost[]
}
export type MailboxStatus = 'active' | 'cooldown' | 'error' | 'disabled'
export type RunStatus = 'ready' | 'launched' | 'posted' | 'skipped' | 'cancelled'

export const PLATFORMS: Platform[] = ['Trustpilot', 'Google', 'Facebook', 'Reddit', 'Other']
export const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

export type ProxyKind = 'residential' | 'mobile' | 'datacenter' | 'isp'
export type ProxyStatus = 'untested' | 'ok' | 'failing'
export type WarmStage = 'new' | 'profiled' | 'signup' | 'firstvisit' | 'verified' | 'warming' | 'ready'

export interface Proxy {
  id: string
  label: string
  kind: ProxyKind
  protocol: 'http' | 'socks5'
  host: string
  port: string
  username: string
  password: string
  country: string
  status: ProxyStatus
  lastCheckedAt: string | null
  lastError: string
  detected: ProxyKind | 'unknown' | null
  exitIp: string
  exitAsn: string
  exitIsp: string
  sticky: boolean | null
  dnsOk: boolean | null
  ispOverride: boolean
  shared: boolean | null
  notes: string
  createdAt: string
}

export interface SeedReview {
  id: string
  business: string
  url: string
  at: string
  stars: number
}

export interface Warmth {
  stage: WarmStage
  profileBuiltAt: string | null
  signedUpAt: string | null
  firstVisitAt: string | null
  verifiedAt: string | null
  lastBrowsedAt: string | null
  seedReviews: number
  checklist: Record<string, boolean>
  seeds: SeedReview[]
  aliasKey: string
}

export interface Mailbox {
  id: string
  address: string
  password: string
  imapPassword: string
  recoveryEmail: string
  /** 2FA backup codes — the only way into the account without a phone. */
  backupCodes: string[]
  /** Last real web sign-in to Google — resets the 2-year inactivity clock. */
  lastGoogleSigninAt: string | null
  status: MailboxStatus
  lastUsedAt: string | null
  cooldownUntil: string | null
  lastError: string
  notes: string
  provider: string
  createdAt: string
  proxyId: string | null
  browserTool: string
  profileName: string
  profilePath: string
  profileId: string
  launchCmd: string
  warmth: Warmth
  risk: number
  deletedCount: number
}

export interface Template {
  id: string
  title: string
  text: string
  rating: number
  author: string
  enabled: boolean
  usedCount: number
  incentive?: boolean
}

export interface Run {
  id: string
  campaignId: string
  templateId: string
  mailboxId: string
  title: string
  text: string
  rating: number
  author: string
  slotAt: string
  createdAt: string
  launchedAt?: string
  doneAt: string | null
  status: RunStatus
  notes: string
  confirmAt: string | null
  similarity: number
  /** What the survival re-check found, once it has been done. */
  survival?: 'live' | 'dropped' | null
  survivalCheckedAt?: string | null
}

/** Own profile, or a competitor's being pushed down. */
export type CampaignKind = 'own' | 'competitor'

export interface Campaign {
  kind: CampaignKind
  id: string
  name: string
  platform: Platform
  businessName: string
  targetUrl: string
  notes: string
  active: boolean
  paused: boolean
  startDate: string
  endDate: string
  schedule: {
    days: number[]
    windowStart: string
    windowEnd: string
    minGapMin: number
    maxGapMin: number
    dailyCap: number
    weeklyCap: number
    hourlyCap: number
  }
  limits: { maxPerMailboxPerDay: number; cooldownHours: number }
  /** The profile's own reviews per day, so our pace can be a fraction of it. */
  organicPerDay: number
  /** Most of the daily review flow our own reviews may account for, 0..1. */
  maxShareOfFlow: number
  /** Target profile stats, for the impact arithmetic. */
  reviewCount: number
  trustScore: number
  /** Share of recent reviews labelled Verified/Invited, 0..1. */
  labelledShare: number
  mailboxes: string[]
  templates: Template[]
  nextRunAt: string | null
  runs: Run[]
}

export interface BatchItem {
  runId: string
  campaign: string
  targetUrl: string
  title: string
  text: string
  rating: number
}

export interface BatchGroup {
  mailboxId: string
  address: string
  proxy: string
  proxyString: string
  items: BatchItem[]
}

export interface ActivityEntry {
  id: string
  at: string
  campaignId: string | null
  mailboxId: string | null
  level: 'info' | 'success' | 'warn' | 'error'
  message: string
}

export interface OtpEntry {
  id: string
  at: number
  mailboxId: string
  code: string
  source: string
}

export interface Settings {
  runAtLogin: boolean
  startMinimized: boolean
  closeToTray: boolean
  notifyOnReady: boolean
  defaultDailyCap: number
  defaultCooldownHours: number
  quiet: boolean
  automationMode: 'bridge' | 'playwright' | 'manual'
  requireWarmAccount: boolean
  minAccountAgeDays: number
  maxSimilarity: number
  confirmAfterDays: number
  seedBeforeFirstReview: number
  octoToken: string
  bytefulPublicKey: string
  bytefulPrivateKey: string
}

export type ContentAccountStatus = 'new' | 'warm' | 'ready' | 'resting' | 'banned'

export interface Persona {
  displayName: string
  bio: string
  avatar: string
  location: string
  timezone: string
  age: number | null
  niche: string
  history: { id: string; kind: string; detail: string; at: string }[]
}

/** A social identity — separate from a review mailbox. */
export interface ContentAccount {
  id: string
  handle: string
  platform: ContentPlatform
  proxyId: string | null
  browserTool: string
  profilePath: string
  profileId: string
  launchCmd: string
  status: ContentAccountStatus
  followers: number
  lastPostedAt: string | null
  notes: string
  createdAt: string
  warmth: Warmth
  persona: Persona
  risk: number
}

export interface AppState {
  settings: Settings
  proxies: Proxy[]
  contentAccounts: ContentAccount[]
  contentCampaigns: ContentCampaign[]
  mailboxes: Mailbox[]
  campaigns: Campaign[]
  activity: ActivityEntry[]
  otp: OtpEntry[]
  queue: Run[]
}

export interface AppInfo {
  version: string
  paths: { dir: string; file: string; backups: string }
  bridge: boolean
  loginItem: boolean
  platform: string
}
