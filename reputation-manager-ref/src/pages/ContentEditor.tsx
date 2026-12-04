import { useState } from 'react'
import { desktop } from '../desktop'
import {
  Button, Card, ConfirmDialog, EmptyState, Field, Icon, IconButton, Modal, Pill, Select, TextArea, TextInput, Toggle, useToast,
} from '../components/ui'
import { useStore } from '../lib/store'
import { DAY_NAMES, type ContentCampaign, type ContentPlatform } from '../types'
import { dayLabel, minutesToLabel, relative } from '../lib/format'

type Tab = 'library' | 'variants' | 'schedule' | 'accounts' | 'posts' | 'metrics'

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: 'library', label: 'Library', icon: 'folder' },
  { id: 'variants', label: 'Variants', icon: 'quote' },
  { id: 'posts', label: 'Queue', icon: 'queue' },
  { id: 'metrics', label: 'Performance', icon: 'activity' },
  { id: 'schedule', label: 'Schedule', icon: 'calendar' },
  { id: 'accounts', label: 'Accounts', icon: 'users' },
]

const PLATFORMS: ContentPlatform[] = ['TikTok', 'Instagram', 'YouTube', 'X', 'Facebook', 'Reddit', 'Other']

export function ContentEditor({ campaign, back }: { campaign: ContentCampaign; back: () => void }) {
  const { state, now, saveContentCampaign, deleteContentCampaign, saveAsset, deleteAsset, generateVariants } = useStore()
  const toast = useToast()
  const [tab, setTab] = useState<Tab>('library')
  const [basics, setBasics] = useState({ name: campaign.name, platform: campaign.platform, profileUrl: campaign.profileUrl, notes: campaign.notes })
  const [schedule, setSchedule] = useState(campaign.schedule)
  const [limits, setLimits] = useState(campaign.limits)
  const [assetOpen, setAssetOpen] = useState(false)
  const [assetForm, setAssetForm] = useState({ name: '', path: '', caption: '', kind: 'video' as 'video' | 'image' | 'text' })
  const [removing, setRemoving] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)

  if (!state) return null

  const queue = campaign.posts.filter(p => p.status === 'ready')
  const dirty = JSON.stringify(basics) !== JSON.stringify({ name: campaign.name, platform: campaign.platform, profileUrl: campaign.profileUrl, notes: campaign.notes })
    || JSON.stringify(schedule) !== JSON.stringify(campaign.schedule)
    || JSON.stringify(limits) !== JSON.stringify(campaign.limits)

  const save = async (patch: Record<string, unknown>) => { await saveContentCampaign({ id: campaign.id, ...patch }); toast('Saved', 'success') }

  const addMedia = async () => {
    const paths = await desktop.pickAsset()
    if (!paths.length) return
    for (const path of paths) {
      const name = path.split(/[\\/]/).pop() || 'clip'
      const kind = /\.(mp4|mov|webm)$/i.test(path) ? 'video' : 'image'
      await saveAsset(campaign.id, { name, path, kind, caption: name.replace(/\.[^.]+$/, '').replace(/[-_]/g, ' ') })
    }
    toast(`Added ${paths.length} file(s)`, 'success')
  }

  const build = async () => {
    if (!campaign.assets.length) { toast('Add media first', 'warn'); return }
    const n = await generateVariants(campaign.id, 3)
    toast(`${n} variants generated`, 'success')
  }

  const topVariants = [...campaign.variants].sort((a, b) => b.metric.likes - a.metric.likes).slice(0, 5)

  return (
    <div className="page">
      <div className="crumb">
        <button className="link-btn" onClick={back}><Icon name="back" size={14} /> Content</button>
        <span>/</span><span>{campaign.name}</span>
      </div>

      <header className="campaign-hero">
        <div>
          <div className="hero-pills">
            <Pill tone={campaign.paused ? 'warn' : campaign.active ? 'good' : 'muted'} dot>{campaign.paused ? 'Paused' : campaign.active ? 'Running' : 'Inactive'}</Pill>
            <Pill>{campaign.platform}</Pill>
            {campaign.nextRunAt && <Pill tone="info">next {relative(campaign.nextRunAt, now)}</Pill>}
          </div>
          <h1>{campaign.name}</h1>
          <p>{campaign.assets.length} assets · {campaign.variants.length} variants · {queue.length} ready</p>
        </div>
        <div className="hero-actions">
          <Button variant="soft" icon="bolt" onClick={build}>Generate variants</Button>
          <Button
            variant={campaign.active && !campaign.paused ? 'ghost' : 'primary'}
            icon={campaign.active && !campaign.paused ? 'pause' : 'play'}
            onClick={() => save({ active: true, paused: campaign.active && !campaign.paused })}
          >
            {campaign.active && !campaign.paused ? 'Pause' : 'Start'}
          </Button>
        </div>
      </header>

      <nav className="tabs" role="tablist">
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={`tab ${tab === t.id ? 'active' : ''}`} onClick={() => { save({ ...basics, schedule, limits }); setTab(t.id) }}>
            <Icon name={t.icon} size={15} /> {t.label}
            {t.id === 'library' && <em>{campaign.assets.length}</em>}
            {t.id === 'variants' && <em>{campaign.variants.length}</em>}
            {t.id === 'posts' && queue.length > 0 && <em>{queue.length}</em>}
          </button>
        ))}
      </nav>

      {tab === 'library' && (
        <>
          <div className="toolbar">
            <p className="toolbar-note">Drop in clips or stills. Each one gets a caption, and variants are generated from the pool.</p>
            <Button variant="soft" icon="plus" onClick={() => { setAssetForm({ name: '', path: '', caption: '', kind: 'video' }); setAssetOpen(true) }}>Add by hand</Button>
            <Button variant="primary" icon="upload" onClick={addMedia}>Add files</Button>
          </div>
          {campaign.assets.length === 0 && (
            <EmptyState icon="folder" title="Library is empty" body="Add media, then generate variants from it." action={<Button variant="primary" icon="upload" onClick={addMedia}>Add files</Button>} />
          )}
          <div className="asset-grid">
            {campaign.assets.map(a => (
              <Card className="asset" key={a.id}>
                <div className="asset-thumb">
                  {a.kind === 'image' && a.path
                    ? <img src={`file:///${a.path.replace(/\\/g, '/')}`} alt="" />
                    : <Icon name={a.kind === 'video' ? 'play' : 'quote'} size={22} />}
                </div>
                <div className="asset-body">
                  <strong>{a.name}</strong>
                  <span className="muted-line">{campaign.variants.filter(v => v.assetId === a.id).length} variants · used {a.usedCount}×</span>
                  <p className="muted-line">{a.caption}</p>
                </div>
                <div className="asset-actions">
                  {a.path && <IconButton icon="link" label="Open file" onClick={() => desktop.openAsset(a.path)} />}
                  <IconButton icon="trash" label="Delete" onClick={() => setRemoving(a.id)} />
                </div>
              </Card>
            ))}
          </div>
        </>
      )}

      {tab === 'variants' && (
        <>
          <div className="toolbar">
            <p className="toolbar-note">Hooks and captions are recombined so the feed never shows the same wording twice.</p>
            <Button variant="primary" icon="bolt" onClick={build}>Generate 3 per asset</Button>
          </div>
          {campaign.variants.length === 0 && <EmptyState icon="quote" title="No variants" body="Generate them from the library once you have media in." />}
          <div className="stack">
            {campaign.variants.slice(0, 60).map(v => {
              const asset = campaign.assets.find(a => a.id === v.assetId)
              return (
                <Card className="template" key={v.id}>
                  <div className="template-head">
                    <Pill tone="muted">{v.hook}</Pill>
                    <h3>{asset?.name ?? 'asset removed'}</h3>
                    <span className="template-used">used {v.usedCount}× · {v.metric.views} views</span>
                    <IconButton icon="copy" label="Copy caption" onClick={() => desktop.copy(`${v.hook}\n\n${v.caption}`)} />
                  </div>
                  <p>{v.caption}</p>
                </Card>
              )
            })}
          </div>
        </>
      )}

      {tab === 'posts' && (
        <>
          <p className="toolbar-note">Ready to post, newest last. Copy the caption, post it from the account, mark it done.</p>
          {queue.length === 0 && <EmptyState icon="queue" title="Nothing queued" body="Start the channel to fill this up inside its window." />}
          <div className="stack">
            {queue.map(p => (
              <Card className="queue-full" key={p.id}>
                <div className="queue-full-head">
                  <span><Pill tone="good" dot>ready</Pill><span className="queue-full-campaign">{p.hook}</span></span>
                  <span className="queue-full-mail">{state.contentAccounts.find(a => a.id === p.accountId)?.handle ?? 'account'}</span>
                </div>
                <p>{p.caption}</p>
                <div className="queue-full-foot">
                  <div className="row-end">
                    <Button size="sm" variant="ghost" icon="copy" onClick={() => desktop.copy(p.caption)}>Caption</Button>
                    <Button size="sm" variant="ghost" icon="x" onClick={() => desktop.skipContentPost(p.id)}>Skip</Button>
                    <Button size="sm" variant="success" icon="check" onClick={() => { desktop.completeContentPost(p.id); toast('Marked posted', 'success') }}>Posted</Button>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        </>
      )}

      {tab === 'metrics' && (
        <>
          <p className="toolbar-note">Enter what a post did. Better performers get reused more often.</p>
          {topVariants.length === 0 && <EmptyState icon="activity" title="No performance yet" body="Post a few variants and log their numbers." />}
          <div className="stack">
            {topVariants.map(v => (
              <Card className="run-row" key={v.id}>
                <Pill tone="good">{v.metric.likes} likes</Pill>
                <span className="run-title">{v.hook}</span>
                <span className="run-meta">{v.metric.views.toLocaleString()} views · {v.metric.comments} comments</span>
                <div className="row-end">
                  {(['views', 'likes', 'comments'] as const).map(k => (
                    <input
                      key={k}
                      className="mini-num"
                      type="number"
                      min={0}
                      value={v.metric[k]}
                      aria-label={k}
                      onChange={e => {
                        const n = Number(e.target.value) || 0
                        const next = { ...v.metric, [k]: n }
                        desktop.setVariantMetric(v.id, next.views, next.likes, next.comments)
                      }}
                    />
                  ))}
                </div>
              </Card>
            ))}
          </div>
        </>
      )}

      {tab === 'schedule' && (
        <div className="grid-2">
          <Card className="pad">
            <h2 className="section-title">Posting window</h2>
            <div className="day-row">
              {DAY_NAMES.map((d, i) => (
                <button key={d} type="button" className={`day ${schedule.days.includes(i) ? 'on' : ''}`}
                  onClick={() => setSchedule(s => ({ ...s, days: s.days.includes(i) ? s.days.filter(x => x !== i) : [...s.days, i].sort() }))}>{d}</button>
              ))}
            </div>
            <p className="hint-block">{dayLabel(schedule.days)}</p>
            <div className="form-grid">
              <Field label="Earliest"><TextInput type="time" value={schedule.windowStart} onChange={e => setSchedule({ ...schedule, windowStart: e.target.value })} /></Field>
              <Field label="Latest"><TextInput type="time" value={schedule.windowEnd} onChange={e => setSchedule({ ...schedule, windowEnd: e.target.value })} /></Field>
              <Field label={`Gap min — ${minutesToLabel(schedule.minGapMin)}`}>
                <input className="slider" type="range" min={15} max={720} step={15} value={schedule.minGapMin}
                  onChange={e => setSchedule({ ...schedule, minGapMin: Math.min(Number(e.target.value), schedule.maxGapMin) })} />
              </Field>
              <Field label={`Gap max — ${minutesToLabel(schedule.maxGapMin)}`}>
                <input className="slider" type="range" min={30} max={1440} step={15} value={schedule.maxGapMin}
                  onChange={e => setSchedule({ ...schedule, maxGapMin: Math.max(Number(e.target.value), schedule.minGapMin) })} />
              </Field>
            </div>
          </Card>
          <div className="stack">
            <Card className="pad">
              <h2 className="section-title">Caps</h2>
              <div className="form-grid">
                <Field label="Per hour"><TextInput type="number" min={1} max={20} value={schedule.hourlyCap} onChange={e => setSchedule({ ...schedule, hourlyCap: Number(e.target.value) || 1 })} /></Field>
                <Field label="Per day"><TextInput type="number" min={1} max={100} value={schedule.dailyCap} onChange={e => setSchedule({ ...schedule, dailyCap: Number(e.target.value) || 1 })} /></Field>
                <Field label="Per week" wide><TextInput type="number" min={1} max={500} value={schedule.weeklyCap} onChange={e => setSchedule({ ...schedule, weeklyCap: Number(e.target.value) || 1 })} /></Field>
              </div>
            </Card>
            <Card className="pad">
              <h2 className="section-title">Account protection</h2>
              <div className="form-grid">
                <Field label="Max per account / day"><TextInput type="number" min={1} max={20} value={limits.maxPerAccountPerDay} onChange={e => setLimits({ ...limits, maxPerAccountPerDay: Number(e.target.value) || 1 })} /></Field>
                <Field label="Cooldown hours"><TextInput type="number" min={0} max={168} value={limits.cooldownHours} onChange={e => setLimits({ ...limits, cooldownHours: Number(e.target.value) || 0 })} /></Field>
              </div>
              <p className="hint-block">Social feeds take far more volume than reviews, so caps here default higher.</p>
            </Card>
          </div>
        </div>
      )}

      {tab === 'accounts' && (
        <>
          <p className="toolbar-note">This channel only posts from ticked accounts. Deleting an account from the pool is on the Accounts page.</p>
          <Card className="pad">
            <Field label="Channel settings" wide>
              <Toggle checked={campaign.active} onChange={v => save({ active: v })} label="Channel active" hint="Scheduler will queue into this channel" />
            </Field>
            <div className="form-grid" style={{ marginTop: 12 }}>
              <Field label="Name"><TextInput value={basics.name} onChange={e => setBasics({ ...basics, name: e.target.value })} /></Field>
              <Field label="Platform">
                <Select value={basics.platform} onChange={e => setBasics({ ...basics, platform: e.target.value as ContentPlatform })}>
                  {PLATFORMS.map(p => <option key={p}>{p}</option>)}
                </Select>
              </Field>
              <Field label="Profile URL" wide><TextInput value={basics.profileUrl} onChange={e => setBasics({ ...basics, profileUrl: e.target.value })} /></Field>
              <Field label="Notes" wide><TextArea rows={3} value={basics.notes} onChange={e => setBasics({ ...basics, notes: e.target.value })} /></Field>
            </div>
          </Card>
          <div className="stack">
            {state.contentAccounts.filter(a => a.platform === campaign.platform).length === 0 && (
              <EmptyState icon="users" title={`No ${campaign.platform} accounts`} body="Add them on the Accounts page under Content." />
            )}
            {state.contentAccounts.filter(a => a.platform === campaign.platform).map(a => (
              <Card className="assign-row" key={a.id}>
                <Toggle checked={campaign.accounts.includes(a.id)} onChange={v => {
                  const set = new Set(campaign.accounts)
                  if (v) set.add(a.id); else set.delete(a.id)
                  save({ accounts: [...set] })
                }} label={a.handle} hint={`${a.status} · ${a.followers} followers`} />
              </Card>
            ))}
          </div>
          <div className="btn-row">
            <Button variant="danger" icon="trash" onClick={() => setDeleting(true)}>Delete channel</Button>
          </div>
        </>
      )}

      {dirty && (
        <div className="save-bar">
          <span>Unsaved changes</span>
          <Button variant="ghost" onClick={() => { setBasics({ name: campaign.name, platform: campaign.platform, profileUrl: campaign.profileUrl, notes: campaign.notes }); setSchedule(campaign.schedule); setLimits(campaign.limits) }}>Discard</Button>
          <Button variant="primary" icon="check" onClick={() => save({ ...basics, schedule, limits })}>Save</Button>
        </div>
      )}

      <Modal
        open={assetOpen}
        title="Add media by hand"
        onClose={() => setAssetOpen(false)}
        footer={<>
          <Button onClick={() => setAssetOpen(false)}>Cancel</Button>
          <Button variant="primary" onClick={async () => {
            if (!assetForm.name.trim()) return
            await saveAsset(campaign.id, assetForm)
            setAssetOpen(false)
            toast('Asset added', 'success')
          }}>Add</Button>
        </>}
      >
        <div className="form-grid">
          <Field label="Name"><TextInput value={assetForm.name} onChange={e => setAssetForm({ ...assetForm, name: e.target.value })} /></Field>
          <Field label="Type">
            <Select value={assetForm.kind} onChange={e => setAssetForm({ ...assetForm, kind: e.target.value as 'video' | 'image' | 'text' })}>
              <option value="video">Video</option><option value="image">Image</option><option value="text">Text only</option>
            </Select>
          </Field>
          <Field label="File path" wide><TextInput value={assetForm.path} onChange={e => setAssetForm({ ...assetForm, path: e.target.value })} placeholder="C:\clips\batch1.mp4" /></Field>
          <Field label="Caption base" wide><TextArea rows={3} value={assetForm.caption} onChange={e => setAssetForm({ ...assetForm, caption: e.target.value })} /></Field>
        </div>
      </Modal>

      <ConfirmDialog open={Boolean(removing)} title="Delete asset?" body="Its variants go too." onClose={() => setRemoving(null)} onConfirm={() => removing && deleteAsset(campaign.id, removing)} />
      <ConfirmDialog open={deleting} title="Delete channel?" body={`"${campaign.name}", its library and history go. Accounts stay.`} onClose={() => setDeleting(false)} onConfirm={async () => { await deleteContentCampaign(campaign.id); back() }} />
    </div>
  )
}
