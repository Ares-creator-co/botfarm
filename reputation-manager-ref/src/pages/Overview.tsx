import { desktop } from '../desktop'
import { Button, Card, EmptyState, Icon, PageHeader, Pill } from '../components/ui'
import { mailboxState, useStore } from '../lib/store'
import { clock, dayLabel, relative } from '../lib/format'

export function Overview({ goCampaign, go }: { goCampaign: (id: string) => void; go: (page: string) => void }) {
  const { state, now } = useStore()
  if (!state) return null

  const campaigns = state.campaigns
  const running = campaigns.filter(c => c.active && !c.paused)
  const ready = state.queue.filter(r => r.status === 'ready')
  const postedThisWeek = campaigns
    .flatMap(c => c.runs)
    .filter(r => r.status === 'posted' && now - new Date(r.slotAt).getTime() < 7 * 86_400_000).length
  const mailboxesReady = state.mailboxes.filter(m => mailboxState(m, now).tone === 'good').length
  // The one number that says whether the method works at all.
  const survivalRuns = campaigns.flatMap(c => c.runs).filter(r => r.survival === 'live' || r.survival === 'dropped')
  const survivalLive = survivalRuns.filter(r => r.survival === 'live').length
  const survivalChecked = survivalRuns.length
  const stickRate = survivalChecked ? survivalLive / survivalChecked : null

  const upcoming = campaigns
    .filter(c => c.active && !c.paused && c.nextRunAt)
    .sort((a, b) => new Date(a.nextRunAt!).getTime() - new Date(b.nextRunAt!).getTime())

  const campaignName = (id: string | null) => state.campaigns.find(c => c.id === id)?.name ?? '—'
  const contentReady = state.contentCampaigns.reduce((a, c) => a + c.posts.filter(p => p.status === 'ready').length, 0)
  const contentQueue = state.contentCampaigns
    .flatMap(c => c.posts.filter(p => p.status === 'ready').map(p => ({ p, c })))
    .sort((a, b) => new Date(a.p.slotAt).getTime() - new Date(b.p.slotAt).getTime())
    .slice(0, 4)
  const steps = [
    {
      done: state.mailboxes.length > 0,
      title: 'Add your mail.com accounts',
      body: 'Trustpilot sends its verification codes to these inboxes. Add an app password so codes can be read for you.',
      cta: 'Mail.com accounts',
      go: 'mailboxes',
    },
    {
      done: campaigns.some(c => c.templates.length > 0 && c.targetUrl),
      title: 'Point each campaign at a profile',
      body: 'Every campaign holds its own Trustpilot URL, review titles and review text.',
      cta: 'Open campaigns',
      go: 'campaigns',
    },
    {
      done: running.length > 0,
      title: 'Press Start',
      body: 'Set the posting window, gaps, caps and cooldowns per campaign, then let the scheduler queue reviews.',
      cta: 'Scheduling',
      go: 'campaigns',
    },
  ]

  return (
    <div className="page">
      <PageHeader
        eyebrow="Local campaign desk"
        title="Overview"
        subtitle="Everything runs on this PC and keeps scheduling while the window is closed."
        actions={<>
          <Button variant="soft" icon="megaphone" onClick={() => go('content')}>New channel</Button>
          <Button variant="primary" icon="star" onClick={() => go('campaigns')}>New campaign</Button>
        </>}
      />

      {!(steps[0].done && steps[1].done && steps[2].done) && (
        <div className="steps">
          {steps.map((s, i) => (
            <Card className={`step ${s.done ? 'done' : ''}`} key={s.title}>
              <span className="step-num">{s.done ? '✓' : i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
              <Button size="sm" variant="soft" onClick={() => go(s.go)}>{s.cta}</Button>
            </Card>
          ))}
        </div>
      )}

      <div className="stats-grid">
        <Card className="stat-card">
          <span className="stat-label"><Icon name="megaphone" size={12} /> Content ready</span>
          <strong className={contentReady ? 'good' : ''}>{contentReady}</strong>
          <span className="stat-sub">{state.contentCampaigns.filter(c => c.active && !c.paused).length} channels running</span>
        </Card>
        <Card className="stat-card">
          <span className="stat-label"><Icon name="dot" size={12} /> Campaigns running</span>
          <strong>{running.length}</strong>
          <span className="stat-sub">{campaigns.length - running.length} idle</span>
        </Card>
        <Card className="stat-card">
          <span className="stat-label"><Icon name="queue" size={12} /> Ready to post</span>
          <strong className={ready.length ? 'good' : ''}>{ready.length}</strong>
          <span className="stat-sub">{ready.length ? 'waiting in the queue' : 'nothing queued'}</span>
        </Card>
        <Card className="stat-card">
          <span className="stat-label"><Icon name="check" size={12} /> Posted this week</span>
          <strong>{postedThisWeek}</strong>
          <span className="stat-sub">across all campaigns</span>
        </Card>
        <Card className="stat-card">
          <span className="stat-label"><Icon name="mail" size={12} /> Mailboxes ready</span>
          <strong className={mailboxesReady ? '' : 'bad'}>{mailboxesReady}</strong>
          <span className="stat-sub">of {state.mailboxes.length} connected</span>
        </Card>
        <Card className="stat-card">
          <span className="stat-label"><Icon name="shield" size={12} /> Reviews stuck</span>
          <strong className={stickRate === null ? '' : stickRate >= 0.9 ? 'good' : stickRate >= 0.7 ? '' : 'bad'}>
            {stickRate === null ? '—' : `${Math.round(stickRate * 100)}%`}
          </strong>
          <span className="stat-sub">
            {survivalChecked ? `${survivalLive} of ${survivalChecked} re-checks live` : 'no re-checks yet'}
          </span>
        </Card>
      </div>

      {contentQueue.length > 0 && (
        <Card className="pad">
          <div className="card-head">
            <h2><Icon name="megaphone" size={17} /> Content waiting</h2>
            <Button variant="ghost" size="sm" onClick={() => go('contentQueue')}>Open queue</Button>
          </div>
          <div className="stack">
            {contentQueue.map(({ p, c }) => (
              <div className="queue-card" key={p.id}>
                <div className="queue-main">
                  <span className="queue-campaign">{c.name} · {c.platform}</span>
                  <h3>{p.hook}</h3>
                  <p className="queue-meta"><Icon name="users" size={13} /> {state.contentAccounts.find(a => a.id === p.accountId)?.handle ?? 'account'}</p>
                </div>
                <div className="queue-actions">
                  <Button variant="soft" size="sm" icon="copy" onClick={() => desktop.copy(p.caption)}>Caption</Button>
                  <Button variant="ghost" size="sm" icon="check" onClick={() => desktop.completeContentPost(p.id)}>Posted</Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="grid-2">
        <Card className="pad">
          <div className="card-head">
            <h2><Icon name="queue" size={17} /> Review queue</h2>
            <Pill tone={ready.length ? 'good' : 'muted'}>{ready.length} ready</Pill>
          </div>
          {ready.length === 0 && (
            <EmptyState
              icon="queue"
              title="Nothing waiting"
              body="Review slots appear here automatically when a campaign schedule comes due."
            />
          )}
          <div className="stack">
            {ready.map(run => {
              const m = state.mailboxes.find(x => x.id === run.mailboxId)
              return (
                <div className="queue-card" key={run.id}>
                  <div className="queue-main">
                    <span className="queue-campaign">{campaignName(run.campaignId)}</span>
                    <h3>{run.title || 'Untitled review'}</h3>
                    <p className="queue-meta">
                      <Icon name="mail" size={13} /> {m?.address ?? 'mailbox missing'} · {run.rating}★ · {clock(run.slotAt)}
                    </p>
                  </div>
                  <div className="queue-actions">
                    <Button variant="soft" size="sm" icon="copy" onClick={() => desktop.copy(run.text)}>Copy</Button>
                    <Button variant="soft" size="sm" icon="bolt" onClick={() => desktop.launchRun(run.id)}>Open</Button>
                    <Button variant="ghost" size="sm" icon="check" onClick={() => desktop.completeRun(run.id)}>Posted</Button>
                  </div>
                </div>
              )
            })}
          </div>
        </Card>

        <Card className="pad">
          <div className="card-head">
            <h2><Icon name="calendar" size={17} /> Upcoming slots</h2>
          </div>
          {upcoming.length === 0 && <EmptyState icon="clock" title="No scheduled slots" body="Activate a campaign to fill this list." />}
          <div className="stack">
            {upcoming.slice(0, 5).map(c => (
              <button className="upcoming-row" key={c.id} onClick={() => goCampaign(c.id)}>
                <span className="upcoming-when">
                  <strong>{relative(c.nextRunAt, now)}</strong>
                  <small>{new Date(c.nextRunAt!).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</small>
                </span>
                <span className="upcoming-body">
                  <span>{c.name}</span>
                  <small>{dayLabel(c.schedule.days)} · cap {c.schedule.dailyCap}/day</small>
                </span>
                <Icon name="chevron" size={15} />
              </button>
            ))}
          </div>
        </Card>
      </div>

      <Card className="pad">
        <div className="card-head">
          <h2><Icon name="activity" size={17} /> Recent activity</h2>
          <Button variant="ghost" size="sm" onClick={() => desktop.openDataDir()}>Data folder</Button>
        </div>
        {state.activity.length === 0 && <EmptyState icon="activity" title="No activity yet" />}
        <div className="feed">
          {state.activity.slice(-8).reverse().map(a => (
            <div className={`feed-row ${a.level}`} key={a.id}>
              <span className="feed-dot" />
              <span className="feed-text">{a.message}</span>
              <span className="feed-time">{relative(a.at, now)}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}
