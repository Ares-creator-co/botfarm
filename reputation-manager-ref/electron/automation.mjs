// Review-site automation helpers.
//
// Trustpilot protects review submission with email verification. The most
// reliable way to drive it locally is a small hidden console window where the
// review form is pre-filled from the queue; that window also watches the
// mailbox inbox for the OTP, so the code can be read once and reused on every
// pending review without the user touching CMD.
//
// Optional: if `playwright` is installed, the same steps can run headless.
import { execFile } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const BRIDGE_FILE = path.join(__dirname, 'automation', 'review-helper.ps1')

const OTP_RX = /\b(\d{4,8})\b/
const OTP_PHRASES = /(code|verification|verify|kod|otp|pin)\b/i

/* ------------------------------ mail.com IMAP ----------------------------- */

/**
 * Reads recent mail.com messages over IMAP with pure Node TLS — no extra
 * dependencies. Returns parsed messages (newest first).
 */
/** IMAP endpoints by provider. The importer offers all of these, so the reader
 *  must follow — hardcoding mail.com silently broke OTP reads for any other. */
const IMAP_HOSTS = {
  'mail.com': 'imap.mail.com',
  gmail: 'imap.gmail.com',
  outlook: 'outlook.office365.com',
  yahoo: 'imap.mail.yahoo.com',
  icloud: 'imap.mail.me.com',
}

/** IMAP host for a mailbox: explicit host first, then provider, then the domain. */
function imapHost(mailbox) {
  if (mailbox.imapHost) return mailbox.imapHost
  const byProvider = IMAP_HOSTS[String(mailbox.provider || '').toLowerCase()]
  if (byProvider) return byProvider
  const domain = String(mailbox.address || '').split('@')[1] || ''
  const byDomain = IMAP_HOSTS[domain.toLowerCase()]
  if (byDomain) return byDomain
  // Last resort: the conventional host for the mailbox's own domain.
  return domain ? `imap.${domain}` : 'imap.mail.com'
}

export async function fetchInbox(mailbox, { limit = 8, sinceMinutes = 30 } = {}) {
  const tls = await import('node:tls')
  const user = mailbox.address
  const pass = mailbox.imapPassword || mailbox.password
  if (!user || !pass) throw new Error('Mailbox has no password stored')
  const host = imapHost(mailbox)

  return await new Promise((resolve, reject) => {
    const socket = tls.connect({ host, port: 993, servername: host })
    const messages = []
    let buffer = ''
    let step = 0
    let current = null
    const seen = new Set()
    const timer = setTimeout(() => { socket.destroy(); reject(new Error('IMAP timed out after 40s')) }, 40000)

    const send = (line) => socket.write(line + '\r\n')

    const finish = () => {
      clearTimeout(timer)
      try { send('A7 LOGOUT') } catch { /* ignore */ }
      socket.destroy()
      resolve(messages)
    }

    const parseMessage = (raw) => {
      const split = raw.indexOf('\r\n\r\n')
      const head = split >= 0 ? raw.slice(0, split) : raw
      let body = split >= 0 ? raw.slice(split + 4) : ''
      if (/content-transfer-encoding:\s*quoted-printable/i.test(head)) {
        body = body.replace(/=\r\n/g, '').replace(/=([0-9A-F]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)))
      }
      if (/content-transfer-encoding:\s*base64/i.test(head)) {
        try { body = Buffer.from(body.replace(/\s+/g, ''), 'base64').toString('utf8') } catch { /* ignore */ }
      }
      body = body
        .replace(/<style[\s\S]*?<\/style>/gi, ' ')
        .replace(/<script[\s\S]*?<\/script>/gi, ' ')
        .replace(/<[^>]+>/g, ' ')
        .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#39;/g, "'").replace(/&quot;/g, '"')
        .replace(/\s+/g, ' ').trim()
      const subject = (head.match(/^subject:\s*(.*(?:\r\n[ \t].*)*)/im)?.[1] || '').replace(/\s+/g, ' ').trim()
      const from = (head.match(/^from:\s*(.*)$/im)?.[1] || '').trim()
      const date = (head.match(/^date:\s*(.*)$/im)?.[1] || '').trim()
      const when = Date.parse(date) || Date.now()
      const codeMatch = body.match(OTP_RX) || subject.match(OTP_RX)
      return { subject, from, date, when, preview: body.slice(0, 400), code: codeMatch?.[1] || null }
    }

    const onData = (chunk) => {
      buffer += chunk.toString('utf8')
      // Heartbeats
      if (step > 0) buffer = buffer.replace(/^\* \d+ EXISTS\r\n/gm, '')

      if (step === 0 && /\* OK/i.test(buffer)) {
        buffer = ''
        step = 1
        send('A1 LOGIN ' + JSON.stringify(user) + ' ' + JSON.stringify(pass))
        return
      }

      if (step === 1) {
        if (/A1 OK/i.test(buffer)) {
          buffer = ''
          step = 2
          send('A2 SELECT INBOX')
        } else if (/A1 NO|A1 BAD/i.test(buffer)) {
          clearTimeout(timer); socket.destroy()
          // Gmail answers AUTHENTICATIONFAILED for both a wrong password and a
          // correct one when IMAP needs an app password, so name both causes.
          reject(new Error(/AUTHENTICATIONFAILED/i.test(buffer)
            ? 'IMAP rejected the login — wrong password, or IMAP needs an app password (Gmail: Security → 2-Step Verification → App passwords)'
            : 'IMAP login failed — check the address and app password'))
          return
        }
        return
      }

      if (step === 2) {
        if (/A2 OK/i.test(buffer)) {
          buffer = ''
          step = 3
          const since = new Date(Date.now() - sinceMinutes * 60000)
          const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
          send(`A3 SEARCH SINCE ${since.getDate()}-${MONTHS[since.getMonth()]}-${since.getFullYear()}`)
        } else if (/A2 (NO|BAD)/i.test(buffer)) {
          clearTimeout(timer); socket.destroy(); reject(new Error('Could not select INBOX'))
        }
        return
      }

      if (step === 3) {
        const done = buffer.match(/A3 OK[\s\S]*/i)
        if (done) {
          const searchText = buffer.slice(0, done.index)
          const ids = (searchText.match(/\* SEARCH([\d ]+)/i)?.[1] || '').trim().split(/\s+/).filter(Boolean)
          const targets = (ids.length ? ids : []).slice(-limit).reverse()
          if (!targets.length) { finish(); return }
          step = 4
          buffer = ''
          send(`A4 FETCH ${targets.join(',')} (BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)] BODY.PEEK[TEXT])`)
          return
        }
      }

      if (step === 4) {
        const parts = buffer.split(/(?=\* \d+ FETCH)/g)
        for (const part of parts) {
          const idm = part.match(/^\* (\d+) FETCH/)
          if (idm && !seen.has(idm[1])) {
            seen.add(idm[1])
            const raw = part.replace(/^\* \d+ FETCH[^{]*\{\d+\}\r\n?/, '').replace(/^\)\r\n?/gm, '')
            current = parseMessage(raw)
            messages.push(current)
          }
        }
        if (/A4 OK/i.test(buffer)) {
          // pHash2000: only messages that plausibly carry an OTP
          const hits = messages
            .filter(m => m.code && (OTP_PHRASES.test(m.subject) || OTP_PHRASES.test(m.preview) || m.from.toLowerCase().includes('trustpilot')))
            .sort((a, b) => b.when - a.when)
          clearTimeout(timer)
          try { send('A7 LOGOUT') } catch { /* ignore */ }
          socket.destroy()
          resolve(hits.length ? hits : messages)
        }
      }
    }

    socket.setEncoding?.('utf8')
    socket.on('data', onData)
    socket.on('error', (e) => { clearTimeout(timer); reject(e) })
    socket.on('close', () => { clearTimeout(timer); resolve(messages) })
  })
}

export async function latestOtp(mailbox) {
  const hits = await fetchInbox(mailbox, { limit: 6, sinceMinutes: 15 })
  const withCode = hits.find(m => m.code)
  return withCode?.code || null
}

/* ---------------------------- console bridge ----------------------------- */

export function openBridge(run, campaign, template, mailbox) {
  const args = [
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', BRIDGE_FILE,
    '-Title', `Monster — switching to ${mailbox.address}`,
    '-Mode', 'trustpilot',
    '-Platform', campaign?.platform || 'Trustpilot',
    '-Email', mailbox.address,
    '-Password', mailbox.password || '',
    '-ImapPassword', mailbox.imapPassword || mailbox.password || '',
    '-TargetUrl', campaign.targetUrl || '',
    '-ApiBase', `http://127.0.0.1:${Number(process.env.MONSTER_API_PORT) || 47610}`,
    '-RunId', run.id,
  ]
  if (template) {
    args.push('-ReviewTitle', template.title || '', '-ReviewText', template.text || '', '-Rating', String(template.rating || 5))
  }
  const child = execFile(
    'powershell.exe',
    args,
    { windowsHide: false, maxBuffer: 1024 * 1024 * 4 },
    (err, stdout, stderr) => {
      if (err) console.error('bridge exited:', err.message, stderr)
    },
  )
  return child
}

export function bridgeAvailable() {
  return fs.existsSync(BRIDGE_FILE)
}
