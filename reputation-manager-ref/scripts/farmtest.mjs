// Dev helper: exercises the bulk-import / auto-pair farm primitives over CDP.
import { WebSocket } from 'ws'

const list = await (await fetch('http://127.0.0.1:9333/json')).json()
const target = list.find(t => t.type === 'page' && t.url.includes('index.html'))
const ws = new WebSocket(target.webSocketDebuggerUrl, { maxPayload: 64 * 1024 * 1024 })
let id = 0
const pending = new Map()
ws.on('message', raw => {
  const m = JSON.parse(raw.toString())
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id) }
})
await new Promise(r => ws.on('open', r))
const send = (method, params = {}) => new Promise(res => {
  const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params }))
})
const run = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true })
  if (r.result?.exceptionDetails) console.error('EXC', r.result.exceptionDetails.text)
  return r.result?.result?.value
}

const lines = []
for (let i = 1; i <= 30; i++) lines.push(`rev${String(i).padStart(3, '0')}@mail.com:Pw${1000 + i}:app${1000 + i}`)
lines.push('rev001@mail.com:dupe:x', 'REV002@mail.com:dupe2:x', 'not-an-email:Pw', '', 'ground@mail.com')

console.log('IMPORT:', JSON.stringify(await run(`window.rm.importAccounts(${JSON.stringify(lines)}, 'mail.com')`)))
console.log('TOTAL:', await run('window.rm.getState().then(s => s.mailboxes.length)'))

// Make 12 proxies pass as residential, and 3 as datacenter, then pair.
await run(`(async () => {
  const s = await window.rm.getState()
  for (let i = 0; i < 15; i++) {
    const p = await window.rm.saveProxy({ label: 'T' + i, host: 'h', port: '1', kind: 'residential' })
    await window.rm.updateProxy(p.id, {
      status: 'ok', detected: i < 12 ? 'residential' : 'datacenter', sticky: i < 12, exitIp: '1.2.3.' + i,
    })
  }
})()`)
console.log('PROXIES:', await run('window.rm.getState().then(s => s.proxies.length)'))
console.log('PAIR:', JSON.stringify(await run('window.rm.autoPairProxies()')))
console.log('UNPAIRED ACCOUNTS:', await run('window.rm.getState().then(s => s.mailboxes.filter(m => !m.proxyId).length)'))
console.log('DATACENTER ASSIGNED:', await run(`(async () => {
  const s = await window.rm.getState()
  const dc = new Set(s.proxies.filter(p => p.detected === 'datacenter').map(p => p.id))
  return s.mailboxes.filter(m => dc.has(m.proxyId)).length
})()`))
ws.close()
