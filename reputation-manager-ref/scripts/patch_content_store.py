import pathlib

p = pathlib.Path('electron/store.mjs')
s = p.read_text(encoding='utf8')

BLOCK = r'''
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
      followers: input.followers !== undefined ? Number(input.followers) : existing.followers,
      notes: input.notes ?? existing.notes,
      status: input.status ?? existing.status,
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
    status: 'new',
    followers: Number(input.followers) || 0,
    lastPostedAt: null,
    notes: input.notes || '',
    createdAt: new Date().toISOString(),
    risk: 0,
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
    c.posts = c.posts.filter(p => p.accountId !== id)
  }
  if (a) pushActivity(null, `Content account ${a.handle} removed`, 'warn')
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

'''

anchor = 'export function deleteMailbox(id) {'
s = s.replace(anchor, BLOCK.lstrip('\n') + anchor, 1)
p.write_text(s, encoding='utf8')
print('patched')
