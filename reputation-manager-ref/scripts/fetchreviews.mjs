// Dev helper: opens a Trustpilot profile in a hidden debugging window, waits
// out the WAF challenge, and scrapes review title / body / stars.
// Usage: node scripts/fetchreviews.mjs <slug> <out.json>
import fs from 'node:fs'
import { spawn } from 'node:child_process'
import { WebSocket } from 'ws'

const [slug, outFile, port = '9333'] = process.argv.slice(2)
const targetUrl = `https://uk.trustpilot.com/review/${slug}`

const exe = 'node_modules/electron/dist/electron.exe'
const child = spawn(exe, [
  `--remote-debugging-port=${port}`,
  `--user-data-dir=${process.env.TEMP}\\rm-fetch`,
  '--no-first-run',
  targetUrl,
], { detached: true, stdio: 'ignore' })

const sleep = (ms) => new Promise(r => setTimeout(r, ms))

async function target() {
  for (let i = 0; i < 40; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json`)).json()
      const t = list.find(x => x.type === 'page' && x.url.includes('trustpilot'))
      if (t) return t
    } catch { /* not up yet */ }
    await sleep(1000)
  }
  return null
}

const t = await target()
if (!t) { console.error('no page'); child.kill(); process.exit(1) }

const ws = new WebSocket(t.webSocketDebuggerUrl, { maxPayload: 64 * 1024 * 1024 })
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
const evaluate = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.result?.exceptionDetails) console.error('EXC', r.result.exceptionDetails.text)
  return r.result?.result?.value
}

await send('Runtime.enable')

// Let the WAF challenge resolve.
for (let i = 0; i < 30; i++) {
  await sleep(1500)
  await evaluate('document.title')
  const hasCards = await evaluate('document.querySelectorAll("article[data-service-review-card-paper]").length')
  if (hasCards > 0) break
}

const data = await evaluate(`(() => {
  const cards = [...document.querySelectorAll('article[data-service-review-card-paper]')]
  const reviews = cards.map(c => {
    const starEl = c.querySelector('[data-service-review-rating]')
    const titleEl = c.querySelector('[data-service-review-title-typography], h2')
    const bodyEl = c.querySelector('[data-service-review-content-typography], p')
    return {
      stars: Number(starEl?.getAttribute('data-service-review-rating')) || 0,
      byline: c.querySelector('[data-consumer-name-typography]')?.textContent?.trim() || '',
      title: titleEl?.textContent?.trim() || '',
      body: bodyEl?.textContent?.trim() || '',
    }
  })
  const next = document.querySelector('a[data-pagination-button-next-link="true"]')?.href || ''
  const score = document.querySelector('[class*="trustScore"]')?.textContent || ''
  const count = document.body.innerText.match(/([\\d,]+)\\s+reviews/i)?.[1] || ''
  return { url: location.href, pageTitle: document.title, score, count, next, reviews }
})()`)

fs.writeFileSync(outFile, JSON.stringify(data, null, 2))
console.log('page:', data?.pageTitle, '| reviews:', data?.reviews?.length, '| next:', data?.next)
ws.close()
try { process.kill(child.pid) } catch { /* ignore */ }
