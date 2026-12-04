// Dev helper: click through the UI over the DevTools protocol and save
// screenshots of each page. Usage: node scripts/shot.mjs <outDir> [page...]
import fs from 'node:fs'
import path from 'node:path'
import { WebSocket } from 'ws'

const outDir = process.argv[2] || 'shots'
const pages = process.argv.slice(3)
fs.mkdirSync(outDir, { recursive: true })

const list = await (await fetch('http://127.0.0.1:9333/json')).json()
const target = list.find(t => t.type === 'page' && t.url.includes('index.html'))
if (!target) { console.error('no page target', list.map(t => t.url)); process.exit(1) }

const ws = new WebSocket(target.webSocketDebuggerUrl, { maxPayload: 64 * 1024 * 1024 })
let id = 0
const pending = new Map()
ws.on('message', (raw) => {
  const msg = JSON.parse(raw.toString())
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id) }
})
await new Promise(r => ws.on('open', r))

const send = (method, params = {}) => new Promise((resolve) => {
  const msgId = ++id
  pending.set(msgId, resolve)
  ws.send(JSON.stringify({ id: msgId, method, params }))
})

const evaluate = async (expression) => {
  const res = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (res.result?.exceptionDetails) console.error(res.result.exceptionDetails.text)
  return res.result?.result?.value
}

await send('Emulation.setDeviceMetricsOverride', { width: 1320, height: 900, deviceScaleFactor: 1, mobile: false })

for (const page of pages) {
  const [nav, sub] = page.split(':')
  await evaluate(`document.querySelector('[data-nav="${nav}"]')?.click()`)
  await new Promise(r => setTimeout(r, 700))
  if (sub) {
    await evaluate(`(() => {
      const el = [...document.querySelectorAll('button,a')].find(b => b.textContent.trim().toLowerCase().includes(${JSON.stringify(sub.toLowerCase())}))
      el?.click()
    })()`)
    await new Promise(r => setTimeout(r, 700))
  }
  const shot = await send('Page.captureScreenshot', { format: 'png' })
  const file = path.join(outDir, `${page.replace(':', '-')}.png`)
  fs.writeFileSync(file, Buffer.from(shot.result.data, 'base64'))
  console.log('saved', file)
}
ws.close()
