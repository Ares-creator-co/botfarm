import { desktop } from '../desktop'
import { Button, Card, EmptyState, Icon, PageHeader, Pill, useToast } from '../components/ui'
import { useStore } from '../lib/store'
import { clock, relative } from '../lib/format'

export function ContentQueue() {
  const { state, now } = useStore()
  const toast = useToast()
  if (!state) return null

  const ready = state.contentCampaigns
    .flatMap(c => c.posts.filter(p => p.status === 'ready').map(p => ({ p, c })))
    .sort((a, b) => new Date(a.p.slotAt).getTime() - new Date(b.p.slotAt).getTime())

  const recent = state.contentCampaigns
    .flatMap(c => c.posts.filter(p => p.status === 'posted' || p.status === 'skipped').map(p => ({ p, c })))
    .sort((a, b) => new Date(b.p.doneAt ?? b.p.slotAt).getTime() - new Date(a.p.doneAt ?? a.p.slotAt).getTime())
    .slice(0, 8)

  return (
    <div className="page">
      <PageHeader
        eyebrow="Content desk"
        title="Content queue"
        subtitle="Every channel's ready posts in time order. Copy the caption, post from the account, mark it done."
      />

      {ready.length === 0 && (
        <EmptyState icon="queue" title="Content queue is empty" body="Start a channel that has media and variants, and slots will fill inside its window." />
      )}

      <div className="stack">
        {ready.map(({ p, c }) => {
          const account = state.contentAccounts.find(a => a.id === p.accountId)
          return (
            <Card className="queue-full" key={p.id}>
              <div className="queue-full-head">
                <span>
                  <Pill tone="good" dot>{clock(p.slotAt)}</Pill>
                  <span className="queue-full-campaign">{c.name}</span>
                </span>
                <span className="queue-full-mail"><Icon name="users" size={14} /> {account?.handle ?? 'account gone'}</span>
              </div>
              <h3>{p.hook}</h3>
              <p>{p.caption}</p>
              <div className="queue-full-foot">
                <span className="run-meta">{c.platform}</span>
                <div className="row-end">
                  <Button size="sm" variant="ghost" icon="copy" onClick={() => { desktop.copy(p.caption); toast('Caption copied', 'success') }}>Caption</Button>
                  {account?.profilePath && <Button size="sm" variant="ghost" icon="bolt" onClick={() => desktop.openAsset(account.profilePath)}>Profile</Button>}
                  <Button size="sm" variant="ghost" icon="x" onClick={() => desktop.skipContentPost(p.id)}>Skip</Button>
                  <Button size="sm" variant="success" icon="check" onClick={() => { desktop.completeContentPost(p.id); toast('Marked posted', 'success') }}>Posted</Button>
                </div>
              </div>
            </Card>
          )
        })}
      </div>

      <Card className="pad">
        <div className="card-head"><h2><Icon name="clock" size={17} /> Recently posted</h2></div>
        {recent.length === 0 && <p className="hint-block">Nothing yet.</p>}
        <div className="feed">
          {recent.map(({ p, c }) => (
            <div className={`feed-row ${p.status === 'posted' ? 'success' : 'warn'}`} key={p.id}>
              <span className="feed-dot" />
              <span className="feed-text">{p.status === 'posted' ? 'Posted' : 'Skipped'} “{p.hook}” · {c.name}</span>
              <span className="feed-time">{p.doneAt ? relative(p.doneAt, now) : '—'}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}
