import { useEffect, useState } from 'react'
import { desktop } from '../desktop'
import {
  Button, Card, ConfirmDialog, EmptyState, Field, Icon, IconButton, Modal, PageHeader, Pill, Select, TextArea, TextInput, Toggle, useToast,
} from '../components/ui'
import { useStore } from '../lib/store'
import { relative } from '../lib/format'
import type { Proxy, ProxyKind } from '../types'

const blank = {
  label: '', kind: 'residential' as ProxyKind, protocol: 'http' as 'http' | 'socks5',
  host: '', port: '', username: '', password: '', country: 'GB', notes: '', ispOverride: false,
}

const KIND_LABEL: Record<ProxyKind, string> = {
  residential: 'Residential',
  isp: 'Static residential (ISP)',
  mobile: 'Mobile (4G/5G)',
  datacenter: 'Datacenter',
}

/** Parses `http://user:pass@host:port` or `host:port:user:pass`. */
function parseLine(line: string): Partial<Proxy> | null {
  const raw = line.trim()
  if (!raw) return null
  try {
    if (raw.includes('://')) {
      const u = new URL(raw)
      return {
        protocol: u.protocol.startsWith('socks') ? 'socks5' : 'http',
        host: u.hostname,
        port: u.port,
        username: decodeURIComponent(u.username),
        password: decodeURIComponent(u.password),
      }
    }
    // user:pass@host:port — common shape for static residential lists.
    const at = raw.match(/^([^:@\s]+):([^@\s]*)@([^:@\s]+):(\d+)$/)
    if (at) return { username: at[1], password: at[2], host: at[3], port: at[4] }
    const parts = raw.split(':')
    if (parts.length >= 4) {
      return { host: parts[0], port: parts[1], username: parts[2], password: parts.slice(3).join(':') }
    }
    if (parts.length === 2) return { host: parts[0], port: parts[1] }
  } catch { /* fall through */ }
  return null
}

export function Proxies() {
  const { state, now, saveProxy, deleteProxy } = useStore()
  const toast = useToast()
  const [form, setForm] = useState(blank)
  const [editing, setEditing] = useState<Proxy | null>(null)
  const [open, setOpen] = useState(false)
  const [bulk, setBulk] = useState(false)
  const [bulkText, setBulkText] = useState('')
  const [bulkKind, setBulkKind] = useState<ProxyKind>('isp')
  const [removing, setRemoving] = useState<Proxy | null>(null)
  const [testing, setTesting] = useState<string | null>(null)
  const [rechecking, setRechecking] = useState(false)
  const [decodo, setDecodo] = useState({ user: '', pass: '', count: 10 })
  const [byteful, setByteful] = useState<Awaited<ReturnType<typeof desktop.bytefulSummary>> | null>(null)
  const [bf, setBf] = useState({ count: 10, ttl: '7d' })
  const [diversity, setDiversity] = useState<Awaited<ReturnType<typeof desktop.networkDiversity>> | null>(null)

  useEffect(() => { desktop.networkDiversity().then(setDiversity).catch(() => {}) }, [state?.proxies.length])
  useEffect(() => { if (bulk) desktop.bytefulSummary().then(setByteful).catch(() => {}) }, [bulk])

  if (!state) return null

  const openNew = () => { setEditing(null); setForm(blank); setOpen(true) }
  const openEdit = (p: Proxy) => {
    setEditing(p)
    setForm({ label: p.label, kind: p.kind, protocol: p.protocol, host: p.host, port: p.port, username: p.username, password: p.password, country: p.country, notes: p.notes, ispOverride: p.ispOverride })
    setOpen(true)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.host || !form.port) return
    await saveProxy({ ...form, id: editing?.id })
    setOpen(false)
    toast(editing ? 'Proxy saved' : 'Proxy added', 'success')
  }

  const importBulk = async () => {
    const rows = bulkText.split('\n').map(parseLine).filter(Boolean) as Partial<Proxy>[]
    if (!rows.length) { toast('Nothing to import', 'warn'); return }
    for (const row of rows) {
      await saveProxy({ ...row, kind: bulkKind, country: 'GB' })
    }
    setBulkText('')
    setBulk(false)
    toast(`Imported ${rows.length} proxies — press Test to verify each`, 'success')
  }

  /**
   * Decodo expects `user-<account>-country-gb-session-<id>-sessionduration-<min>`
   * as the username on gate.decodo.com. Sticky GB ports are 30001-49999;
   * SOCKS5 only exists on gate.decodo.com:7000, so country goes in the username.
   */
  const buildDecodo = async () => {
    const count = Math.min(200, Math.max(1, Number(decodo.count) || 1))
    if (!decodo.user || !decodo.pass) { toast('Decodo username and password needed', 'warn'); return }
    const stamp = Date.now().toString(36).slice(-4)
    for (let i = 0; i < count; i++) {
      const id = `acct${String(i + 1).padStart(3, '0')}-${stamp}`
      await saveProxy({
        label: `Decodo GB ${i + 1}`,
        kind: 'residential',
        protocol: 'socks5',
        host: 'gate.decodo.com',
        port: '7000',
        username: `user-${decodo.user}-country-gb-session-${id}-sessionduration-1440`,
        password: decodo.pass,
        country: 'GB',
        notes: `Sticky session ${id}, 24h lifetime, SOCKS5 (DNS at proxy)`,
      })
    }
    setBulk(false)
    toast(`Built ${count} sticky GB sessions — test each before assigning`, 'success')
  }

  const pullOwned = async () => {
    try {
      const r = await desktop.bytefulOwned()
      if (!r.found) { toast('No bought static IPs on the Byteful account yet', 'warn'); return }
      toast(r.added ? `Imported ${r.added} static IP(s) — test each before assigning` : 'All of them are already in the list', r.added ? 'success' : 'warn')
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Byteful refused the request', 'error')
    }
  }

  const buildByteful = async () => {
    try {
      const r = await desktop.bytefulBuild({ count: Math.min(200, Math.max(1, bf.count)), country: 'gb', ttl: bf.ttl })
      setBulk(false)
      toast(`Byteful issued ${r.added} sticky session(s) — test each before assigning`, 'success')
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Byteful refused the request', 'error')
    }
  }

  const test = async (p: Proxy) => {
    setTesting(p.id)
    try {
      const r = await desktop.testProxy(p.id)
      toast(r.ok ? `${p.label}: exits through ${r.ip} (${r.ms} ms)` : `${p.label}: ${r.error || `HTTP ${r.status}`}`, r.ok ? 'success' : 'error')
    } finally {
      setTesting(null)
    }
  }

  const usage = (id: string) => state.mailboxes.filter(m => m.proxyId === id)
  const okay = state.proxies.filter(p => p.status === 'ok').length
  // Same filter as the exporter, so the count tells the truth before clicking.
  const exportable = state.proxies.filter(p =>
    p.status === 'ok' && p.shared !== true &&
    (p.kind === 'isp' || p.detected !== 'datacenter' || p.ispOverride) &&
    (p.kind === 'isp' || p.sticky !== false)).length

  return (
    <div className="page">
      <PageHeader
        eyebrow="Exit identity"
        title="Proxies"
        subtitle="One sticky residential or mobile IP per account, geo-matched to the UK. Datacenter ranges are the main reason reviews get filtered."
        actions={<>
          <Button variant="soft" icon="download" onClick={async () => {
            const r = await desktop.octoCsv()
            if (!r.count) { toast('No passing proxies to export yet', 'warn'); return }
            if (r.saved) toast(`Wrote ${r.count} profile rows to ${r.saved}`, 'success')
          }}>Octo import file{exportable ? ` (${exportable})` : ''}</Button>
          <Button variant="soft" icon="upload" onClick={() => setBulk(true)}>Import list</Button>
          <Button variant="soft" icon="bolt" disabled={rechecking || !state.proxies.length}
            onClick={async () => {
              setRechecking(true)
              try {
                const r = await desktop.recheckAllProxies()
                toast(`Rechecked ${r.tested} proxy(ies) — ${r.ok} passing`, r.ok === r.tested ? 'success' : 'warn')
              } finally {
                setRechecking(false)
              }
            }}>
            {rechecking ? 'Rechecking…' : 'Recheck all'}
          </Button>
          <Button variant="primary" icon="plus" onClick={openNew}>Add proxy</Button>
        </>}
      />

      <Card className="pad note-card">
        <Icon name="shield" size={18} />
        <div>
          <h3>Sticky, not rotating</h3>
          <p>
            Each account must keep the <em>same</em> IP for its whole life. Either issue a Byteful session (fixed
            country, fixed session token, fixed lifetime) or paste static IPs. Never reuse one session across two
            accounts, and never point an account at a rotating endpoint.
          </p>
        </div>
      </Card>

      {diversity?.tight && (
        <Card className="pad note-card warn-note">
          <Icon name="shield" size={18} />
          <div>
            <h3>Exit networks are clustering</h3>
            <p>
              {diversity.total} tested IPs sit on {diversity.asns.length} ASN(s) and {diversity.subnets} subnet(s)
              {diversity.worstSubnet ? `, with ${diversity.worstSubnet.count} on ${diversity.worstSubnet.subnet}.x alone` : ''}.
              Ask the vendor for IPs across different ranges, or expect the cluster to fall together.
            </p>
          </div>
        </Card>
      )}

      <div className="toolbar">
        <span className="toolbar-count">{state.proxies.length} proxies · {okay} passing · {state.mailboxes.filter(m => !m.proxyId).length} accounts without one</span>
      </div>

      {state.proxies.length === 0 && (
        <EmptyState
          icon="key"
          title="No proxies yet"
          body="Paste your Decodo list to import in bulk, or add one by hand. Then assign each proxy to exactly one account."
          action={<Button variant="primary" icon="upload" onClick={() => setBulk(true)}>Import from Decodo</Button>}
        />
      )}

      <div className="proxy-list">
        {state.proxies.map(p => {
          const used = usage(p.id)
          return (
            <Card className={`proxy-row ${p.status}`} key={p.id}>
              <div className="proxy-main">
                <div className="proxy-title">
                  <strong>{p.label}</strong>
                  <Pill tone={p.kind === 'mobile' ? 'good' : p.kind === 'residential' ? 'info' : 'muted'}>{KIND_LABEL[p.kind]}</Pill>
                  <Pill tone="muted">{p.protocol} · {p.country}</Pill>
                  {p.status === 'ok' && <Pill tone="good" dot>passing</Pill>}
                  {p.status === 'failing' && <Pill tone="bad" dot>failing</Pill>}
                  {p.detected === 'datacenter' && (p.ispOverride
                    ? <Pill tone="info">datacenter ASN · ISP override</Pill>
                    : <Pill tone="bad">datacenter IP</Pill>)}
                  {p.detected === 'mobile' && <Pill tone="good">detected mobile</Pill>}
                  {p.detected === 'residential' && <Pill tone="good">detected residential</Pill>}
                  {p.sticky === false && <Pill tone="bad">rotates</Pill>}
                  {p.dnsOk === false && <Pill tone="bad">DNS leak</Pill>}
                  {p.dnsOk === true && <Pill tone="good">DNS ok</Pill>}
                </div>
                <p className="mono-line">{p.host}:{p.port}{p.username ? ' (auth)' : ''}</p>
                {p.notes && <p className="muted-line">{p.notes}</p>}
                {p.lastError && <p className="inline-error">{p.lastError}</p>}
                {(p.exitIsp || p.exitIp) && (
                  <p className="muted-line">
                    exit {p.exitIp} {p.exitAsn && <>· {p.exitAsn}</>} {p.exitIsp && <>· {p.exitIsp}</>}
                  </p>
                )}
                <p className="muted-line">
                  {used.length ? <>Used by <strong>{used.map(m => m.address).join(', ')}</strong></> : 'Unassigned'}
                  {p.lastCheckedAt && <> · checked {relative(p.lastCheckedAt, now)}</>}
                </p>
              </div>
              <div className="proxy-actions">
                <Button size="sm" variant="soft" icon="bolt" disabled={testing === p.id} onClick={() => test(p)}>
                  {testing === p.id ? 'Testing…' : 'Test'}
                </Button>
                <Button size="sm" variant="ghost" icon="copy" onClick={async () => {
                  const str = await desktop.proxyString(p.id)
                  await desktop.copy(str)
                  toast('Proxy string copied for the anti-detect browser', 'success')
                }}>Copy</Button>
                <IconButton icon="edit" label="Edit" onClick={() => openEdit(p)} />
                <IconButton icon="trash" label="Delete" onClick={() => setRemoving(p)} />
              </div>
            </Card>
          )
        })}
      </div>

      <Modal
        open={open}
        title={editing ? 'Edit proxy' : 'Add proxy'}
        onClose={() => setOpen(false)}
        footer={<>
          <Button onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="primary" onClick={submit}>{editing ? 'Save' : 'Add'}</Button>
        </>}
      >
        <div className="form-grid">
          <Field label="Label"><TextInput value={form.label} onChange={e => setForm({ ...form, label: e.target.value })} placeholder="GBres-01" /></Field>
          <Field label="Type">
            <Select value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value as ProxyKind })}>
              {(Object.keys(KIND_LABEL) as ProxyKind[]).map(k => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
            </Select>
          </Field>
          <Field label="Host"><TextInput value={form.host} onChange={e => setForm({ ...form, host: e.target.value })} placeholder="gb.decodo.com" /></Field>
          <Field label="Port"><TextInput value={form.port} onChange={e => setForm({ ...form, port: e.target.value })} placeholder="10001" /></Field>
          <Field label="Username" hint="Decodo sticky session goes here"><TextInput value={form.username} onChange={e => setForm({ ...form, username: e.target.value })} /></Field>
          <Field label="Password"><TextInput type="password" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Protocol">
            <Select value={form.protocol} onChange={e => setForm({ ...form, protocol: e.target.value as 'http' | 'socks5' })}>
              <option value="http">HTTP(S)</option>
              <option value="socks5">SOCKS5</option>
            </Select>
          </Field>
          <Field label="Country"><TextInput value={form.country} onChange={e => setForm({ ...form, country: e.target.value.toUpperCase() })} maxLength={2} /></Field>
          <Field label="Notes" wide><TextInput value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></Field>
        </div>
        <div>
          <Toggle
            checked={form.ispOverride}
            onChange={v => setForm({ ...form, ispOverride: v })}
            label="Treat a datacenter verdict as static residential"
            hint="Tick only for an ISP proxy: they sit in datacenters under ISP ASNs"
          />
        </div>
      </Modal>

      <Modal
        open={bulk}
        title="Add proxies"
        subtitle="Generate proper sticky Decodo sessions, or paste a list you already have."
        onClose={() => setBulk(false)}
        wide
        footer={<>
          <Button onClick={() => setBulk(false)}>Cancel</Button>
          <Button variant="primary" onClick={importBulk}>Import pasted</Button>
        </>}
      >
        <div className="form-grid">
          <Field label="Decodo username" hint="The account part only">
            <TextInput value={decodo.user} onChange={e => setDecodo({ ...decodo, user: e.target.value })} placeholder="youraccount" />
          </Field>
          <Field label="Decodo password">
            <TextInput type="password" value={decodo.pass} onChange={e => setDecodo({ ...decodo, pass: e.target.value })} />
          </Field>
          <Field label="How many sessions" hint="One per account you plan to run" wide>
            <TextInput type="number" min={1} max={200} value={decodo.count} onChange={e => setDecodo({ ...decodo, count: Number(e.target.value) })} />
          </Field>
          <div className="wide">
            <Button variant="soft" icon="bolt" block onClick={buildDecodo}>Generate sticky GB sessions</Button>
            <p className="hint-block">
              Creates gate.decodo.com:7000 SOCKS5 entries, each with a unique session id and 24-hour lifetime.
              SOCKS5 resolves DNS at the proxy, so nothing leaks to your ISP.
            </p>
          </div>
        </div>

        <h3 className="section-title spaced">Bought static IPs</h3>
        <p className="hint-block">
          Pull the permanent IPs on your Byteful account. They do not expire, so they suit an account that will be
          used once and left alone — but a static block has less network spread than fresh sessions do.
        </p>
        <Button variant="soft" icon="download" block onClick={pullOwned} disabled={!byteful?.ok}>
          Pull my static IPs
        </Button>

        <h3 className="section-title spaced">Or issue sticky sessions</h3>
        <p className="hint-block">
          {byteful?.ok
            ? `${byteful.gb?.toFixed(2)} GB left of ${((byteful.total || 0) / 1e9).toFixed(2)} GB. Each test and page load spends a little.`
            : byteful?.error
              ? `Byteful: ${byteful.error}`
              : 'Reading Byteful balance…'}
        </p>
        <div className="form-grid">
          <Field label="How many" hint="One per account">
            <TextInput type="number" min={1} max={200} value={bf.count} onChange={e => setBf({ ...bf, count: Number(e.target.value) })} />
          </Field>
          <Field label="Session lifetime" hint="7 days is Byteful's maximum">
            <Select value={bf.ttl} onChange={e => setBf({ ...bf, ttl: e.target.value })}>
              <option value="24h">24 hours</option>
              <option value="7d">7 days</option>
            </Select>
          </Field>
          <div className="wide">
            <Button variant="primary" icon="bolt" block onClick={buildByteful} disabled={!byteful?.ok}>
              Issue sticky GB sessions
            </Button>
            <p className="hint-block">
              Each session holds one UK residential IP for its lifetime and is metered by traffic, not by IP.
              Sessions expire — re-issue before the lifetime runs out or the exit silently changes.
            </p>
          </div>
        </div>

        <h3 className="section-title spaced">Or paste a static list</h3>
        <div className="form-grid">
          <Field label="Import as">
            <Select value={bulkKind} onChange={e => setBulkKind(e.target.value as ProxyKind)}>
              {(Object.keys(KIND_LABEL) as ProxyKind[]).filter(k => k !== 'datacenter').map(k => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
            </Select>
          </Field>
        </div>
        <Field label="One per line" hint="user:pass@host:port, host:port:user:pass, or a full proxy URL">
          <TextArea rows={6} value={bulkText} onChange={e => setBulkText(e.target.value)} placeholder="user123:pass456@82.14.33.10:8080" />
        </Field>
        <p className="hint-block">
          Static residential IPs do not need session ids — paste one line per IP. Test each after importing; if one is
          classed as datacenter, tick the ISP override on it.
        </p>
      </Modal>

      <ConfirmDialog
        open={Boolean(removing)}
        title="Delete proxy?"
        body={`${removing?.label ?? ''} will be unassigned from ${removing ? usage(removing.id).length : 0} account(s).`}
        onClose={() => setRemoving(null)}
        onConfirm={() => removing && deleteProxy(removing.id)}
      />
    </div>
  )
}
