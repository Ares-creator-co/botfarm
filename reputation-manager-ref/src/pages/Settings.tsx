import { useState } from 'react'
import { desktop } from '../desktop'
import { Button, Card, Field, Icon, PageHeader, TextInput, Toggle, useToast } from '../components/ui'
import { useStore } from '../lib/store'

export function Settings({ go, theme, setTheme }: { go: (page: string) => void; theme: string; setTheme: (t: string) => void }) {
  const { state, info, saveSettings, refresh } = useStore()
  const toast = useToast()
  const [otpMailbox, setOtpMailbox] = useState('')
  const [octoToken, setOctoToken] = useState(state?.settings.octoToken ?? '')
  const [bfPublic, setBfPublic] = useState(state?.settings.bytefulPublicKey ?? '')
  const [bfPrivate, setBfPrivate] = useState(state?.settings.bytefulPrivateKey ?? '')
  const [otp, setOtp] = useState<{ code: string | null; error?: string } | null>(null)
  const [checking, setChecking] = useState(false)

  if (!state) return null
  const s = state.settings

  const testInbox = async () => {
    if (!otpMailbox) return
    setChecking(true)
    try {
      const code = await desktop.fetchOtp(otpMailbox)
      setOtp(code ? { code } : { code: null, error: 'Connected, but no verification mail in the last 15 minutes.' })
    } catch (err) {
      setOtp({ code: null, error: (err as Error).message })
    } finally {
      setChecking(false)
    }
  }

  return (
    <div className="page narrow">
      <PageHeader eyebrow="This machine" title="Settings" subtitle="The app is local-only: data, schedule and the OTP reader all run on this PC." />

      <Card className="pad">
        <h2 className="section-title"><Icon name="sun" size={16} /> Appearance</h2>
        <div className="theme-row">
          {[
            { id: 'system', label: 'System', icon: 'dot' },
            { id: 'light', label: 'Light', icon: 'sun' },
            { id: 'dark', label: 'Dark', icon: 'moon' },
          ].map(t => (
            <button key={t.id} className={`theme-option ${theme === t.id ? 'on' : ''}`} onClick={() => setTheme(t.id)}>
              <Icon name={t.icon} size={18} /> {t.label}
            </button>
          ))}
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="shield" size={16} /> Desktop behaviour</h2>
        <div className="setting-list">
          <Toggle checked={s.runAtLogin} onChange={v => saveSettings({ runAtLogin: v })} label="Start with Windows" hint="Scheduling continues after a restart, minimized to the tray." />
          <Toggle checked={s.startMinimized} onChange={v => saveSettings({ startMinimized: v })} label="Open in the tray" hint="Launches without showing the window." />
          <Toggle checked={s.closeToTray} onChange={v => saveSettings({ closeToTray: v })} label="Keep running when closed" hint="Closing hides to the tray instead of quitting." />
          <Toggle checked={s.notifyOnReady} onChange={v => saveSettings({ notifyOnReady: v })} label="Desktop notification when a review is ready" />
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="key" size={16} /> Verification codes</h2>
        <p className="hint-block">Test the mail.com reader for an account. The result lands on the clipboard and in the OTP history.</p>
        <div className="inline-form">
          <select className="input" value={otpMailbox} onChange={e => setOtpMailbox(e.target.value)} aria-label="Account">
            <option value="">Choose an account…</option>
            {state.mailboxes.map(m => <option key={m.id} value={m.id}>{m.address}</option>)}
          </select>
          <Button variant="soft" icon="key" onClick={testInbox} disabled={!otpMailbox || checking}>{checking ? 'Checking…' : 'Test reader'}</Button>
        </div>
        {otp && (
          <div className={`result-box ${otp.code ? 'good' : 'bad'}`}>
            {otp.code ? <>Code <code>{otp.code}</code> copied to clipboard.</> : otp.error}
          </div>
        )}
        <p className="hint-block">
          If login is rejected, mail.com requires an app password: Settings → POP3/IMAP in the mail.com webmail.
          If no app password exists yet, the mailbox password is used.
        </p>
        <Button variant="ghost" onClick={() => go('mailboxes')}>Manage accounts</Button>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="bolt" size={16} /> Defaults for new campaigns</h2>
        <div className="form-grid">
          <Field label="Daily cap"><TextInput type="number" min={1} max={100} value={s.defaultDailyCap} onChange={e => saveSettings({ defaultDailyCap: Number(e.target.value) || 1 })} /></Field>
          <Field label="Cooldown hours"><TextInput type="number" min={0} max={168} value={s.defaultCooldownHours} onChange={e => saveSettings({ defaultCooldownHours: Number(e.target.value) || 0 })} /></Field>
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="key" size={16} /> Antidetect automation</h2>
        <p className="hint-block">
          Octo's local API authenticates through the signed-in desktop app, so keep Octo open and logged in. A token is
          optional here. The app uses the API to open profiles by id and falls back to launching Octo itself if it fails.
        </p>
        <Field label="Octo token (optional)">
          <TextInput type="password" value={octoToken} onChange={e => setOctoToken(e.target.value)}
            placeholder="paste token" />
        </Field>
        <div className="btn-row">
          <Button variant="soft" icon="check" onClick={() => saveSettings({ octoToken: octoToken.trim() }).then(() => toast('Token saved', 'success'))}>Save token</Button>
          <Button variant="ghost" icon="bolt" onClick={async () => {
            const ok = await desktop.testOcto().catch(() => ({ ok: false, detail: 'not reachable' }))
            toast(ok.ok ? 'Octo API answered' : `Octo API failed: ${ok.detail}`, ok.ok ? 'success' : 'error')
          }}>Test API</Button>
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="key" size={16} /> Byteful proxy keys</h2>
        <p className="hint-block">
          From dashboard.byteful.com/developer/api-key. Only needed to issue sticky sessions from the Proxies page.
          Proxies are billed by traffic, so a full campaign spends real bandwidth on page loads.
        </p>
        <Field label="Public key">
          <TextInput value={bfPublic} onChange={e => setBfPublic(e.target.value)} placeholder="X-API-Public-Key" />
        </Field>
        <Field label="Private key">
          <TextInput type="password" value={bfPrivate} onChange={e => setBfPrivate(e.target.value)} placeholder="X-API-Private-Key" />
        </Field>
        <div className="btn-row">
          <Button variant="soft" icon="check" onClick={() => saveSettings({ bytefulPublicKey: bfPublic.trim(), bytefulPrivateKey: bfPrivate.trim() }).then(() => toast('Keys saved', 'success'))}>Save keys</Button>
          <Button variant="ghost" icon="bolt" onClick={async () => {
            const r = await desktop.bytefulSummary().catch(() => ({ ok: false, error: 'not reachable', gb: undefined as number | undefined }))
            toast(r.ok ? `Byteful answered — ${(r.gb ?? 0).toFixed(2)} GB left` : `Byteful failed: ${r.error}`, r.ok ? 'success' : 'error')
          }}>Test keys</Button>
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="shield" size={16} /> Survival rules</h2>
        <p className="hint-block">
          These gate when the scheduler may spend an account. Tighten them and reviews stick far better; loosen them
          and you post faster but drop more.
        </p>
        <div className="setting-list">
          <Toggle
            checked={s.requireWarmAccount}
            onChange={v => saveSettings({ requireWarmAccount: v })}
            label="Only post from warmed accounts"
            hint="Requires profile + account + confirmed email + a working proxy"
          />
        </div>
        <div className="form-grid" style={{ marginTop: 14 }}>
          <Field label="Profile age before first review (days)" hint="14 is the cheap-seller floor; 21 is what practitioners report surviving">
            <TextInput type="number" min={0} max={60} value={s.minAccountAgeDays}
              onChange={e => saveSettings({ minAccountAgeDays: Number(e.target.value) || 0 })} />
          </Field>
          <Field label="Seed reviews on other businesses first" hint="A profile whose only review is yours is the textbook pattern">
            <TextInput type="number" min={0} max={20} value={s.seedBeforeFirstReview}
              onChange={e => saveSettings({ seedBeforeFirstReview: Number(e.target.value) || 0 })} />
          </Field>
          <Field label="Max text similarity allowed" hint="0.35 suits a hand-written library; raise for generated text">
            <TextInput type="number" min={0} max={1} step={0.05} value={s.maxSimilarity}
              onChange={e => saveSettings({ maxSimilarity: Number(e.target.value) || 0 })} />
          </Field>
          <Field label="Re-check survival after (days)">
            <TextInput type="number" min={1} max={60} value={s.confirmAfterDays}
              onChange={e => saveSettings({ confirmAfterDays: Number(e.target.value) || 1 })} />
          </Field>
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="folder" size={16} /> Local data</h2>
        <p className="hint-block">Everything is a JSON file in your Windows profile. Backups rotate automatically, 25 are kept.</p>
        <div className="data-path"><code>{info?.paths.file ?? 'loading…'}</code></div>
        <div className="btn-row">
          <Button variant="soft" icon="download" onClick={() => desktop.exportData().then(p => p && toast(`Exported to ${p}`, 'success'))}>Export</Button>
          <Button variant="soft" icon="upload" onClick={() => desktop.importData().then(ok => { if (ok) { refresh(); toast('Backup imported', 'success') } })}>Import</Button>
          <Button variant="soft" icon="shield" onClick={() => desktop.backupNow().then(f => toast(f ? 'Backup created' : 'Backup failed', f ? 'success' : 'error'))}>Back up now</Button>
          <Button variant="ghost" icon="folder" onClick={() => desktop.openDataDir()}>Open folder</Button>
          <Button variant="ghost" icon="folder" onClick={() => info && desktop.openPath(info.paths.backups)}>Open backups</Button>
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title"><Icon name="dot" size={16} /> About</h2>
        <dl className="side-facts">
          <div><dt>Version</dt><dd>{info?.version}</dd></div>
          <div><dt>Console helper</dt><dd>{info?.bridge ? 'installed' : 'missing'}</dd></div>
          <div><dt>Hosting</dt><dd>local only</dd></div>
          <div><dt>Campaign engine</dt><dd>every 20 s, while running</dd></div>
        </dl>
      </Card>
    </div>
  )
}
