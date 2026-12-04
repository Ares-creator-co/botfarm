import { useEffect, useMemo, useState } from 'react'
import { desktop } from '../desktop'
import {
  Button, Card, ConfirmDialog, EmptyState, Field, Icon, IconButton, Modal, PageHeader, Pill, Select, TextArea, TextInput, useToast,
} from '../components/ui'
import { mailboxState, useStore } from '../lib/store'
import { blockers, riskOf, WARM_STEPS, warmthLabel } from '../lib/warmth'
import { dateTime, isEmail, relative } from '../lib/format'
import type { Mailbox } from '../types'

const blank = {
  address: '', password: '', imapPassword: '', notes: '',
  proxyId: '', browserTool: '', profileName: '', profilePath: '', profileId: '', launchCmd: '',
}

export function Mailboxes() {
  const { state, now, refresh, saveMailbox, deleteMailbox, updateMailbox, setWarmth, importAccounts, autoPairProxies } = useStore()
  const [form, setForm] = useState(blank)
  const [editing, setEditing] = useState<Mailbox | null>(null)
  const [open, setOpen] = useState(false)
  const [removing, setRemoving] = useState<Mailbox | null>(null)
  const [query, setQuery] = useState('')
  const [busyOtp, setBusyOtp] = useState<string | null>(null)
  const [otpResults, setOtpResults] = useState<Record<string, string | null>>({})
  const [error, setError] = useState('')
  const [bulk, setBulk] = useState(false)
  const [bulkText, setBulkText] = useState('')
  const [provider, setProvider] = useState('mail.com')
  const [roster, setRoster] = useState('')
  const toast = useToast()
  const [aliasKey, setAliasKey] = useState('')
  const [clusters, setClusters] = useState<{ key: string; addresses: string[] }[]>([])

  useEffect(() => { desktop.aliasClusters().then(setClusters).catch(() => {}) }, [state?.mailboxes.length])

  const campaignUsage = useMemo(() => {
    const map = new Map<string, string[]>()
    for (const c of state?.campaigns ?? []) for (const id of c.mailboxes) map.set(id, [...(map.get(id) ?? []), c.name])
    return map
  }, [state?.campaigns])

  const recentOtp = useMemo(() => {
    const map = new Map<string, string>()
    for (const o of state?.otp ?? []) map.set(o.mailboxId, o.code)
    return map
  }, [state?.otp])

  if (!state) return null

  const visible = state.mailboxes.filter(m =>
    (m.address + m.notes).toLowerCase().includes(query.toLowerCase()))

  const openNew = () => { setEditing(null); setForm(blank); setError(''); setAliasKey(''); setOpen(true) }
  const openEdit = (m: Mailbox) => {
    setEditing(m)
    setForm({
      address: m.address, password: m.password, imapPassword: m.imapPassword, notes: m.notes,
      proxyId: m.proxyId ?? '', browserTool: m.browserTool, profileName: m.profileName, profilePath: m.profilePath,
      profileId: m.profileId, launchCmd: m.launchCmd,
    })
    setAliasKey(m.warmth.aliasKey || '')
    setError('')
    setOpen(true)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isEmail(form.address)) { setError('Enter a valid email address, e.g. name@mail.com'); return }
    const saved = await saveMailbox({ ...form, id: editing?.id })
    if (aliasKey.trim()) await setWarmth(saved.id, { aliasKey: aliasKey.trim() })
    setOpen(false)
  }

  const fetchOtp = async (m: Mailbox) => {
    setBusyOtp(m.id)
    try {
      const code = await desktop.fetchOtp(m.id)
      setOtpResults(r => ({ ...r, [m.id]: code }))
      await updateMailbox(m.id, { lastError: code ? '' : 'No verification mail found', status: code ? 'active' : 'error' })
    } catch (err) {
      setOtpResults(r => ({ ...r, [m.id]: null }))
      await updateMailbox(m.id, { lastError: (err as Error).message, status: 'error' })
    } finally {
      setBusyOtp(null)
    }
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Trustpilot verification"
        title="Mail.com accounts"
        subtitle="Trustpilot sends its codes to these inboxes. Add an app password per account so codes can be read automatically."
        actions={<>
          <Button variant="soft" icon="upload" onClick={() => setBulk(true)}>Bulk add</Button>
          <Button variant="primary" icon="plus" onClick={openNew}>Add account</Button>
        </>}
      />

      {clusters.length > 0 && (
        <Card className="pad note-card warn-note">
          <Icon name="users" size={18} />
          <div>
            <h3>{clusters.length} alias cluster{clusters.length === 1 ? '' : 's'} detected</h3>
            <p>
              These share one mail.com login. Trustpilot can link them, so treat each cluster as related:
              {' '}{clusters.map(c => `${c.key} (${c.addresses.length})`).join(', ')}.
            </p>
          </div>
        </Card>
      )}

      <div className="farm-strip">
        <div><strong>{state.mailboxes.length}</strong><span>accounts</span></div>
        <div><strong>{state.mailboxes.filter(m => m.warmth.stage === 'ready').length}</strong><span>warm</span></div>
        <div><strong>{state.proxies.filter(p => p.status === 'ok').length}</strong><span>proxies passing</span></div>
        <div className={state.mailboxes.filter(m => !m.proxyId).length ? 'warn' : ''}>
          <strong>{state.mailboxes.filter(m => !m.proxyId).length}</strong><span>unpaired</span>
        </div>
        <Button size="sm" variant="soft" icon="link" onClick={async () => {
          const r = await autoPairProxies()
          const notes = []
          if (r.unpaired) notes.push(`${r.unpaired} account(s) still need a proxy — add more passing ones.`)
          if (r.clashes) notes.push(`${r.clashes} proxy is shared by two accounts; add more IPs.`)
          setError(notes.join(' '))
        }}>Auto-pair proxies</Button>
      </div>

      <Card className="pad note-card">
        <Icon name="shield" size={18} />
        <div>
          <h3>How codes work</h3>
          <p>
            Press <em>Fetch code</em> while a Trustpilot verification page is open and the newest 4–8 digit code is copied
            to your clipboard and saved in the OTP history. Accounts rotate automatically according to each campaign's
            cooldown rules.
          </p>
        </div>
      </Card>

      <div className="toolbar">
        <div className="search">
          <Icon name="search" size={16} />
          <input placeholder="Search accounts…" value={query} onChange={e => setQuery(e.target.value)} />
        </div>
        <span className="toolbar-count">{visible.length} of {state.mailboxes.length}</span>
      </div>

      {visible.length === 0 && (
        <EmptyState
          icon="mail"
          title={state.mailboxes.length ? 'No matches' : 'No accounts yet'}
          body={state.mailboxes.length ? 'Try a different search.' : 'Add the mail.com addresses you registered with Trustpilot.'}
          action={!state.mailboxes.length ? <Button variant="primary" icon="plus" onClick={openNew}>Add account</Button> : undefined}
        />
      )}

      <div className="mailbox-grid">
        {visible.map(m => {
          const st = mailboxState(m, now)
          const used = campaignUsage.get(m.id) ?? []
          const otp = otpResults[m.id] ?? recentOtp.get(m.id)
          return (
            <Card className="mailbox" key={m.id}>
              <div className="mailbox-head">
                <span className="avatar">{(m.address[0] ?? '?').toUpperCase()}</span>
                <div className="mailbox-id">
                  <strong>{m.address.split('@')[0]}</strong>
                  <small>@{m.address.split('@')[1]}</small>
                </div>
                <Pill tone={st.tone} dot>{st.label}</Pill>
              </div>

              <dl className="mailbox-facts">
                <div><dt>Last used</dt><dd>{m.lastUsedAt ? relative(m.lastUsedAt, now) : 'never'}</dd></div>
                <div><dt>Cooldown until</dt><dd>{m.cooldownUntil && new Date(m.cooldownUntil).getTime() > now ? dateTime(m.cooldownUntil) : '—'}</dd></div>
                <div><dt>Assigned</dt><dd>{used.length ? used.join(', ') : 'unassigned'}</dd></div>
              </dl>

              {(() => {
                const reviewed = state.campaigns
                  .filter(c => c.runs.some(r => r.mailboxId === m.id && r.status !== 'cancelled' && r.status !== 'skipped'))
                  .map(c => c.name.split(' — ')[0])
                return reviewed.length > 0 ? (
                  <p className="spent-line">Has reviewed: {reviewed.join(', ')} — spent there</p>
                ) : null
              })()}

              {(() => {
                const proxyFor = state.proxies.find(p => p.id === m.proxyId)
                const risk = riskOf(m, state.settings, proxyFor)
                const proxy = proxyFor
                const blocking = blockers(m, state.settings, state.proxies.find(p => p.id === m.proxyId))
                return (
                  <>
                    <div className="identity-row">
                      <Pill tone={risk.band === 'high' ? 'bad' : risk.band === 'medium' ? 'warn' : 'good'}>
                        {warmthLabel(m)} · {risk.label}
                      </Pill>
                      <span className="muted-line">{proxy ? proxy.label : 'no proxy'}</span>
                      {m.browserTool && <span className="muted-line">{m.browserTool}</span>}
                    </div>
                    <div className="warmth-list">
                      {WARM_STEPS.map(step => {
                        const at = m.warmth[step.field]
                        return (
                          <button
                            key={step.key}
                            className={`warm-step ${at ? 'on' : ''}`}
                            title={step.hint}
                            onClick={() => setWarmth(m.id, { [step.field]: at ? null : new Date().toISOString() })}
                          >
                            <span className="tick">{at ? '✓' : ''}</span>
                            <span>
                              {step.label}
                              {at && <small>{new Date(at).toLocaleDateString()}</small>}
                            </span>
                          </button>
                        )
                      })}
                    </div>
                    <div className="seed-row">
                      <span className="muted-line">
                        Seeds {m.warmth.seeds.length}/{state.settings.seedBeforeFirstReview}
                      </span>
                      {m.deletedCount > 0 && <Pill tone="bad">{m.deletedCount} dropped</Pill>}
                      <Button
                        size="sm"
                        variant="ghost"
                        icon="plus"
                        onClick={async () => {
                          const business = window.prompt('Which business did this account review?')
                          if (!business) return
                          await desktop.addSeed(m.id, { business, url: '', stars: 5 })
                          refresh()
                        }}
                      >
                        Seed
                      </Button>
                    </div>
                    {m.warmth.seeds.length > 0 && (
                      <div className="seed-chips">
                        {m.warmth.seeds.map(sd => (
                          <button key={sd.id} className="seed-chip" title="Remove" onClick={async () => { await desktop.removeSeed(m.id, sd.id); refresh() }}>
                            {sd.business} <span>×</span>
                          </button>
                        ))}
                      </div>
                    )}
                    {blocking.length > 0 && (
                      <p className="blocker-line">Blocked from posts: {blocking.join(', ')}</p>
                    )}
                  </>
                )
              })()}

              {m.notes && <p className="mailbox-notes">{m.notes}</p>}
              {m.lastError && <p className="inline-error">{m.lastError}</p>}

              <div className="otp-strip">
                {otp
                  ? <><code className="otp-code">{otp}</code><Button size="sm" variant="soft" icon="copy" onClick={() => desktop.copyOtp(otp)}>Copy</Button></>
                  : <span className="muted-line">No code captured</span>}
              </div>

              <div className="mailbox-actions">
                <Button size="sm" variant="soft" icon="bolt" onClick={() => desktop.launchBrowser(m.id)}>
                  Open profile
                </Button>
                <Button size="sm" variant="soft" icon="key" disabled={busyOtp === m.id}
                  onClick={() => fetchOtp(m)}>
                  {busyOtp === m.id ? 'Checking…' : 'Fetch code'}
                </Button>
                <Button size="sm" variant="ghost" icon="check" title="Record a real Google sign-in — IMAP alone does not reset the 2-year inactivity clock"
                  onClick={async () => {
                    await desktop.markGoogleSignin(m.id)
                    toast('Google sign-in recorded', 'success')
                  }}>
                  Signed in
                </Button>
                {m.backupCodes?.length > 0 && (
                  <Button size="sm" variant="ghost" icon="copy" title="2FA backup codes — the only way in without a phone"
                    onClick={async () => {
                      await desktop.copy(m.backupCodes.join('\n'))
                      toast(`${m.backupCodes.length} backup codes copied`, 'success')
                    }}>
                    Codes
                  </Button>
                )}
                <IconButton icon="edit" label="Edit" onClick={() => openEdit(m)} />
                <IconButton icon="trash" label="Delete" onClick={() => setRemoving(m)} />
              </div>

              <div className="mailbox-status">
                <Select
                  value={m.status}
                  onChange={e => updateMailbox(m.id, { status: e.target.value as Mailbox['status'] })}
                  aria-label="Account status"
                >
                  <option value="active">Active</option>
                  <option value="cooldown">Cooling down</option>
                  <option value="error">Needs attention</option>
                  <option value="disabled">Disabled</option>
                </Select>
                <button className="link-btn" onClick={() => updateMailbox(m.id, { cooldownUntil: null, lastError: '' })}>
                  Clear cooldown
                </button>
              </div>
            </Card>
          )
        })}
      </div>

      <Modal
        open={bulk}
        title="Bulk add accounts"
        subtitle="address:password:imapPassword — one per line. Duplicates and bad lines are skipped."
        onClose={() => setBulk(false)}
        wide
        footer={<>
          <Button onClick={() => setBulk(false)}>Cancel</Button>
          <Button variant="primary" onClick={async () => {
            const r = await importAccounts(bulkText.split(/\r?\n/), provider)
            setBulkText('')
            setBulk(false)
            setError(r.skipped.length ? `Added ${r.added}. Skipped: ${r.skipped.slice(0, 3).join(', ')}${r.skipped.length > 3 ? '…' : ''}` : '')
          }}>Import</Button>
        </>}
      >
        <div className="form-grid">
          <Field label="Provider">
            <Select value={provider} onChange={e => setProvider(e.target.value)}>
              <option value="mail.com">mail.com</option>
              <option value="gmail">Gmail</option>
              <option value="outlook">Outlook</option>
              <option value="other">Other</option>
            </Select>
          </Field>
        </div>
        <Field label="Accounts" hint="Everything lands cold — warm each one before use">
          <TextArea rows={10} value={bulkText} onChange={e => setBulkText(e.target.value)} placeholder={'rev001@mail.com:Passw0rd1:apppass1\nrev002@mail.com:Passw0rd2:apppass2'} />
        </Field>

        <h3 className="section-title spaced">Octo bulk profiles</h3>
        <p className="hint-block">
          Makes one account per untested-passing proxy, named to match the CSV so nothing has to be typed twice.
          Octo's local API cannot create profiles — only start them — so the import file does the creation and the
          roster brings the ids back.
        </p>
        <div className="btn-row">
          <Button variant="soft" icon="plus" onClick={async () => {
            const r = await desktop.octoBulkAccounts({ provider })
            toast(`Created ${r.created} account(s) paired to proxies`, r.created ? 'success' : 'warn')
          }}>1. Create accounts for free proxies</Button>
          <Button variant="soft" icon="download" onClick={async () => {
            const r = await desktop.octoCsv()
            if (!r.count) { toast('No passing proxies to export yet', 'warn'); return }
            if (r.saved) toast(`Wrote ${r.count} profile rows`, 'success')
          }}>2. Save Octo import file</Button>
          <Button variant="soft" icon="download" onClick={async () => {
            const r = await desktop.octoRoster()
            if (!r.count) { toast('No accounts awaiting a profile id', 'warn'); return }
            if (r.saved) toast(`Wrote ${r.count} profile name(s) to ${r.saved}`, 'success')
          }}>3. Save roster</Button>
        </div>
        <Field label="Paste profile names and ids back" hint="name,id — comma, tab or space separated. Two columns pasted from a spreadsheet work.">
          <TextArea rows={4} value={roster} onChange={e => setRoster(e.target.value)} placeholder={'monster-001,6f1c…\nmonster-002,9ab3…'} />
        </Field>
        <Button variant="soft" icon="check" block onClick={async () => {
          const r = await desktop.octoAttachIds(roster)
          toast(r.attached ? `Attached ${r.attached} id(s)${r.missing.length ? `, ${r.missing.length} name(s) not found` : ''}` : 'Nothing matched', r.attached ? 'success' : 'warn')
          if (r.attached) setRoster('')
        }}>4. Attach ids</Button>
      </Modal>

      <Modal
        open={open}
        title={editing ? 'Edit account' : 'New mail.com account'}
        subtitle="Stored only in your local data file."
        onClose={() => setOpen(false)}
        footer={<>
          <Button onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="primary" onClick={submit}>{editing ? 'Save account' : 'Add account'}</Button>
        </>}
      >
        <form className="form-grid" onSubmit={submit}>
          <Field label="Email address" wide>
            <TextInput value={form.address} onChange={e => setForm({ ...form, address: e.target.value })} placeholder="reviewer01@mail.com" autoComplete="off" />
          </Field>
          <Field label="Mailbox password" hint="Used to sign in manually">
            <TextInput type="password" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} autoComplete="new-password" />
          </Field>
          <Field label="IMAP / app password" hint="Gmail-style app password if two-step is on">
            <TextInput type="password" value={form.imapPassword} onChange={e => setForm({ ...form, imapPassword: e.target.value })} autoComplete="new-password" />
          </Field>
          <Field label="Alias cluster" hint="Same value for aliases on one mail.com login" wide>
            <TextInput value={aliasKey} onChange={e => setAliasKey(e.target.value)} placeholder="login001" />
          </Field>
          <Field label="Proxy" hint="Sticky residential or mobile, one per account" wide>
            <Select value={form.proxyId} onChange={e => setForm({ ...form, proxyId: e.target.value })}>
              <option value="">No proxy</option>
              {state.proxies.map(p => (
                <option key={p.id} value={p.id}>{p.label} ({p.kind}, {p.country})</option>
              ))}
            </Select>
          </Field>
          <Field label="Anti-detect browser" hint="Drives the launch API used">
            <Select value={form.browserTool} onChange={e => setForm({ ...form, browserTool: e.target.value })}>
              <option value="">Not set</option>
              <option value="Dolphin Anty">Dolphin Anty</option>
              <option value="Octo Browser">Octo Browser</option>
              <option value="AdsPower Global">AdsPower Global</option>
              <option value="Multilogin">Multilogin</option>
              <option value="Incogniton">Incogniton</option>
              <option value="Custom">Custom command</option>
            </Select>
          </Field>
          <Field label="Profile name">
            <TextInput value={form.profileName} onChange={e => setForm({ ...form, profileName: e.target.value })} placeholder="prof-014" />
          </Field>
          <Field label="Profile ID" hint="The vendor's id for this profile">
            <TextInput value={form.profileId} onChange={e => setForm({ ...form, profileId: e.target.value })} placeholder="abc-123" />
          </Field>
          <Field label="Profile folder / exe" hint="Fallback if no profile id">
            <TextInput value={form.profilePath} onChange={e => setForm({ ...form, profilePath: e.target.value })} />
          </Field>
          <Field label="Launch command" hint="Optional override. %PROFILE% becomes the profile id" wide>
            <TextInput value={form.launchCmd} onChange={e => setForm({ ...form, launchCmd: e.target.value })}
              placeholder={'C:\\Program Files\\Octo Browser\\Octo Browser.exe --profile-id=%PROFILE%'} />
          </Field>
          <Field label="Notes" wide>
            <TextArea rows={2} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} placeholder="e.g. used for the Bristol store campaign" />
          </Field>
          {error && <p className="inline-error wide">{error}</p>}
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(removing)}
        title="Remove account?"
        body={`${removing?.address ?? ''} will be unassigned from every campaign. Queued reviews keep their copy.`}
        onClose={() => setRemoving(null)}
        onConfirm={() => removing && deleteMailbox(removing.id)}
      />
    </div>
  )
}
