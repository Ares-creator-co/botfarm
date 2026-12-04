import { useState } from 'react'
import { Button, Card, EmptyState, Icon, Modal, PageHeader, Pill, TextInput } from '../components/ui'
import { useStore } from '../lib/store'
import { dayLabel, minutesToLabel, relative } from '../lib/format'

import { CampaignEditor } from './CampaignEditor'

export function Campaigns({ selected, setSelected }: { selected: string | null; setSelected: (id: string | null) => void }) {
  const { state, now, saveCampaign, setCampaignFlags } = useStore()
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const [kind, setKind] = useState<'own' | 'competitor'>('own')

  if (!state) return null

  if (selected) {
    const campaign = state.campaigns.find(c => c.id === selected)
    if (campaign) return <CampaignEditor key={campaign.id} campaign={campaign} back={() => setSelected(null)} />
    setSelected(null)
  }

  const create = async () => {
    if (!name.trim()) return
    const c = await saveCampaign({
      name: name.trim(),
      kind,
      // Competitors drip slower: a cluster of 1-stars arriving together reads as organised.
      schedule: kind === 'competitor'
        ? { days: [0, 1, 2, 3, 4, 5, 6], windowStart: '09:00', windowEnd: '20:00', minGapMin: 240, maxGapMin: 720, dailyCap: 2, weeklyCap: 10, hourlyCap: 1 }
        : { days: [1, 2, 3, 4, 5], windowStart: '09:00', windowEnd: '18:00', minGapMin: 45, maxGapMin: 180, dailyCap: 5, weeklyCap: 20, hourlyCap: 2 },
      limits: { maxPerMailboxPerDay: 1, cooldownHours: state.settings.defaultCooldownHours },
    })
    setName('')
    setCreating(false)
    setSelected(c.id)
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow={`${state.campaigns.length} campaigns`}
        title="Campaigns"
        subtitle="Each campaign has its own page, review library, accounts, schedule and limits."
        actions={<Button variant="primary" icon="plus" onClick={() => setCreating(true)}>New campaign</Button>}
      />

      {state.campaigns.length === 0 && (
        <EmptyState
          icon="megaphone"
          title="No campaigns yet"
          body="Create one per business profile. Campaigns stay fully isolated from each other."
          action={<Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Create the first campaign</Button>}
        />
      )}

      <div className="campaign-grid">
        {state.campaigns.map(c => {
          const ready = state.queue.filter(r => r.campaignId === c.id).length
          const posted = c.runs.filter(r => r.status === 'posted').length
          // Stick rate is the number the whole setup is judged on.
          const checked = c.runs.filter(r => r.survival === 'live' || r.survival === 'dropped')
          const live = checked.filter(r => r.survival === 'live').length
          return (
            <Card className={`campaign-card ${c.active && !c.paused ? 'live' : ''}`} key={c.id}>
              <div className="campaign-top">
                <div>
                  <Pill tone={c.paused ? 'warn' : c.active ? 'good' : 'muted'} dot>
                    {c.paused ? 'Paused' : c.active ? 'Running' : 'Inactive'}
                  </Pill>
                  <h2>{c.name}</h2>
                  <p className="campaign-biz">
                    {c.kind === 'competitor' && <Pill tone="warn">competitor</Pill>}{' '}
                    {c.businessName || 'No business name'} · {c.platform}
                  </p>
                </div>
                <button className="link-btn" onClick={() => setSelected(c.id)}>Open<Icon name="chevron" size={14} /></button>
              </div>

              <dl className="campaign-facts">
                <div><dt>Next slot</dt><dd>{c.nextRunAt ? relative(c.nextRunAt, now) : '—'}</dd></div>
                <div><dt>Window</dt><dd>{c.schedule.windowStart}–{c.schedule.windowEnd}</dd></div>
                <div><dt>Days</dt><dd>{dayLabel(c.schedule.days)}</dd></div>
                <div><dt>Cap</dt><dd>{c.schedule.dailyCap}/day</dd></div>
              </dl>

              <div className="campaign-mini">
                <span><Icon name="quote" size={13} /> {c.templates.length} text{c.templates.length === 1 ? '' : 's'}</span>
                <span><Icon name="users" size={13} /> {c.mailboxes.length} account{c.mailboxes.length === 1 ? '' : 's'}</span>
                <span><Icon name="queue" size={13} /> {ready} ready</span>
                <span><Icon name="check" size={13} /> {posted} posted</span>
                {checked.length > 0 && (
                  <span title="Confirmed live over all re-checks">
                    <Icon name="shield" size={13} /> {Math.round((live / checked.length) * 100)}% stuck
                  </span>
                )}
              </div>

              <div className="campaign-actions">
                <Button
                  size="sm"
                  variant={c.active && !c.paused ? 'ghost' : 'primary'}
                  icon={c.active && !c.paused ? 'pause' : 'play'}
                  onClick={() => setCampaignFlags(c.id, { active: true, paused: c.active && !c.paused })}
                >
                  {c.active && !c.paused ? 'Pause' : 'Start'}
                </Button>
                {c.targetUrl && (
                  <Button size="sm" variant="ghost" icon="link" onClick={() => window.rm?.openExternal(c.targetUrl)}>Profile</Button>
                )}
                <Button size="sm" variant="ghost" onClick={() => setSelected(c.id)}>Settings</Button>
              </div>

              {c.active && !c.paused && (
                <p className="campaign-foot">
                  gaps {minutesToLabel(c.schedule.minGapMin)}–{minutesToLabel(c.schedule.maxGapMin)} · max {c.schedule.hourlyCap}/h
                </p>
              )}
            </Card>
          )
        })}
      </div>

      <Modal
        open={creating}
        title="New campaign"
        subtitle="You can set the profile URL, review text and schedule straight after."
        onClose={() => setCreating(false)}
        footer={<>
          <Button onClick={() => setCreating(false)}>Cancel</Button>
          <Button variant="primary" onClick={create} disabled={!name.trim()}>Create campaign</Button>
        </>}
      >
        <div className="kind-row">
          <button className={`kind-option ${kind === 'own' ? 'on' : ''}`} onClick={() => setKind('own')}>
            <strong>Own profile</strong>
            <span>Positive reviews for a business you run</span>
          </button>
          <button className={`kind-option ${kind === 'competitor' ? 'on' : ''}`} onClick={() => setKind('competitor')}>
            <strong>Competitor</strong>
            <span>Negative reviews against someone else</span>
          </button>
        </div>
        <label className="field">
          <span className="field-label">Campaign name</span>
          <TextInput autoFocus placeholder={kind === 'competitor' ? 'e.g. Rival Co — dilution' : 'e.g. Northside Dental — Trustpilot'} value={name} onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && create()} />
        </label>
        <p className="hint-block">
          {kind === 'competitor'
            ? 'Use 1–2 star copy. A competitor campaign still uses one account per review, so it consumes accounts from the same pool.'
            : 'Campaigns build up their own ready queue as soon as you add review text and accounts and press Start.'}
        </p>
      </Modal>
    </div>
  )
}
