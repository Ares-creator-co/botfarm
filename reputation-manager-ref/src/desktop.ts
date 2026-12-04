import type { AppInfo, AppState, Settings } from './types'
import type { Asset, BatchGroup, Campaign, ContentAccount, ContentCampaign, Mailbox, Proxy, Run, Template, Warmth } from './types'

export interface DesktopApi {
  info(): Promise<AppInfo>
  getState(): Promise<AppState>
  saveSettings(patch: Partial<Settings>): Promise<Settings>
  saveContentAccount(input: Partial<ContentAccount>): Promise<ContentAccount>
  deleteContentAccount(id: string): Promise<void>
  setContentWarmth(id: string, patch: Partial<Warmth>): Promise<void>
  addPersonaHistory(id: string, kind: string, detail: string): Promise<void>
  saveContentCampaign(input: Partial<ContentCampaign>): Promise<ContentCampaign>
  deleteContentCampaign(id: string): Promise<void>
  saveAsset(campaignId: string, input: Partial<Asset>): Promise<Asset>
  deleteAsset(campaignId: string, assetId: string): Promise<void>
  generateVariants(campaignId: string, per?: number): Promise<number>
  completeContentPost(id: string): Promise<void>
  skipContentPost(id: string): Promise<void>
  setVariantMetric(id: string, views: number, likes: number, comments: number): Promise<void>
  openAsset(path: string): Promise<void>
  pickAsset(): Promise<string[]>

  testOcto(): Promise<{ ok: boolean; detail: string }>
  saveProxy(input: Partial<Proxy>): Promise<Proxy>
  deleteProxy(id: string): Promise<void>
  updateProxy(id: string, patch: Partial<Proxy>): Promise<void>
  proxyString(id: string): Promise<string>
  testProxy(id: string): Promise<{ ok: boolean; ip: string; status: number; ms: number; error?: string }>
  setWarmth(mailboxId: string, patch: Partial<Warmth> & { checklist?: Record<string, boolean> }): Promise<void>
  markGoogleSignin(mailboxId: string): Promise<{ ok: boolean; at?: string }>
  launchBrowser(mailboxId: string): Promise<{ launched: boolean }>
  launchContentBrowser(accountId: string): Promise<{ launched: boolean }>
  aliasClusters(): Promise<{ key: string; addresses: string[] }[]>
  octoCsv(): Promise<{ saved: string | null; count: number }>
  octoBulkAccounts(input: { provider?: string; start?: number }): Promise<{ created: number }>
  octoRoster(): Promise<{ saved: string | null; count: number }>
  octoAttachIds(text: string): Promise<{ attached: number; missing: string[] }>
  bytefulSummary(): Promise<{ ok: boolean; gb?: number; left?: number; total?: number; used?: number; users?: string[]; error?: string }>
  bytefulBuild(input: { count: number; country?: string; ttl?: string; proxyUserId?: string }): Promise<{ added: number }>
  bytefulOwned(): Promise<{ added: number; found: number }>
  networkDiversity(): Promise<{ total: number; asns: { asn: string; count: number }[]; subnets: number; worstSubnet: { subnet: string; count: number } | null; tight: boolean }>
  addSeed(mailboxId: string, input: { business: string; url: string; stars: number }): Promise<void>
  removeSeed(mailboxId: string, seedId: string): Promise<void>
  importAccounts(lines: string[], provider?: string): Promise<{ added: number; skipped: string[] }>
  autoPairProxies(): Promise<{ paired: number; unpaired: number; clashes: number }>
  saveMailbox(input: Partial<Mailbox>): Promise<Mailbox>
  deleteMailbox(id: string): Promise<void>
  updateMailbox(id: string, patch: Partial<Mailbox>): Promise<void>
  saveCampaign(input: Partial<Campaign>): Promise<Campaign>
  deleteCampaign(id: string): Promise<void>
  setCampaignFlags(id: string, patch: Partial<Campaign>): Promise<void>
  assignMailbox(campaignId: string, mailboxId: string, on: boolean): Promise<void>
  saveTemplate(campaignId: string, input: Partial<Template>): Promise<Template[]>
  deleteTemplate(campaignId: string, templateId: string): Promise<void>
  fetchOtp(mailboxId: string): Promise<string | null>
  copyOtp(code: string): Promise<void>
  launchRun(runId: string): Promise<{ launched?: boolean; run?: Run; campaign?: Campaign; mailbox?: Mailbox }>
  updateRunCopy(runId: string, patch: { title: string; text: string }): Promise<void>
  completeRun(runId: string, notes?: string): Promise<unknown>
  skipRun(runId: string, reason?: string): Promise<void>
  rescheduleRun(runId: string, when: string): Promise<void>
  survivedRun(runId: string): Promise<void>
  droppedRun(runId: string): Promise<void>
  stickRate(campaignId: string): Promise<{ checked: number; live: number; rate: number } | null>
  recheckAllProxies(): Promise<{ tested: number; ok: number }>
  explain(campaignId: string, mailboxId: string): Promise<string[]>
  getBatch(n?: number): Promise<BatchGroup[]>
  copyBatch(n?: number): Promise<string>
  clearActivity(): Promise<void>
  copy(text: string): Promise<void>
  exportData(): Promise<string | null>
  importData(): Promise<boolean | null>
  backupNow(): Promise<string | null>
  openDataDir(): Promise<void>
  openPath(path: string): Promise<void>
  openExternal(url: string): Promise<void>
  openBridge(runId: string, campaignId?: string): Promise<void>
  onStateChanged(cb: () => void): () => void
  onExport(cb: () => void): () => void
}

declare global {
  interface Window { rm?: DesktopApi }
}

export const desktop: DesktopApi = window.rm ?? new Proxy({} as DesktopApi, {
  get(_t, prop: string) {
    return () => {
      if (prop.startsWith('on')) return () => {}
      return Promise.resolve(undefined)
    }
  },
})
