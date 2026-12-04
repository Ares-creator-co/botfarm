#!/usr/bin/env node
// Runs the e2e suites against an isolated app instance: its own data dir and
// its own debug port, so a test run can never touch the real data file again.
// Usage: node scripts/run-tests.mjs [suite ...]   (default: all suites)
import { spawn, execSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const PORT = '9977'
const API_PORT = '47611'
// Refuse an occupied test port rather than accidentally driving another app.
for (const port of [PORT, API_PORT]) {
  try { await fetch(`http://127.0.0.1:${port}`, { signal: AbortSignal.timeout(500) })
    throw new Error(`Test port ${port} is already in use; close the prior isolated test instance first`)
  } catch (err) {
    if (err.message.startsWith('Test port')) throw err
  }
}
const DATA = fs.mkdtempSync(path.join(os.tmpdir(), 'monster-test-'))
const suites = process.argv.slice(2).length
  ? process.argv.slice(2)
  : ['e2e.mjs', 'e2e-spent.mjs', 'e2e-content.mjs', 'e2e-lifecycle.mjs']

console.log(`isolated data dir: ${DATA}`)
console.log(`debug port: ${PORT}\n`)

let app
const cleanup = () => {
  try { if (app) execSync(`taskkill /pid ${app.pid} /t /f`, { stdio: 'ignore' }) } catch {}
  // Electron can release its profile lock just after taskkill returns. Cleanup
  // is best-effort and must never change a suite's actual pass/fail result.
  try { fs.rmSync(DATA, { recursive: true, force: true, maxRetries: 8, retryDelay: 250 }) } catch (err) {
    console.warn(`temporary test profile remains at ${DATA}: ${err.message}`)
  }
}
process.on('exit', cleanup)
process.on('SIGINT', () => process.exit(1))

app = spawn(process.execPath, [path.join('node_modules', 'electron', 'cli.js'), '.', `--remote-debugging-port=${PORT}`, `--user-data-dir=${path.join(DATA, 'electron-profile')}`, '--disable-gpu'], {
  env: { ...process.env, MONSTER_DATA_DIR: DATA, MONSTER_API_PORT: API_PORT },
  stdio: ['ignore', 'inherit', 'inherit'],
})
// Wait for CDP to answer before starting.
let ready = false
for (let i = 0; i < 30; i++) {
  await new Promise(r => setTimeout(r, 1000))
  try {
    const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()
    if (list.some(t => t.url.includes('index.html'))) { ready = true; break }
  } catch {}
}
if (!ready) { console.error('app did not come up on the test port'); process.exit(1) }

let failed = 0
for (const suite of suites) {
  console.log(`\n=== ${suite} ===`)
  const r = spawn('node', [path.join('scripts', suite)], { stdio: 'inherit', env: { ...process.env, MONSTER_DEBUG_PORT: PORT } })
  const code = await new Promise(res => r.on('exit', res))
  if (code !== 0) failed++
}
console.log(failed ? `\n${failed} suite(s) FAILED` : '\nall suites passed')
process.exit(failed ? 1 : 0)
