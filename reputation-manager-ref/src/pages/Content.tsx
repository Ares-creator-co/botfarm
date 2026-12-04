import { useState } from 'react'
import { Button, Card, EmptyState, Icon, Modal, PageHeader, Pill, TextInput } from '../components/ui'
import { useStore } from '../lib/store'
import { relative } from '../lib/format'
import { ContentEditor } from './ContentEditor'

export function Content({ selected, setSelected }: { selected: string | null; setSelected: (id: string | null) => void }) {
  const { state, now, saveContentCampaign } = useStore()
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')

  if (!state) return null

  if (selected) {
    const campaign = state.contentCampaigns.find(c => c.id === selected)
    if (campaign) return <ContentEditor key={campaign.id} campaign={campaign} back={() => setSelected(null)} />
    setSelected(null)
  }

  const create = async () => {
    if (!name.trim()) return
    const c = await saveContentCampaign({ name: name.trim() })
    setName('')
    setCreating(false)
    setSelected(c.id)
  }

  const allPosts = state.contentCampaigns.flatMap(c => c.posts)
  const ready = allPosts.filter(p => p.status === 'ready').length
  const posted = allPosts.filter(p => p.status === 'posted').length
  const views = state.contentCampaigns.flatMap(c => c.variants).reduce((a, v) => a + v.metric.views, 0)

  return (
    <div className="page">
      <PageHeader
        eyebrow={`${state.contentCampaigns.length} channels`}
        title="Content"
        subtitle="Library in, variants out, spread across social accounts. Performance feeds back into what gets repeated."
        actions={<Button variant="primary" icon="plus" onClick={() => setCreating(true)}>New channel</Button>}
      />

      <div className="stats-grid">
        <Card className="stat-card"><span className="stat-label"><Icon name="megaphone" size={12} /> Ready to post</span><strong className={ready ? 'good' : ''}>{ready}</strong><span className="stat-sub">in the content queue</span></Card>
        <Card className="stat-card"><span className="stat-label"><Icon name="check" size={12} /> Posted</span><strong>{posted}</strong><span className="stat-sub">across all channels</span></Card>
        <Card className="stat-card"><span className="stat-label"><Icon name="users" size={12} /> Accounts</span><strong>{state.contentAccounts.length}</strong><span className="stat-sub">{state.contentAccounts.filter(a => a.status === 'ready').length} ready</span></Card>
        <Card className="stat-card"><span className="stat-label"><Icon name="activity" size={12} /> Reported views</span><strong>{views.toLocaleString()}</strong><span className="stat-sub">all variants</span></Card>
      </div>

      {state.contentCampaigns.length === 0 && (
        <EmptyState
          icon="megaphone"
          title="No channels yet"
          body="A channel is one profile's content operation: its own library, variant pool, accounts and schedule."
          action={<Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Create a channel</Button>}
        />
      )}

      <div className="campaign-grid">
        {state.contentCampaigns.map(c => {
          const cReady = c.posts.filter(p => p.status === 'ready').length
          const cPosted = c.posts.filter(p => p.status === 'posted').length
          const cViews = c.variants.reduce((a, v) => a + v.metric.views, 0)
          return (
            <Card className={`campaign-card ${c.active && !c.paused ? 'live' : ''}`} key={c.id}>
              <div className="campaign-top">
                <div>
                  <Pill tone={c.paused ? 'warn' : c.active ? 'good' : 'muted'} dot>
                    {c.paused ? 'Paused' : c.active ? 'Running' : 'Inactive'}
                  </Pill>
                  <h2>{c.name}</h2>
                  <p className="campaign-biz">{c.platform} · {c.assets.length} assets · {c.variants.length} variants</p>
                </div>
                <button className="link-btn" onClick={() => setSelected(c.id)}>Open<Icon name="chevron" size={14} /></button>
              </div>
              <dl className="campaign-facts">
                <div><dt>Next slot</dt><dd>{c.nextRunAt ? relative(c.nextRunAt, now) : '—'}</dd></div>
                <div><dt>Window</dt><dd>{c.schedule.windowStart}–{c.schedule.windowEnd}</dd></div>
                <div><dt>Cap</dt><dd>{c.schedule.dailyCap}/day</dd></div>
                <div><dt>Accounts</dt><dd>{c.accounts.length || 'all'}</dd></div>
              </dl>
              <div className="campaign-mini">
                <span><Icon name="queue" size={13} /> {cReady} ready</span>
                <span><Icon name="check" size={13} /> {cPosted} posted</span>
                <span><Icon name="activity" size={13} /> {cViews.toLocaleString()} views</span>
              </div>
              <div className="campaign-actions">
                <Button size="sm" variant="ghost" onClick={() => setSelected(c.id)}>Open channel</Button>
              </div>
            </Card>
          )
        })}
      </div>

      <Modal
        open={creating}
        title="New content channel"
        onClose={() => setCreating(false)}
        footer={<>
          <Button onClick={() => setCreating(false)}>Cancel</Button>
          <Button variant="primary" onClick={create} disabled={!name.trim()}>Create</Button>
        </>}
      >
        <label className="field">
          <span className="field-label">Channel name</span>
          <TextInput autoFocus value={name} onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && create()} placeholder="UK Peptide Lab — TikTok" />
        </label>
        <p className="hint-block">The platform is set on the channel page, with its library and accounts.</p>
      </Modal>
    </div>
  )
}
