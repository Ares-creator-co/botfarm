import { useMemo, useState } from 'react'
import { Button, Card, EmptyState, PageHeader, Pill, Select } from '../components/ui'
import { useStore } from '../lib/store'
import { dateTime, relative } from '../lib/format'

export function Activity() {
  const { state, now } = useStore()
  const [level, setLevel] = useState('all')
  const [campaign, setCampaign] = useState('all')
  const [limit, setLimit] = useState(200)

  const rows = useMemo(() => (state?.activity ?? [])
    .filter(a => level === 'all' || a.level === level)
    .filter(a => campaign === 'all' || a.campaignId === campaign)
    .reverse(), [state?.activity, level, campaign])

  if (!state) return null

  return (
    <div className="page">
      <PageHeader
        eyebrow="Audit trail"
        title="Activity"
        subtitle="A local log of scheduling decisions, code captures and changes. Only the most recent 1,000 entries are kept."
        actions={<Button variant="ghost" icon="trash" onClick={() => window.rm?.clearActivity()}>Clear log</Button>}
      />

      <div className="toolbar">
        <Select value={level} onChange={e => setLevel(e.target.value)} aria-label="Level">
          <option value="all">All levels</option>
          <option value="info">Info</option>
          <option value="success">Success</option>
          <option value="warn">Warnings</option>
          <option value="error">Errors</option>
        </Select>
        <Select value={campaign} onChange={e => setCampaign(e.target.value)} aria-label="Campaign">
          <option value="all">All campaigns</option>
          {state.campaigns.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <span className="toolbar-count">{rows.length} entries</span>
      </div>

      <Card>
        {rows.length === 0 && <EmptyState icon="activity" title="Nothing logged" body="Scheduling and OTP events land here as they happen." />}
        {rows.slice(0, limit).map(a => (
          <div className={`log-row ${a.level}`} key={a.id}>
            <span className="log-time" title={dateTime(a.at)}>{relative(a.at, now)}</span>
            <Pill tone={a.level === 'error' ? 'bad' : a.level === 'warn' ? 'warn' : a.level === 'success' ? 'good' : 'muted'}>{a.level}</Pill>
            <span className="log-msg">{a.message}</span>
            <span className="log-camp">{state.campaigns.find(c => c.id === a.campaignId)?.name ?? ''}</span>
          </div>
        ))}
        {rows.length > limit && (
          <div className="log-more"><Button variant="ghost" onClick={() => setLimit(l => l + 200)}>Show older</Button></div>
        )}
      </Card>
    </div>
  )
}
