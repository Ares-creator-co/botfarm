import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { desktop } from '../desktop'
import type { AppInfo, AppState, Asset, Campaign, ContentAccount, ContentCampaign, Mailbox, Proxy, Settings, Template, Warmth } from '../types'

interface StoreValue {
  state: AppState | null
  info: AppInfo | null
  now: number
  ready: boolean
  refresh: () => Promise<void>
  saveSettings: (patch: Partial<Settings>) => Promise<void>
  saveMailbox: (input: Partial<Mailbox>) => Promise<Mailbox>
  deleteMailbox: (id: string) => Promise<void>
  updateMailbox: (id: string, patch: Partial<Mailbox>) => Promise<void>
  saveCampaign: (input: Partial<Campaign>) => Promise<Campaign>
  deleteCampaign: (id: string) => Promise<void>
  setCampaignFlags: (id: string, patch: Partial<Campaign>) => Promise<void>
  assignMailbox: (campaignId: string, mailboxId: string, on: boolean) => Promise<void>
  saveTemplate: (campaignId: string, input: Partial<Template>) => Promise<Template[]>
  setWarmth: (mailboxId: string, patch: Partial<Warmth>) => Promise<void>
  saveProxy: (input: Partial<Proxy>) => Promise<Proxy>
  saveContentAccount: (input: Partial<ContentAccount>) => Promise<ContentAccount>
  deleteContentAccount: (id: string) => Promise<void>
  setContentWarmth: (id: string, patch: Partial<Warmth>) => Promise<void>
  addPersonaHistory: (id: string, kind: string, detail: string) => Promise<void>
  saveContentCampaign: (input: Partial<ContentCampaign>) => Promise<ContentCampaign>
  deleteContentCampaign: (id: string) => Promise<void>
  saveAsset: (campaignId: string, input: Partial<Asset>) => Promise<Asset>
  deleteAsset: (campaignId: string, assetId: string) => Promise<void>
  generateVariants: (campaignId: string, per?: number) => Promise<number>
  importAccounts: (lines: string[], provider?: string) => Promise<{ added: number; skipped: string[] }>
  autoPairProxies: () => Promise<{ paired: number; unpaired: number; clashes: number }>
  deleteProxy: (id: string) => Promise<void>
  updateProxy: (id: string, patch: Partial<Proxy>) => Promise<void>
  deleteTemplate: (campaignId: string, templateId: string) => Promise<void>
}

const StoreCtx = createContext<StoreValue | null>(null)

export function useStore() {
  const value = useContext(StoreCtx)
  if (!value) throw new Error('useStore must be used inside StoreProvider')
  return value
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState | null>(null)
  const [info, setInfo] = useState<AppInfo | null>(null)
  const [now, setNow] = useState(0)
  const [error, setError] = useState(false)
  const ready = state !== null || error
  const loading = useRef(false)

  const refresh = useCallback(async () => {
    if (loading.current) return
    loading.current = true
    try {
      const next = await desktop.getState()
      if (next) setState(next)
    } catch {
      setError(true)
    } finally {
      loading.current = false
    }
  }, [])

  useEffect(() => {
    // Initial load is an external Electron IPC request; keep it out of the
    // synchronous effect body so it cannot trigger a cascading render.
    void Promise.resolve().then(refresh)
    desktop.info().then(i => i && setInfo(i)).catch(() => {})
    const off = desktop.onStateChanged(refresh)
    const poll = setInterval(refresh, 5000)
    const tick = setInterval(() => setNow(Date.now()), 1000)
    return () => { off(); clearInterval(poll); clearInterval(tick) }
  }, [refresh])

  const wrap = useCallback(<T,>(fn: () => Promise<T>) => fn().finally(refresh), [refresh])

  const value = useMemo<StoreValue>(() => ({
    state,
    info,
    now,
    ready,
    refresh,
    saveSettings: (patch) => wrap(() => desktop.saveSettings(patch)).then(() => {}),
    saveMailbox: (input) => wrap(() => desktop.saveMailbox(input)),
    deleteMailbox: (id) => wrap(() => desktop.deleteMailbox(id)),
    updateMailbox: (id, patch) => wrap(() => desktop.updateMailbox(id, patch)),
    saveCampaign: (input) => wrap(() => desktop.saveCampaign(input)),
    deleteCampaign: (id) => wrap(() => desktop.deleteCampaign(id)),
    setCampaignFlags: (id, patch) => wrap(() => desktop.setCampaignFlags(id, patch)),
    assignMailbox: (campaignId, mailboxId, on) => wrap(() => desktop.assignMailbox(campaignId, mailboxId, on)),
    saveTemplate: (campaignId, input) => wrap(() => desktop.saveTemplate(campaignId, input)),
    setWarmth: (mailboxId, patch) => wrap(() => desktop.setWarmth(mailboxId, patch)),
    saveProxy: (input) => wrap(() => desktop.saveProxy(input)),
    saveContentAccount: (input) => wrap(() => desktop.saveContentAccount(input)),
    deleteContentAccount: (id) => wrap(() => desktop.deleteContentAccount(id)),
    setContentWarmth: (id, patch) => wrap(() => desktop.setContentWarmth(id, patch)),
    addPersonaHistory: (id, kind, detail) => wrap(() => desktop.addPersonaHistory(id, kind, detail)),
    saveContentCampaign: (input) => wrap(() => desktop.saveContentCampaign(input)),
    deleteContentCampaign: (id) => wrap(() => desktop.deleteContentCampaign(id)),
    saveAsset: (campaignId, input) => wrap(() => desktop.saveAsset(campaignId, input)),
    deleteAsset: (campaignId, assetId) => wrap(() => desktop.deleteAsset(campaignId, assetId)),
    generateVariants: (campaignId, per) => wrap(() => desktop.generateVariants(campaignId, per)),
    importAccounts: (lines, provider) => wrap(() => desktop.importAccounts(lines, provider)),
    autoPairProxies: () => wrap(() => desktop.autoPairProxies()),
    deleteProxy: (id) => wrap(() => desktop.deleteProxy(id)),
    updateProxy: (id, patch) => wrap(() => desktop.updateProxy(id, patch)),
    deleteTemplate: (campaignId, templateId) => wrap(() => desktop.deleteTemplate(campaignId, templateId)),
  }), [state, info, now, ready, refresh, wrap])

  return <StoreCtx.Provider value={value}>{children}</StoreCtx.Provider>
}

/* ---------------------------- derived selectors --------------------------- */

export function mailboxState(m: Mailbox, now: number) {
  if (m.status === 'disabled') return { tone: 'muted', label: 'Disabled' as const }
  if (m.status === 'error') return { tone: 'bad', label: 'Error' as const }
  if (m.cooldownUntil && new Date(m.cooldownUntil).getTime() > now) return { tone: 'warn', label: 'Cooling down' as const }
  if (m.lastUsedAt && now - new Date(m.lastUsedAt).getTime() < 3600_000) return { tone: 'warn', label: 'Recently used' as const }
  return { tone: 'good', label: 'Ready' as const }
}

export function usedInLast24h(campaign: Campaign, mailboxId: string, now: number) {
  const since = now - 86_400_000
  return campaign.runs.filter(r => r.mailboxId === mailboxId && r.status !== 'cancelled' && new Date(r.slotAt).getTime() >= since).length
}
