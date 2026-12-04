// Dev helper: run JS in the app window and capture a screenshot.
// Usage: node scripts/cdp.mjs <out.png> "<js to run first>"
import fs from 'node:fs'
import { WebSocket } from 'ws'

const [out, script] = process.argv.slice(2)
const PORT = process.env.MONSTER_DEBUG_PORT || '9977'
const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()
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
await new Promise(r => setTimeout(r, 2500))
await send('Emulation.setDeviceMetricsOverride', { width: 1320, height: 940, deviceScaleFactor: 1, mobile: false })
if (script) {
  const r = await send('Runtime.evaluate', { expression: script, returnByValue: true, awaitPromise: true })
  if (r.result?.exceptionDetails) console.error(JSON.stringify(r.result.exceptionDetails).slice(0, 400))
  await new Promise(r => setTimeout(r, 900))
}
const shot = await send('Page.captureScreenshot', { format: 'png' })
fs.writeFileSync(out, Buffer.from(shot.result.data, 'base64'))
console.log('saved', out)
ws.close()
