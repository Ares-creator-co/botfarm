import { useMemo, useState } from 'react'
import { desktop } from '../desktop'
import {
  Button, Card, ConfirmDialog, EmptyState, Field, Icon, IconButton, Modal, Pill, Select, Stars, TextArea, TextInput, Toggle, useToast,
} from '../components/ui'
import { usedInLast24h, useStore } from '../lib/store'
import { dateTime, dayLabel, minutesToLabel, relative, toLocalInput, wordCount } from '../lib/format'
import { DAY_NAMES, PLATFORMS, type Campaign, type Platform, type Run, type Template } from '../types'

type Tab = 'target' | 'copy' | 'schedule' | 'accounts' | 'runs'

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: 'target', label: 'Target & content', icon: 'link' },
  { id: 'copy', label: 'Review library', icon: 'quote' },
  { id: 'schedule', label: 'Schedule & limits', icon: 'calendar' },
  { id: 'accounts', label: 'Accounts', icon: 'users' },
  { id: 'runs', label: 'Runs', icon: 'activity' },
]

const blankTemplate = { title: '', text: '', rating: 5, author: '', incentive: false }

export function CampaignEditor({ campaign, back }: { campaign: Campaign; back: () => void }) {
  const { state, now, saveCampaign, deleteCampaign, setCampaignFlags, assignMailbox, saveTemplate, deleteTemplate } = useStore()
  const toast = useToast()
  const [tab, setTab] = useState<Tab>('copy')
  const [basics, setBasics] = useState({
    name: campaign.name, platform: campaign.platform, businessName: campaign.businessName,
    targetUrl: campaign.targetUrl, notes: campaign.notes, startDate: campaign.startDate, endDate: campaign.endDate,
  })
  const [schedule, setSchedule] = useState(campaign.schedule)
  const [limits, setLimits] = useState(campaign.limits)
  const [tplForm, setTplForm] = useState(blankTemplate)
  const [editingTpl, setEditingTpl] = useState<Template | null>(null)
  const [tplOpen, setTplOpen] = useState(false)
  const [removingTpl, setRemovingTpl] = useState<Template | null>(null)
  const [removingCampaign, setRemovingCampaign] = useState(false)
  const [reschedule, setReschedule] = useState<Run | null>(null)
  const [rescheduleAt, setRescheduleAt] = useState('')

  const dirty = useMemo(() =>
    JSON.stringify(basics) !== JSON.stringify({
      name: campaign.name, platform: campaign.platform, businessName: campaign.businessName,
      targetUrl: campaign.targetUrl, notes: campaign.notes, startDate: campaign.startDate, endDate: campaign.endDate,
    }) || JSON.stringify(schedule) !== JSON.stringify(campaign.schedule) || JSON.stringify(limits) !== JSON.stringify(campaign.limits),
  [basics, schedule, limits, campaign])

  const queue = state?.queue.filter(r => r.campaignId === campaign.id) ?? []

  const persist = async (patch: Record<string, unknown>) => {
    await saveCampaign({ id: campaign.id, ...patch })
    toast('Campaign saved', 'success')
  }

  const saveAll = () => persist({ ...basics, schedule, limits })

  const toggleDay = (d: number) => setSchedule(s => ({
    ...s,
    days: s.days.includes(d) ? s.days.filter(x => x !== d) : [...s.days, d].sort(),
  }))

  const openTpl = (t?: Template) => {
    setEditingTpl(t ?? null)
    const preset = campaign.kind === 'competitor' ? { ...blankTemplate, rating: 1 } : blankTemplate
    setTplForm(t ? { title: t.title, text: t.text, rating: t.rating, author: t.author, incentive: Boolean(t.incentive) } : preset)
    setTplOpen(true)
  }

  const submitTpl = async () => {
    if (!tplForm.text.trim()) return
    await saveTemplate(campaign.id, { ...tplForm, id: editingTpl?.id })
    setTplOpen(false)
    toast(editingTpl ? 'Review text updated' : 'Review text added', 'success')
  }

  const duplicateTpl = async (t: Template) => {
    await saveTemplate(campaign.id, { title: t.title, text: t.text, rating: t.rating, author: t.author })
    toast('Duplicated', 'success')
  }

  const averageWords = campaign.templates.length
    ? Math.round(campaign.templates.reduce((s, t) => s + wordCount(t.text), 0) / campaign.templates.length)
    : 0

  if (!state) return null

  return (
    <div className="page">
      <div className="crumb">
        <button className="link-btn" onClick={back}><Icon name="back" size={14} /> Campaigns</button>
        <span>/</span>
        <span>{campaign.name}</span>
      </div>

      <header className="campaign-hero">
        <div>
          <div className="hero-pills">
            <Pill tone={campaign.paused ? 'warn' : campaign.active ? 'good' : 'muted'} dot>
              {campaign.paused ? 'Paused' : campaign.active ? 'Running' : 'Inactive'}
            </Pill>
            <Pill>{campaign.platform}</Pill>
            {campaign.kind === 'competitor' && <Pill tone="warn">competitor</Pill>}
            {campaign.nextRunAt && <Pill tone="info">next {relative(campaign.nextRunAt, now)}</Pill>}
          </div>
          <h1>{campaign.name}</h1>
          <p>{campaign.businessName || 'No business name set'} {campaign.targetUrl && <>· <a href="#" onClick={e => { e.preventDefault(); desktop.openExternal(campaign.targetUrl) }}>{new URL(campaign.targetUrl).hostname}</a></>}</p>
        </div>
        <div className="hero-actions">
          <Button variant="soft" icon="bolt" onClick={() => desktop.openBridge(queue[0]?.id ?? '', campaign.id)}>Open helper</Button>
          <Button
            variant={campaign.active && !campaign.paused ? 'ghost' : 'primary'}
            icon={campaign.active && !campaign.paused ? 'pause' : 'play'}
            onClick={() => setCampaignFlags(campaign.id, { active: true, paused: campaign.active && !campaign.paused })}
          >
            {campaign.active && !campaign.paused ? 'Pause' : 'Start'}
          </Button>
        </div>
      </header>

      <nav className="tabs" role="tablist">
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={`tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>
            <Icon name={t.icon} size={15} /> {t.label}
            {t.id === 'copy' && <em>{campaign.templates.length}</em>}
          </button>
        ))}
      </nav>

      {tab === 'target' && (
        <div className="grid-2 wide-left">
          <Card className="pad">
            <h2 className="section-title">Review target</h2>            <div className="form-grid">
              <Field label="Type" wide>
                <Select value={(campaign.kind ?? 'own')} onChange={e => saveCampaign({ id: campaign.id, kind: e.target.value as 'own' | 'competitor' })}>
                  <option value="own">Own profile — positive</option>
                  <option value="competitor">Competitor — negative</option>
                </Select>
              </Field>
              <Field label="Campaign name">
                <TextInput value={basics.name} onChange={e => setBasics({ ...basics, name: e.target.value })} />
              </Field>
              <Field label="Platform">
                <Select value={basics.platform} onChange={e => setBasics({ ...basics, platform: e.target.value as Platform })}>
                  {PLATFORMS.map(p => <option key={p}>{p}</option>)}
                </Select>
              </Field>
              <Field label="Business name" wide>
                <TextInput value={basics.businessName} onChange={e => setBasics({ ...basics, businessName: e.target.value })} placeholder="Exact name shown on the profile" />
              </Field>
              <Field label="Profile URL" wide
                hint={basics.platform === 'Google'
                  ? 'The Google Business review page — open Maps, find the listing, then Share → copy the review link'
                  : 'The page reviewers land on'}>
                <div className="input-with-btn">
                  <TextInput value={basics.targetUrl} onChange={e => setBasics({ ...basics, targetUrl: e.target.value })}
                    placeholder={basics.platform === 'Google'
                      ? 'https://search.google.com/local/writereview?placeid=…'
                      : 'https://uk.trustpilot.com/review/example.co.uk'} />
                  {basics.targetUrl && (
                    <IconButton icon="link" label="Open URL" onClick={() => desktop.openExternal(basics.targetUrl)} />
                  )}
                </div>
              </Field>
              {basics.platform === 'Google' && (
                <p className="hint-block wide">
                  Google reviews have no title, so the rating and body are the whole review — the helper hides the
                  title field. Google allows one review per location, so one account can review another branch of the
                  same business later. Use the listing's share link, and Companies House on the UK entity rather than
                  the trading name.
                </p>
              )}
              <Field label="Briefing notes" wide>
                <TextArea rows={4} value={basics.notes} onChange={e => setBasics({ ...basics, notes: e.target.value })}
                  placeholder="Tone, product names, staff names, claims to hit or avoid…" />
              </Field>
              <Field label="Run from"><TextInput type="date" value={basics.startDate} onChange={e => setBasics({ ...basics, startDate: e.target.value })} /></Field>
              <Field label="Run until"><TextInput type="date" value={basics.endDate} onChange={e => setBasics({ ...basics, endDate: e.target.value })} /></Field>
            </div>
          </Card>

          <Card className="pad side-card">
            <h2 className="section-title">At a glance</h2>
            <dl className="side-facts">
              <div><dt>Review texts</dt><dd>{campaign.templates.length} ({campaign.templates.filter(t => t.enabled).length} enabled)</dd></div>
              <div><dt>Average length</dt><dd>{averageWords} words</dd></div>
              <div><dt>Accounts assigned</dt><dd>{campaign.mailboxes.length}</dd></div>
              <div><dt>Posted</dt><dd>{campaign.runs.filter(r => r.status === 'posted').length}</dd></div>
            </dl>
            <Button variant="danger" icon="trash" block onClick={() => setRemovingCampaign(true)}>Delete campaign</Button>
          </Card>
        </div>
      )}

      {tab === 'copy' && (
        <>
          <div className="toolbar">
            <p className="toolbar-note">
              Trustpilot asks for a title and text before the code step. Keep several variants so repeat reviews differ.
            </p>
            <Button variant="primary" icon="plus" onClick={() => openTpl()}>Add review text</Button>
          </div>

          {campaign.templates.length === 0 && (
            <EmptyState
              icon="quote"
              title="No review text yet"
              body="Add titles and body copy. They are handed out least-used first, never repeating back to back."
              action={<Button variant="primary" icon="plus" onClick={() => openTpl()}>Write the first one</Button>}
            />
          )}

          <div className="stack">
            {campaign.templates.map(t => (
              <Card className={`template ${t.enabled ? '' : 'off'}`} key={t.id}>
                <div className="template-head">
                  <Stars n={t.rating} size={14} />
                  <h3>{t.title || 'Untitled'}</h3>
                  {t.incentive && <Pill tone="warn">freebie</Pill>}
                  <span className="template-used">used {t.usedCount}×</span>
                  <Toggle checked={t.enabled} onChange={v => saveTemplate(campaign.id, { id: t.id, enabled: v }).then(() => {})} label="" />
                </div>
                <p>{t.text}</p>
                <div className="template-foot">
                  <span>{wordCount(t.text)} words</span>
                  {t.author && <span>by {t.author}</span>}
                  <div className="row-end">
                    <Button size="sm" variant="ghost" icon="copy" onClick={() => desktop.copy(`${t.title}\n\n${t.text}`)}>Copy</Button>
                    <IconButton icon="refresh" label="Duplicate" onClick={() => duplicateTpl(t)} />
                    <IconButton icon="edit" label="Edit" onClick={() => openTpl(t)} />
                    <IconButton icon="trash" label="Delete" onClick={() => setRemovingTpl(t)} />
                  </div>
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
                <button key={d} type="button" className={`day ${schedule.days.includes(i) ? 'on' : ''}`} onClick={() => toggleDay(i)}>{d}</button>
              ))}
            </div>
            <p className="hint-block">{dayLabel(schedule.days)} · {schedule.days.length ? 'slots only land inside these days' : 'nothing will be scheduled'}</p>

            <div className="form-grid">
              <Field label="Earliest"><TextInput type="time" value={schedule.windowStart} onChange={e => setSchedule({ ...schedule, windowStart: e.target.value })} /></Field>
              <Field label="Latest"><TextInput type="time" value={schedule.windowEnd} onChange={e => setSchedule({ ...schedule, windowEnd: e.target.value })} /></Field>
            </div>

            <h2 className="section-title spaced">Gap between reviews</h2>
            <div className="form-grid">
              <Field label={`Shortest — ${minutesToLabel(schedule.minGapMin)}`}>
                <input className="slider" type="range" min={5} max={720} step={5} value={schedule.minGapMin}
                  onChange={e => setSchedule({ ...schedule, minGapMin: Math.min(Number(e.target.value), schedule.maxGapMin) })} />
              </Field>
              <Field label={`Longest — ${minutesToLabel(schedule.maxGapMin)}`}>
                <input className="slider" type="range" min={10} max={1440} step={5} value={schedule.maxGapMin}
                  onChange={e => setSchedule({ ...schedule, maxGapMin: Math.max(Number(e.target.value), schedule.minGapMin) })} />
              </Field>
            </div>
            <p className="hint-block">Each slot is a random point in this range, which looks more natural than a fixed timer.</p>
          </Card>

          <div className="stack">
            <Card className="pad">
              <h2 className="section-title">Activity caps</h2>
              <div className="form-grid">
                <Field label="Per hour"><TextInput type="number" min={1} max={20} value={schedule.hourlyCap} onChange={e => setSchedule({ ...schedule, hourlyCap: Number(e.target.value) || 1 })} /></Field>
                <Field label="Per day"><TextInput type="number" min={1} max={100} value={schedule.dailyCap} onChange={e => setSchedule({ ...schedule, dailyCap: Number(e.target.value) || 1 })} /></Field>
                <Field label="Per week" wide><TextInput type="number" min={1} max={500} value={schedule.weeklyCap} onChange={e => setSchedule({ ...schedule, weeklyCap: Number(e.target.value) || 1 })} /></Field>
              </div>
            </Card>

            <Card className="pad">
              <h2 className="section-title">Account protection</h2>
              <div className="form-grid">
                <Field label="Max per account / day" hint="Keeps one inbox from being reused">
                  <TextInput type="number" min={1} max={10} value={limits.maxPerMailboxPerDay} onChange={e => setLimits({ ...limits, maxPerMailboxPerDay: Number(e.target.value) || 1 })} />
                </Field>
                <Field label="Cooldown after use (hours)">
                  <TextInput type="number" min={0} max={168} value={limits.cooldownHours} onChange={e => setLimits({ ...limits, cooldownHours: Number(e.target.value) || 0 })} />
                </Field>
              </div>
              <p className="hint-block">Accounts on cooldown are skipped and the least-recently-used ready account is picked instead.</p>
            </Card>

            <Card className="pad">
              <h2 className="section-title">Target quality</h2>
              <p className="hint-block">
                Read these off the profile before committing. Open its last ten reviews and count how many carry a
                <em> Verified</em> or <em>Invited</em> label — that ratio decides how exposed an uninvited review is.
              </p>
              <div className="form-grid">
                <Field label="Reviews on the profile">
                  <TextInput type="number" min={0} max={1000000} value={campaign.reviewCount || ''}
                    onChange={e => persist({ reviewCount: Number(e.target.value) || 0 })} placeholder="240" />
                </Field>
                <Field label="Current TrustScore">
                  <TextInput type="number" min={0} max={5} step={0.1} value={campaign.trustScore || ''}
                    onChange={e => persist({ trustScore: Number(e.target.value) || 0 })} placeholder="4.4" />
                </Field>
                <Field label="Share of reviews labelled" hint="0.1 = one in ten shows Verified or Invited" wide>
                  <TextInput type="number" min={0} max={1} step={0.05} value={campaign.labelledShare || ''}
                    onChange={e => persist({ labelledShare: Number(e.target.value) || 0 })} placeholder="0.1" />
                </Field>
              </div>

              {campaign.labelledShare >= 0.8 && campaign.reviewCount > 0 && (
                <p className="inline-error">
                  Nearly every review here carries an invitation record, so an uninvited one is the outlier. Either
                  post through the business’s own review link or expect this to be harder than it looks.
                </p>
              )}
              {campaign.labelledShare > 0 && campaign.labelledShare <= 0.2 && campaign.reviewCount > 0 && (
                <p className="hint-block">
                  Almost nothing is labelled, so there is no invitation trail for anyone to check you against. This is
                  the softest kind of target.
                </p>
              )}

              {campaign.reviewCount > 0 && campaign.trustScore > 0 && <ImpactTable campaign={campaign} />}
            </Card>

            <Card className="pad">
              <h2 className="section-title">Pace against the target's own flow</h2>
              <p className="hint-block">
                Both platforms watch for velocity well above a business's normal inflow — a fixed cap cannot know that,
                so tell it how busy the profile is. Leave the flow at 0 to disable these and rely on the caps above.
              </p>
              <div className="form-grid">
                <Field label="The profile's organic reviews / day" hint="Count the page over a week, divide by seven">
                  <TextInput type="number" min={0} max={500} value={campaign.organicPerDay}
                    onChange={e => persist({ organicPerDay: Number(e.target.value) || 0 })} />
                </Field>
                <Field label="Our share of that flow" hint="0.5 means at most half of a typical day's reviews are ours">
                  <TextInput type="number" min={0.1} max={1} step={0.1} value={campaign.maxShareOfFlow}
                    onChange={e => persist({ maxShareOfFlow: Number(e.target.value) || 0.5 })} />
                </Field>
              </div>
              {campaign.organicPerDay > 0 && (
                <p className="hint-block">
                  With {campaign.organicPerDay}/day organic and a {Math.round(campaign.maxShareOfFlow * 100)}% share, the
                  scheduler stops at <strong>{Math.max(1, Math.floor(campaign.organicPerDay * campaign.maxShareOfFlow))}</strong> review(s)
                  a day here even if the caps allow more.
                </p>
              )}
            </Card>

            <Card className="pad">
              <ul className="rule-list">
                <li><Icon name="check" size={14} /> Slots land {dayLabel(schedule.days).toLowerCase()} between {schedule.windowStart} and {schedule.windowEnd}</li>
                <li><Icon name="check" size={14} /> At most {schedule.hourlyCap}/hour, {schedule.dailyCap}/day, {schedule.weeklyCap}/week</li>
                <li><Icon name="check" size={14} /> Same account at most {limits.maxPerMailboxPerDay}× per day</li>
                <li><Icon name="check" size={14} /> Accounts rest {limits.cooldownHours}h after posting</li>
              </ul>
            </Card>
          </div>
        </div>
      )}

      {tab === 'accounts' && (
        <>
          <p className="toolbar-note">
            Reviews for this campaign only draw from the accounts ticked below. An account gives one review per
            business, so each one is spent here after it posts — but the same account can still review a different
            campaign.
          </p>
          <div className="stack">
            {state.mailboxes.length === 0 && (
              <EmptyState icon="mail" title="No mail.com accounts" body="Add accounts on the Mail.com page first." />
            )}
            {state.mailboxes.map(m => {
              const assigned = campaign.mailboxes.length === 0 || campaign.mailboxes.includes(m.id)
              const used = usedInLast24h(campaign, m.id, now)
              const spent = campaign.runs.some(r => r.mailboxId === m.id && r.status !== 'cancelled' && r.status !== 'skipped')
              const cooling = m.cooldownUntil && new Date(m.cooldownUntil).getTime() > now
              return (
                <Card className="assign-row" key={m.id}>
                  <Toggle
                    checked={campaign.mailboxes.includes(m.id)}
                    onChange={v => assignMailbox(campaign.id, m.id, v)}
                    label={m.address}
                    hint={campaign.mailboxes.length === 0 ? 'implicitly included (no explicit list)' : `${used} used today`}
                  />
                  <Pill tone={spent ? 'muted' : cooling ? 'warn' : used >= limits.maxPerMailboxPerDay ? 'warn' : 'good'}>
                    {spent
                      ? 'already reviewed this business'
                      : cooling ? `rest until ${dateTime(m.cooldownUntil)}`
                        : used >= limits.maxPerMailboxPerDay ? 'daily max reached' : 'available'}
                  </Pill>
                  {!assigned && <span className="muted-line">skipped for this campaign</span>}
                </Card>
              )
            })}
          </div>
        </>
      )}

      {tab === 'runs' && (
        <>
          <p className="toolbar-note">Every slot this campaign has generated, newest first.</p>
          {queue.length > 0 && (
            <Card className="pad">
              <h2 className="section-title">Waiting now</h2>
              <div className="stack">
                {queue.map(r => (
                  <div className="run-row" key={r.id}>
                    <Pill tone="good">ready</Pill>
                    <span className="run-title">{r.title || 'Untitled'}</span>
                    <span className="run-meta">{state.mailboxes.find(m => m.id === r.mailboxId)?.address} · {r.rating}★</span>
                    <Button size="sm" variant="soft" icon="bolt" onClick={() => desktop.launchRun(r.id)}>Post</Button>
                    <Button size="sm" variant="ghost" icon="check" onClick={() => desktop.completeRun(r.id)}>Done</Button>
                    <IconButton icon="clock" label="Reschedule" onClick={() => { setReschedule(r); setRescheduleAt(toLocalInput(r.slotAt)) }} />
                    <IconButton icon="x" label="Skip" onClick={() => desktop.skipRun(r.id, 'manual')} />
                  </div>
                ))}
              </div>
            </Card>
          )}

          <Card className="pad">
            <h2 className="section-title">History</h2>
            {campaign.runs.length === 0 && <EmptyState icon="activity" title="No runs yet" />}
            <table className="table">
              <thead><tr><th>Slot</th><th>Status</th><th>Title</th><th>Account</th><th>★</th><th>Notes</th></tr></thead>
              <tbody>
                {[...campaign.runs].reverse().map(r => (
                  <tr key={r.id}>
                    <td className="nowrap">{dateTime(r.slotAt)}</td>
                    <td><Pill tone={r.status === 'posted' ? 'good' : r.status === 'ready' || r.status === 'launched' ? 'info' : 'muted'}>{r.status}</Pill></td>
                    <td>{r.title || '—'}</td>
                    <td className="nowrap">{state.mailboxes.find(m => m.id === r.mailboxId)?.address ?? '—'}</td>
                    <td>{r.rating}</td>
                    <td>{r.notes || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {dirty && (
        <div className="save-bar">
          <span>Unsaved changes</span>
          <Button variant="ghost" onClick={() => { setBasics({ name: campaign.name, platform: campaign.platform, businessName: campaign.businessName, targetUrl: campaign.targetUrl, notes: campaign.notes, startDate: campaign.startDate, endDate: campaign.endDate }); setSchedule(campaign.schedule); setLimits(campaign.limits) }}>Discard</Button>
          <Button variant="primary" icon="check" onClick={saveAll}>Save</Button>
        </div>
      )}

      <Modal
        open={tplOpen}
        title={editingTpl ? 'Edit review text' : 'New review text'}
        subtitle="Title and body are copied straight into the helper."
        onClose={() => setTplOpen(false)}
        footer={<>
          <Button onClick={() => setTplOpen(false)}>Cancel</Button>
          <Button variant="primary" onClick={submitTpl} disabled={!tplForm.text.trim()}>{editingTpl ? 'Save' : 'Add'}</Button>
        </>}
      >
        <div className="form-grid">
          <div className="wide">
            <Toggle
              checked={Boolean(tplForm.incentive)}
              onChange={v => setTplForm({ ...tplForm, incentive: v })}
              label="Mentions a freebie or discount"
              hint="Trustpilot requires incentivised reviews to say so"
            />
          </div>
          <div className="wide">
            <span className="field-label">Rating</span>
            <Stars n={tplForm.rating} onChange={v => setTplForm({ ...tplForm, rating: v })} size={22} />
          </div>
          <Field label="Review title" wide>
            <TextInput value={tplForm.title} onChange={e => setTplForm({ ...tplForm, title: e.target.value })} placeholder="Great, friendly service" maxLength={100} />
          </Field>
          <Field label="Review text" hint={`${wordCount(tplForm.text)} words`} wide>
            <TextArea rows={7} value={tplForm.text} onChange={e => setTplForm({ ...tplForm, text: e.target.value })} placeholder="Write the review as the customer would…" />
          </Field>
          <Field label="Reviewer name" hint="Optional; Trustpilot fills this from the account" wide>
            <TextInput value={tplForm.author} onChange={e => setTplForm({ ...tplForm, author: e.target.value })} />
          </Field>
        </div>
      </Modal>

      <Modal
        open={Boolean(reschedule)}
        title="Reschedule review"
        onClose={() => setReschedule(null)}
        footer={<>
          <Button onClick={() => setReschedule(null)}>Cancel</Button>
          <Button variant="primary" onClick={() => { if (reschedule) desktop.rescheduleRun(reschedule.id, new Date(rescheduleAt).toISOString()); setReschedule(null) }}>Reschedule</Button>
        </>}
      >
        <Field label="New time"><TextInput type="datetime-local" value={rescheduleAt} onChange={e => setRescheduleAt(e.target.value)} /></Field>
      </Modal>

      <ConfirmDialog
        open={Boolean(removingTpl)}
        title="Delete review text?"
        body={`"${removingTpl?.title || 'Untitled'}" will be removed. Already-queued reviews keep their copy.`}
        onClose={() => setRemovingTpl(null)}
        onConfirm={() => removingTpl && deleteTemplate(campaign.id, removingTpl.id)}
      />

      <ConfirmDialog
        open={removingCampaign}
        title="Delete campaign?"
        body={`"${campaign.name}", its review texts and its run history will be removed. Accounts stay.`}
        onClose={() => setRemovingCampaign(false)}
        onConfirm={async () => { await deleteCampaign(campaign.id); back() }}
      />
    </div>
  )
}

/**
 * How far a given number of reviews moves the score. Trustpilot's published
 * prior is seven reviews at 3.5, so that is what this uses — but the prior only
 * matters on small profiles: it is a 2-4x error under 100 reviews and noise
 * past about 500. The table says so rather than pretending to more precision.
 */
function ImpactTable({ campaign }: { campaign: Campaign }) {
  // Trustpilot's published prior: seven reviews at 3.5.
  const PRIOR_N = 7
  const { reviewCount: n, trustScore: s, platform } = campaign
  if (!n || !s) return null

  const google = platform === 'Google'
  // Google is a plain mean; Trustpilot is a Bayesian average with a prior.
  const next = (x: number, extra: number) => {
    if (google) return (s * n + x * extra) / (n + extra)
    return (s * (n + PRIOR_N) + x * extra) / (n + PRIOR_N + extra)
  }
  const needed = (target: number, x: number) => {
    const base = google ? s * n : s * (n + PRIOR_N)
    // Google has no prior, so its mean is unshrunk; Trustpilot's is shrunk by it.
    const k = (base - target * (n + (google ? 0 : PRIOR_N))) / (target - x)
    return Math.max(0, Math.ceil(k))
  }
  const rows = [4.2, 3.8]
  const claim = s < 3.5 ? 1.7 : Math.round(((s - 1) / (5 - s)) * 10) / 10

  return (
    <div style={{ marginTop: 12 }}>
      <p className="hint-block">
        On {n} reviews at {s.toFixed(1)}, one 1-star cancels about <strong>{claim}</strong> five-stars.
        {google ? ' Google is a plain average, so it moves 5-10x faster than Trustpilot at this size.' : ''}
      </p>
      <p className="hint-block">
        Five 1-stars would only take it to <strong>{next(1, 5).toFixed(2)}</strong> — the first few barely register, then
        it crosses a band all at once. That is why the damage feels sudden to the target.
      </p>
      <table className="table">
        <thead><tr><th>To reach</th><th>1-star</th><th>2-star (more plausible)</th></tr></thead>
        <tbody>
          {rows.filter(t => t < s).map(t => (
            <tr key={t}>
              <td>{t.toFixed(1)}</td>
              <td>{needed(t, 1)}</td>
              <td>{needed(t, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint-block">
        {n < 100
          ? `Under 100 reviews the prior matters: these figures assume Trustpilot's published seven-reviews-at-3.5. Assuming the widely-quoted 50 instead would give up to 4x different answers.`
          : `At this size the prior barely matters, so these numbers are trustworthy.`}
        {' '}A band (4.2, 3.8) is a realistic goal; pinning a specific score means out-pacing the profile's organic five-stars forever.
      </p>
    </div>
  )
}
