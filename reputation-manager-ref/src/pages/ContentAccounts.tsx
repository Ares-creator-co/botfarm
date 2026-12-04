import { useState } from 'react'
import { desktop } from '../desktop'
import {
  Button, Card, ConfirmDialog, EmptyState, Field, Icon, IconButton, Modal, PageHeader, Pill, Select, TextArea, TextInput, useToast,
} from '../components/ui'
import { useStore } from '../lib/store'
import { relative } from '../lib/format'
import type { ContentAccount, ContentPlatform } from '../types'

const PLATFORMS: ContentPlatform[] = ['TikTok', 'Instagram', 'YouTube', 'X', 'Facebook', 'Reddit', 'Other']
const blank = {
  handle: '', platform: 'TikTok' as ContentPlatform, proxyId: '', browserTool: '', profilePath: '', followers: 0, notes: '',
  displayName: '', bio: '', avatar: '', location: '', timezone: 'Europe/London', age: null as number | null, niche: '',
  profileId: '', launchCmd: '',
}

const STATUS_TONE: Record<string, string> = { new: 'muted', warm: 'warn', ready: 'good', resting: 'warn', banned: 'bad' }

export function ContentAccounts() {
  const { state, now, saveContentAccount, deleteContentAccount, setContentWarmth, addPersonaHistory } = useStore()
  const toast = useToast()
  const [form, setForm] = useState(blank)
  const [editing, setEditing] = useState<ContentAccount | null>(null)
  const [open, setOpen] = useState(false)
  const [removing, setRemoving] = useState<ContentAccount | null>(null)
  const [query, setQuery] = useState('')

  if (!state) return null

  const visible = state.contentAccounts.filter(a => (a.handle + a.notes).toLowerCase().includes(query.toLowerCase()))

  const openNew = () => { setEditing(null); setForm(blank); setOpen(true) }
  const openEdit = (a: ContentAccount) => {
    setEditing(a)
    setForm({
      handle: a.handle, platform: a.platform, proxyId: a.proxyId ?? '', browserTool: a.browserTool,
      profilePath: a.profilePath, followers: a.followers, notes: a.notes,
      displayName: a.persona.displayName, bio: a.persona.bio, avatar: a.persona.avatar,
      location: a.persona.location, timezone: a.persona.timezone, age: a.persona.age, niche: a.persona.niche,
      profileId: a.profileId, launchCmd: a.launchCmd,
    })
    setOpen(true)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.handle.trim()) return
    await saveContentAccount({ ...form, id: editing?.id })
    setOpen(false)
    toast(editing ? 'Account saved' : 'Account added', 'success')
  }

  const free = state.contentAccounts.filter(a => !a.proxyId).length

  return (
    <div className="page">
      <PageHeader
        eyebrow="Content identities"
        title="Content accounts"
        subtitle="Social identities, separate from review mailboxes. One proxy and one profile each, same rules."
        actions={<Button variant="primary" icon="plus" onClick={openNew}>Add account</Button>}
      />

      <div className="farm-strip">
        <div><strong>{state.contentAccounts.length}</strong><span>accounts</span></div>
        <div><strong>{state.contentAccounts.filter(a => a.status === 'ready').length}</strong><span>ready</span></div>
        <div><strong>{state.contentAccounts.filter(a => a.status === 'banned').length}</strong><span>banned</span></div>
        <div className={free ? 'warn' : ''}><strong>{free}</strong><span>no proxy</span></div>
      </div>

      <div className="toolbar">
        <div className="search">
          <Icon name="search" size={16} />
          <input placeholder="Search handles…" value={query} onChange={e => setQuery(e.target.value)} />
        </div>
        <span className="toolbar-count">{visible.length} of {state.contentAccounts.length}</span>
      </div>

      {visible.length === 0 && (
        <EmptyState icon="users" title={state.contentAccounts.length ? 'No matches' : 'No content accounts'}
          body="Each needs its own anti-detect profile and sticky proxy, exactly like the review side."
          action={!state.contentAccounts.length ? <Button variant="primary" icon="plus" onClick={openNew}>Add the first</Button> : undefined} />
      )}

      <div className="mailbox-grid">
        {visible.map(a => {
          const proxy = state.proxies.find(p => p.id === a.proxyId)
          return (
            <Card className="mailbox" key={a.id}>
              <div className="mailbox-head">
                <span className="avatar">{a.handle.replace('@', '')[0]?.toUpperCase() ?? '?'}</span>
                <div className="mailbox-id"><strong>{a.handle}</strong><small>{a.platform}</small></div>
                <Pill tone={STATUS_TONE[a.status] ?? 'muted'} dot>{a.status}</Pill>
              </div>
              <dl className="mailbox-facts">
                <div><dt>Last post</dt><dd>{a.lastPostedAt ? relative(a.lastPostedAt, now) : 'never'}</dd></div>
                <div><dt>Followers</dt><dd>{a.followers || '—'}</dd></div>
                <div><dt>Proxy</dt><dd>{proxy ? proxy.label : 'none'}</dd></div>
              </dl>
              <div className="persona-box">
                <div className="persona-head">
                  <span className="avatar">{a.persona.displayName ? a.persona.displayName[0] : '?'}</span>
                  <div>
                    <strong>{a.persona.displayName || 'no persona'}</strong>
                    <span className="muted-line">{[a.persona.age ? `${a.persona.age}` : '', a.persona.location].filter(Boolean).join(' · ') || 'name, location, bio'}</span>
                  </div>
                  <button className="link-btn" onClick={async () => {
                    const detail = window.prompt('What did this account do?')
                    if (detail) await addPersonaHistory(a.id, 'activity', detail)
                  }}>Log</button>
                </div>
                {a.persona.bio && <p className="persona-bio">{a.persona.bio}</p>}
                {a.persona.history.length > 0 && (
                  <details className="persona-log">
                    <summary>{a.persona.history.length} history entries</summary>
                    {a.persona.history.slice(-8).reverse().map(h => (
                      <div key={h.id} className="muted-line">{new Date(h.at).toLocaleDateString()} · {h.detail}</div>
                    ))}
                  </details>
                )}
              </div>
              {a.notes && <p className="mailbox-notes">{a.notes}</p>}
              <div className="mailbox-actions">
                <Button size="sm" variant="soft" icon="bolt" onClick={async () => { await setContentWarmth(a.id, { lastBrowsedAt: new Date().toISOString() }); desktop.launchContentBrowser(a.id) }}>Open profile</Button>
                <IconButton icon="edit" label="Edit" onClick={() => openEdit(a)} />
                <IconButton icon="trash" label="Delete" onClick={() => setRemoving(a)} />
              </div>
              <div className="warmth-list">
                {([
                  ['profileBuiltAt', 'Profile built'],
                  ['signedUpAt', 'Account created'],
                  ['verifiedAt', 'Verified'],
                ] as const).map(([field, label]) => (
                  <button key={field} className={`warm-step ${a.warmth[field] ? 'on' : ''}`}
                    onClick={() => setContentWarmth(a.id, { [field]: a.warmth[field] ? null : new Date().toISOString() })}>
                    <span className="tick">{a.warmth[field] ? '✓' : ''}</span>
                    <span>{label}{a.warmth[field] && <small>{new Date(a.warmth[field]!).toLocaleDateString()}</small>}</span>
                  </button>
                ))}
              </div>
              <div className="mailbox-status">
                <Select value={a.status} onChange={e => saveContentAccount({ id: a.id, handle: a.handle, status: e.target.value as ContentAccount['status'] }).then(() => {})} aria-label="Status">
                  <option value="new">New</option><option value="warm">Warming</option><option value="ready">Ready</option>
                  <option value="resting">Resting</option><option value="banned">Banned</option>
                </Select>
              </div>
            </Card>
          )
        })}
      </div>

      <Modal open={open} title={editing ? 'Edit account' : 'New content account'} onClose={() => setOpen(false)}
        footer={<><Button onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" onClick={submit}>{editing ? 'Save' : 'Add'}</Button></>}>
        <div className="form-grid">
          <Field label="Handle"><TextInput value={form.handle} onChange={e => setForm({ ...form, handle: e.target.value })} placeholder="@ukpeptidelab" /></Field>
          <Field label="Platform">
            <Select value={form.platform} onChange={e => setForm({ ...form, platform: e.target.value as ContentPlatform })}>
              {PLATFORMS.map(p => <option key={p}>{p}</option>)}
            </Select>
          </Field>
          <Field label="Proxy" wide>
            <Select value={form.proxyId} onChange={e => setForm({ ...form, proxyId: e.target.value })}>
              <option value="">No proxy</option>
              {state.proxies.map(p => <option key={p.id} value={p.id}>{p.label} ({p.kind})</option>)}
            </Select>
          </Field>
          <Field label="Anti-detect browser">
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
          <Field label="Followers"><TextInput type="number" min={0} value={form.followers} onChange={e => setForm({ ...form, followers: Number(e.target.value) || 0 })} /></Field>
          <Field label="Profile ID"><TextInput value={form.profileId} onChange={e => setForm({ ...form, profileId: e.target.value })} /></Field>
          <Field label="Profile path"><TextInput value={form.profilePath} onChange={e => setForm({ ...form, profilePath: e.target.value })} /></Field>
          <Field label="Launch command" hint="Optional, %PROFILE% is substituted" wide><TextInput value={form.launchCmd} onChange={e => setForm({ ...form, launchCmd: e.target.value })} /></Field>
          <Field label="Display name" hint="Persona name; keep it consistent with the handle" wide>
            <TextInput value={form.displayName} onChange={e => setForm({ ...form, displayName: e.target.value })} />
          </Field>
          <Field label="Age"><TextInput type="number" min={16} max={80} value={form.age ?? ''} onChange={e => setForm({ ...form, age: e.target.value ? Number(e.target.value) : null })} /></Field>
          <Field label="Location"><TextInput value={form.location} onChange={e => setForm({ ...form, location: e.target.value })} placeholder="Leeds" /></Field>
          <Field label="Timezone"><TextInput value={form.timezone} onChange={e => setForm({ ...form, timezone: e.target.value })} /></Field>
          <Field label="Niche"><TextInput value={form.niche} onChange={e => setForm({ ...form, niche: e.target.value })} placeholder="hair loss, gym, skincare" /></Field>
          <Field label="Bio" wide><TextArea rows={2} value={form.bio} onChange={e => setForm({ ...form, bio: e.target.value })} /></Field>
          <Field label="Notes" wide><TextArea rows={2} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></Field>
        </div>
      </Modal>

      <ConfirmDialog open={Boolean(removing)} title="Remove account?" body={`${removing?.handle ?? ''} leaves every channel.`}
        onClose={() => setRemoving(null)} onConfirm={() => removing && deleteContentAccount(removing.id)} />

    </div>
  )
}
