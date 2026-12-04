// Dev check: the account-import parser against the formats sellers ship.
// The IMAP app password is the field that matters — get it wrong and every
// OTP read fails silently.
// Runs the real parser by extracting it from store.mjs, since store imports
// electron and cannot be loaded by plain node.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const src = fs.readFileSync(path.join(here, '..', 'electron', 'store.mjs'), 'utf8')
const start = src.indexOf('/**\n * Parses one imported line')
const end = src.indexOf('export function importAccounts')
if (start < 0 || end < 0) { console.log('FAIL  parser not found in store.mjs'); process.exit(1) }
const parseAccountLine = new Function(`${src.slice(start, end)}; return parseAccountLine`)()

const CASES = [
  ['three fields', 'a1@gmail.com:pw123:abcdefghijklmnop', { password: 'pw123', imap: 'abcdefghijklmnop' }],
  ['accsmarket four', 'a2@gmail.com:pw123:abcdefghijklmnop:1111-2222,3333-4444', { password: 'pw123', imap: 'abcdefghijklmnop' }],
  ['colons in password', 'a3@gmail.com:Pa$s:w:0rd:abcdefghijklmnop:x-y', { password: 'Pa$s:w:0rd', imap: 'abcdefghijklmnop' }],
  ['grouped app password', 'a4@gmail.com:pw:abcd efgh ijkl mnop:1111', { password: 'pw', imap: 'abcdefghijklmnop' }],
  ['piped', 'a5@gmail.com | pw | abcdefghijklmnop', { password: 'pw', imap: 'abcdefghijklmnop' }],
  ['password only', 'a6@gmail.com:onlypass', { password: 'onlypass', imap: '' }],
  ['bare address', 'a7@gmail.com', { password: '', imap: '' }],
]

let fails = 0
for (const [name, line, want] of CASES) {
  const got = parseAccountLine(line) || {}
  const ok = got.password === want.password && got.imapPassword === want.imap
  if (!ok) process.exitCode = 1
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name.padEnd(20)} password=${JSON.stringify(got.password)} imap=${JSON.stringify(got.imapPassword)}`)
}
const bad = parseAccountLine('not an email')
if (bad) { fails++; process.exitCode = 1; console.log('FAIL  junk line accepted') } else console.log('PASS  junk line rejected')
console.log(fails === 0 ? '\nPASS' : `\nFAIL (${fails})`)

// The five-field shape AccsMarket actually shipped: a recovery address sits
// between the password and the app password.
const FIVE = [
  ['recovery + contiguous', 'a8@gmail.com:pw:rec@gmail.com:abcdefghijklmnop:1111,2222', { password: 'pw', imap: 'abcdefghijklmnop' }],
  ['recovery + grouped', 'a9@gmail.com:pw:rec@gmail.com:abcd efgh ijkl mnop:1111', { password: 'pw', imap: 'abcdefghijklmnop' }],
]
let f2 = 0
for (const [name, line, want] of FIVE) {
  const got = parseAccountLine(line) || {}
  const ok = got.password === want.password && got.imapPassword === want.imap && got.recovery === 'rec@gmail.com'
  if (!ok) { f2++; process.exitCode = 1 }
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name.padEnd(20)} password=${JSON.stringify(got.password)} imap=${JSON.stringify(got.imapPassword)} recovery=${JSON.stringify(got.recovery)}`)
}
console.log(f2 === 0 ? 'PASS (five-field)' : 'FAIL (five-field)')
