const { contextBridge, ipcRenderer } = require('electron')

const invoke = (channel, ...args) => ipcRenderer.invoke(channel, ...args)

contextBridge.exposeInMainWorld('rm', {
  info: () => invoke('app:info'),

  getState: () => invoke('state:get'),
  saveSettings: (patch) => invoke('settings:save', patch),

  saveContentAccount: (input) => invoke('content:account-save', input),
  deleteContentAccount: (id) => invoke('content:account-delete', id),
  setContentWarmth: (id, patch) => invoke('content:account-warmth', id, patch),
  addPersonaHistory: (id, kind, detail) => invoke('content:persona-history', id, kind, detail),
  saveContentCampaign: (input) => invoke('content:campaign-save', input),
  deleteContentCampaign: (id) => invoke('content:campaign-delete', id),
  saveAsset: (campaignId, input) => invoke('content:asset-save', campaignId, input),
  deleteAsset: (campaignId, assetId) => invoke('content:asset-delete', campaignId, assetId),
  generateVariants: (campaignId, per) => invoke('content:variants-generate', campaignId, per),
  completeContentPost: (id) => invoke('content:post-complete', id),
  skipContentPost: (id) => invoke('content:post-skip', id),
  setVariantMetric: (id, v, l, c) => invoke('content:variant-metric', id, v, l, c),
  openAsset: (path) => invoke('content:open-asset', path),
  pickAsset: () => invoke('content:pick-asset'),

  testOcto: () => invoke('octo:test'),
  saveProxy: (input) => invoke('proxy:save', input),
  deleteProxy: (id) => invoke('proxy:delete', id),
  updateProxy: (id, patch) => invoke('proxy:update', id, patch),
  proxyString: (id) => invoke('proxy:string', id),
  testProxy: (id) => invoke('proxy:test', id),
  setWarmth: (mailboxId, patch) => invoke('warmth:set', mailboxId, patch),
  markGoogleSignin: (mailboxId) => invoke('mailbox:google-signin', mailboxId),
  launchBrowser: (mailboxId) => invoke('browser:launch', 'review', mailboxId),
  launchContentBrowser: (accountId) => invoke('browser:launch', 'content', accountId),
  aliasClusters: () => invoke('alias:clusters'),
  networkDiversity: () => invoke('proxy:diversity'),
  bytefulSummary: () => invoke('byteful:summary'),
  bytefulBuild: (input) => invoke('byteful:build', input),
  bytefulOwned: () => invoke('byteful:owned'),
  octoCsv: () => invoke('octo:csv'),
  octoBulkAccounts: (input) => invoke('octo:bulk-accounts', input),
  octoRoster: () => invoke('octo:roster'),
  octoAttachIds: (text) => invoke('octo:attach-ids', text),
  addSeed: (mailboxId, input) => invoke('seed:add', mailboxId, input),
  removeSeed: (mailboxId, seedId) => invoke('seed:remove', mailboxId, seedId),

  importAccounts: (lines, provider) => invoke('mailbox:import', lines, provider),
  autoPairProxies: () => invoke('mailbox:autopair'),
  saveMailbox: (input) => invoke('mailbox:save', input),
  deleteMailbox: (id) => invoke('mailbox:delete', id),
  updateMailbox: (id, patch) => invoke('mailbox:update', id, patch),

  saveCampaign: (input) => invoke('campaign:save', input),
  deleteCampaign: (id) => invoke('campaign:delete', id),
  setCampaignFlags: (id, patch) => invoke('campaign:flags', id, patch),
  assignMailbox: (campaignId, mailboxId, on) => invoke('campaign:assign', campaignId, mailboxId, on),

  saveTemplate: (campaignId, input) => invoke('template:save', campaignId, input),
  deleteTemplate: (campaignId, templateId) => invoke('template:delete', campaignId, templateId),

  fetchOtp: (mailboxId) => invoke('otp:fetch', mailboxId),
  copyOtp: (code) => invoke('otp:copy', code),

  launchRun: (runId) => invoke('run:launch', runId),
  updateRunCopy: (runId, patch) => invoke('run:update', runId, patch),
  completeRun: (runId, notes) => invoke('run:complete', runId, notes),
  skipRun: (runId, reason) => invoke('run:skip', runId, reason),
  rescheduleRun: (runId, when) => invoke('run:reschedule', runId, when),
  survivedRun: (runId) => invoke('run:survived', runId),
  droppedRun: (runId) => invoke('run:dropped', runId),
  stickRate: (campaignId) => invoke('campaign:stickrate', campaignId),
  recheckAllProxies: () => invoke('proxy:recheck-all'),

  explain: (campaignId, mailboxId) => invoke('campaign:explain', campaignId, mailboxId),
  getBatch: (n) => invoke('batch:get', n),
  copyBatch: (n) => invoke('batch:copy', n),
  clearActivity: () => invoke('activity:clear'),
  copy: (text) => invoke('clipboard:write', text),

  exportData: () => invoke('data:export'),
  importData: () => invoke('data:import'),
  backupNow: () => invoke('data:backup'),
  openDataDir: () => invoke('data:opendir'),
  openPath: (p) => invoke('data:opensub', p),
  openExternal: (url) => invoke('shell:external', url),
  openBridge: (runId, campaignId) => invoke('window:open-bridge', runId, campaignId),

  onStateChanged: (cb) => {
    const listener = () => cb()
    ipcRenderer.on('state:changed', listener)
    return () => ipcRenderer.removeListener('state:changed', listener)
  },
  onExport: (cb) => {
    const listener = () => cb()
    ipcRenderer.on('menu:export', listener)
    return () => ipcRenderer.removeListener('menu:export', listener)
  },
})
