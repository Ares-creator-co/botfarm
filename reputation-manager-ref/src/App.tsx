import { useEffect, useMemo, useState } from 'react'
import { Icon, ToastHost } from './components/ui'
import { StoreProvider, useStore } from './lib/store'
import { Overview } from './pages/Overview'
import { Mailboxes } from './pages/Mailboxes'
import { Campaigns } from './pages/Campaigns'
import { Queue } from './pages/Queue'
import { Activity } from './pages/Activity'
import { Settings } from './pages/Settings'
import { Proxies } from './pages/Proxies'
import { Playbook } from './pages/Playbook'
import { Content } from './pages/Content'
import { ContentEditor } from './pages/ContentEditor'
import { ContentAccounts } from './pages/ContentAccounts'
import { ContentQueue } from './pages/ContentQueue'

type Page = 'overview' | 'queue' | 'campaigns' | 'mailboxes' | 'proxies' | 'playbook'
  | 'content' | 'contentQueue' | 'contentAccounts' | 'activity' | 'settings'

const NAV: { id: Page; label: string; icon: string; group: string }[] = [
  { id: 'overview', label: 'Overview', icon: 'dashboard', group: 'Desk' },
  { id: 'queue', label: 'Review queue', icon: 'queue', group: 'Reviews' },
  { id: 'campaigns', label: 'Campaigns', icon: 'star', group: 'Reviews' },
  { id: 'mailboxes', label: 'Mailbox pool', icon: 'mail', group: 'Reviews' },
  { id: 'content', label: 'Channels', icon: 'megaphone', group: 'Content' },
  { id: 'contentQueue', label: 'Content queue', icon: 'queue', group: 'Content' },
  { id: 'contentAccounts', label: 'Social accounts', icon: 'users', group: 'Content' },
  { id: 'proxies', label: 'Proxies', icon: 'key', group: 'Infrastructure' },
  { id: 'playbook', label: 'Playbook', icon: 'shield', group: 'Infrastructure' },
  { id: 'activity', label: 'Activity', icon: 'activity', group: 'Infrastructure' },
  { id: 'settings', label: 'Settings', icon: 'settings', group: 'Infrastructure' },
]

function Shell() {
  const { state, info, ready } = useStore()
  const [page, setPage] = useState<Page>('overview')
  const [selectedCampaign, setSelectedCampaign] = useState<string | null>(null)
  const [selectedChannel, setSelectedChannel] = useState<string | null>(null)
  const [theme, setTheme] = useState(() => localStorage.getItem('monster.theme') ?? 'system')
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('monster.collapsed') === '1')

  useEffect(() => {
    localStorage.setItem('monster.theme', theme)
    const root = document.documentElement
    if (theme === 'system') root.removeAttribute('data-theme')
    else root.setAttribute('data-theme', theme)
  }, [theme])

  useEffect(() => { localStorage.setItem('monster.collapsed', collapsed ? '1' : '0') }, [collapsed])

  const go = (p: string) => {
    setPage(p as Page)
    if (p !== 'campaigns') setSelectedCampaign(null)
    if (p !== 'content') setSelectedChannel(null)
  }

  const openCampaign = (id: string) => { setSelectedCampaign(id); setPage('campaigns') }

  const reviewReady = state?.queue.length ?? 0
  const contentReady = state?.contentCampaigns.reduce((a, c) => a + c.posts.filter(p => p.status === 'ready').length, 0) ?? 0

  const groups = useMemo(() => {
    const map = new Map<string, typeof NAV>()
    for (const item of NAV) map.set(item.group, [...(map.get(item.group) ?? []), item])
    return [...map.entries()]
  }, [])

  const counts: Partial<Record<Page, number>> = { queue: reviewReady, contentQueue: contentReady }
  const title = NAV.find(n => n.id === page)?.label ?? ''
  const hideCrumb = page === 'overview' || page === 'campaigns' || page === 'content'

  return (
    <div className={`shell ${collapsed ? 'rail' : ''}`}>
      <aside className="sidebar">
        <div className="brand">
          <span className="logo"><Icon name="bolt" size={19} /></span>
          {!collapsed && (
            <span className="brand-text">
              <strong>Monster</strong>
              <small>content &amp; reputation farm</small>
            </span>
          )}
        </div>

        <button className="collapse" onClick={() => setCollapsed(c => !c)} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          <Icon name={collapsed ? 'chevron' : 'back'} size={15} />
        </button>

        <nav className="nav">
          {groups.map(([group, items]) => (
            <div className="nav-group" key={group}>
              {!collapsed && <span className="nav-label">{group}</span>}
              {items.map(item => (
                <button key={item.id} data-nav={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => go(item.id)} title={item.label}>
                  <Icon name={item.icon} size={17} />
                  {!collapsed && <span>{item.label}</span>}
                  {(counts[item.id] ?? 0) > 0 && <em className="nav-count">{counts[item.id]}</em>}
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="side-foot">
          {!collapsed && (
            <div className="tray-note">
              <Icon name="shield" size={15} />
              <p><strong>Runs locally</strong>Closing hides to the tray, so schedules keep firing.</p>
            </div>
          )}
          <span className="version">v{info?.version ?? '—'}</span>
        </div>
      </aside>

      <main className="main">
        {!ready && <div className="boot">Loading local data…</div>}
        {ready && !state && (
          <div className="boot error">
            <h2>Data could not be loaded</h2>
            <p>The desktop bridge is not responding. Reopen the app from the desktop shortcut.</p>
          </div>
        )}
        {state && (
          <>
            {!hideCrumb && <div className="crumb top"><span>{title}</span></div>}
            {page === 'overview' && <Overview goCampaign={openCampaign} go={go} />}
            {page === 'queue' && <Queue />}
            {page === 'campaigns' && <Campaigns selected={selectedCampaign} setSelected={setSelectedCampaign} />}
            {page === 'mailboxes' && <Mailboxes />}
            {page === 'content' && (() => {
              const channel = selectedChannel ? state.contentCampaigns.find(c => c.id === selectedChannel) : null
              return channel
                ? <ContentEditor key={channel.id} campaign={channel} back={() => setSelectedChannel(null)} />
                : <Content selected={selectedChannel} setSelected={setSelectedChannel} />
            })()}
            {page === 'contentQueue' && <ContentQueue />}
            {page === 'contentAccounts' && <ContentAccounts />}
            {page === 'proxies' && <Proxies />}
            {page === 'playbook' && <Playbook />}
            {page === 'activity' && <Activity />}
            {page === 'settings' && <Settings go={go} theme={theme} setTheme={setTheme} />}
          </>
        )}
      </main>
    </div>
  )
}

export default function App() {
  return (
    <ToastHost>
      <StoreProvider>
        <Shell />
      </StoreProvider>
    </ToastHost>
  )
}
