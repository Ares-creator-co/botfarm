// Proxy helpers. Testing runs from here (the main process) so it is never
// blocked by CORS the way an extension or browser fetch would be.
import http from 'node:http'
import net from 'node:net'
import tls from 'node:tls'

/**
 * One HTTP/1.0 GET, built by hand so it is byte-exact. Written with explicit
 * CRLF rather than template-literal newlines: these files are checked out with
 * CRLF on Windows, and a literal newline in the source became `\r\r\n`, which
 * some proxy gateways answer with 403.
 */
function rawGet(target) {
  return `GET ${target.path} HTTP/1.0\r\n`
    + `Host: ${target.host}\r\n`
    + 'User-Agent: Monster/1.0\r\n'
    + 'Accept: application/json\r\n'
    + '\r\n'
}

/** CONNECT tunnel through an HTTP(S) proxy, then a plain GET. */
function viaHttp(proxy, target, timeout, authHeader) {
  return new Promise((resolve, reject) => {
    const port = Number(proxy.port) || 80
    const req = http.request({
      host: proxy.host,
      port,
      method: 'CONNECT',
      path: `${target.host}:${target.port || 443}`,
      agent: false,
      headers: authHeader ? { 'proxy-authorization': authHeader } : {},
      timeout,
    })
    req.on('connect', (res, socket) => {
      if (res.statusCode !== 200) {
        socket.destroy()
        reject(new Error(`Proxy refused CONNECT (${res.statusCode})`))
        return
      }
      const plain = (target.port || 443) === 80
      const t = plain ? socket : tls.connect({ socket, servername: target.host })
      const fire = () => t.write(rawGet(target))
      if (plain) fire()
      else t.once('secureConnect', fire)
      let body = ''
      t.on('data', d => { body += d.toString('utf8') })
      t.on('close', () => {
        const status = Number(body.match(/^HTTP\/1\.[01] (\d{3})/)?.[1] || 0)
        resolve({ status, body })
      })
      t.on('error', reject)
      t.setTimeout(timeout, () => { t.destroy(); reject(new Error('Proxy request timed out')) })
    })
    req.on('timeout', () => { req.destroy(); reject(new Error('Proxy timed out')) })
    req.on('error', reject)
    req.end()
  })
}

/** SOCKS5 handshake, then the same GET through the tunnel. */
function viaSocks(proxy, target, timeout, auth) {
  return new Promise((resolve, reject) => {
    const sock = net.connect(Number(proxy.port) || 1080, proxy.host)
    let step = 0
    const fail = (e) => { clearTimeout(timer); sock.destroy(); reject(e) }
    const timer = setTimeout(() => fail(new Error('SOCKS proxy timed out')), timeout)

    sock.on('connect', () => {
      sock.write(auth ? Buffer.from([5, 2]) : Buffer.from([5, 1]))
    })
    sock.on('error', fail)
    sock.on('data', (buf) => {
      try {
        if (step === 0) {
          if (buf[0] !== 5) throw new Error('Not a SOCKS5 proxy')
          if (buf[1] === 2) {
            if (!auth) throw new Error('SOCKS proxy wants credentials')
            const { username, password } = auth
            const u = Buffer.from(username), p = Buffer.from(password)
            sock.write(Buffer.concat([Buffer.from([1, u.length]), u, Buffer.from([p.length]), p]))
            step = 1
            return
          }
          if (buf[1] !== 0) throw new Error('SOCKS auth rejected')
          step = 2
          sendConnect()
          return
        }
        if (step === 1) {
          if (buf[1] !== 0) throw new Error('SOCKS credentials rejected')
          step = 2
          sendConnect()
          return
        }
        if (step === 2) {
          if (buf[1] !== 0) {
            const codes = { 1: 'general failure', 3: 'network unreachable', 4: 'host unreachable', 5: 'refused' }
            throw new Error(`SOCKS could not connect (${codes[buf[1]] || buf[1]})`)
          }
          step = 3
          const plain = (target.port || 443) === 80
          const t = plain ? sock : tls.connect({ socket: sock, servername: target.host })
          const fire = () => t.write(rawGet(target))
          if (plain) fire()
          else t.once('secureConnect', fire)
          let body = ''
          t.on('data', d => { body += d.toString('utf8') })
          t.on('close', () => {
            clearTimeout(timer)
            const status = Number(body.match(/^HTTP\/1\.[01] (\d{3})/)?.[1] || 0)
            resolve({ status, body })
          })
          t.on('error', fail)
          t.setTimeout(timeout, () => { t.destroy(); fail(new Error('SOCKS request timed out')) })
        }
      } catch (err) { fail(err) }
    })

    function sendConnect() {
      const host = Buffer.from(target.host)
      const port = Number(target.port || 443)
      sock.write(Buffer.concat([Buffer.from([5, 1, 0, 3, host.length]), host, Buffer.from([port >> 8, port & 255])]))
    }
  })
}

const TARGET = { host: 'api.ipify.org', path: '/?format=json' }

/**
 * DNS-path check: resolve and fetch a host through the proxy tunnel. This
 * confirms the target is reachable through that path; it cannot distinguish
 * which upstream recursive resolver the proxy provider uses.
 */
export async function dnsLeak(proxy, timeout = 12000) {
  const started = Date.now()
  try {
    // Port 80 only — ip-api answers there, and a plain-HTTP host makes the
    // resolver path visible rather than hidden behind TLS.
    const result = proxy.protocol === 'socks5'
      ? await viaSocks(proxy, { host: 'ip-api.com', path: '/json/8.8.8.8?fields=countryCode', port: 80 }, timeout,
          proxy.username ? { username: proxy.username, password: proxy.password } : null)
      : await viaHttp(proxy, { host: 'ip-api.com', path: '/json/8.8.8.8?fields=countryCode', port: 80 }, timeout,
          proxy.username ? 'Basic ' + Buffer.from(`${proxy.username}:${proxy.password}`).toString('base64') : '')
    const country = result.body.match(/"countryCode":"([A-Z]{2})"/)?.[1] || ''
    return { ok: result.status === 200 && Boolean(country), country, status: result.status, ms: Date.now() - started }
  } catch (err) {
    return { ok: false, error: err.message, ms: Date.now() - started }
  }
}

export async function testProxy(proxy, timeout = 15000) {
  const authHeader = proxy.username
    ? 'Basic ' + Buffer.from(`${proxy.username}:${proxy.password}`).toString('base64')
    : ''
  const auth = proxy.username ? { username: proxy.username, password: proxy.password } : null
  const started = Date.now()
  const result = proxy.protocol === 'socks5'
    ? await viaSocks(proxy, TARGET, timeout, auth)
    : await viaHttp(proxy, TARGET, timeout, authHeader)
  const ip = result.body.match(/(\d{1,3}(?:\.\d{1,3}){3})/)?.[1] || ''
  return { ok: result.status === 200 && Boolean(ip), ip, status: result.status, ms: Date.now() - started,
    ...(!ip ? { error: 'Proxy did not return a valid exit IP' } : {}) }
}

/**
 * Real routing for an IP: ASN, who holds it, and which country it actually
 * sits in. ip-api's ASN *and* country fields are stale on leased carrier
 * ranges — it put 17 of 30 London IPs in Paris with no ASN — which made a
 * single-ASN block look like four separate networks and ready to flag exits as
 * foreign. ipinfo is accurate here; RIPE is the fallback for the ASN.
 */
async function realRouting(ip) {
  try {
    const res = await fetch(`https://ipinfo.io/${ip}/json`, { signal: AbortSignal.timeout(8000) })
    const json = await res.json()
    const asn = /^AS\d+/.exec(json.org || '')?.[0] || ''
    const holder = String(json.org || '').replace(/^AS\d+\s*/, '')
    if (asn) return { asn, holder, country: json.country || '' }
  } catch { /* fall through */ }
  try {
    const res = await fetch(`https://stat.ripe.net/data/prefix-overview/data.json?resource=${ip}`,
      { signal: AbortSignal.timeout(8000) })
    const json = await res.json()
    const first = (json.data?.asns || [])[0]
    if (first) return { asn: `AS${first.asn}`, holder: first.holder || '', country: '' }
  } catch { /* give up quietly; ip-api below still answers */ }
  return null
}

/**
 * Look the exit IP up and classify what kind of network it really is.
 * Datacenter ranges are the single biggest cause of filtered reviews, so this
 * is a verdict rather than a nicety: trust the routing, not the vendor label.
 */
export async function classify(ip) {
  if (!ip) return { kind: 'unknown' }
  try {
    const res = await fetch(
      `http://ip-api.com/json/${ip}?fields=status,countryCode,isp,org,as,hosting,mobile,proxy`,
      { signal: AbortSignal.timeout(8000) },
    )
    const data = await res.json()
    if (data.status !== 'success') return { kind: 'unknown', note: data.message || '' }
    const route = await realRouting(ip)
    const asn = route?.asn || String(data.as || '').split(' ')[0] || ''
    let kind = 'residential'
    if (data.mobile) kind = 'mobile'
    else if (data.hosting) kind = 'datacenter'
    // Known consumer/residential ISPs that ip-api marks as hosting.
    const resIsp = /sky|virgin|bt |talktalk|plusnet|ee |o2|vodafone|three|hyperoptic|community fibre|zen internet/i.test(data.isp || '')
    if (kind === 'datacenter' && resIsp) kind = 'residential'
    return {
      kind,
      isp: route?.holder || data.isp || '',
      asn,
      country: route?.country || data.countryCode || '',
      proxyFlag: Boolean(data.proxy),
    }
  } catch {
    return { kind: 'unknown' }
  }
}

export function proxyString(proxy) {
  const auth = proxy.username ? `${encodeURIComponent(proxy.username)}:${encodeURIComponent(proxy.password)}@` : ''
  return `${proxy.protocol}://${auth}${proxy.host}:${proxy.port}`
}
