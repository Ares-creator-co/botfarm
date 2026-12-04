// Byteful proxy helpers. Their API issues one sticky session per account:
// a username carrying country + session token + TTL, on a per-session port.
// Keys come from the dashboard at dashboard.byteful.com/developer/api-key.

const BASE = 'https://api.byteful.com/1.0/public'
/** Byteful reject anything longer; 7d is their documented ceiling here. */
export const MAX_TTL = '7d'

function headers(publicKey, privateKey) {
  return { 'X-API-Public-Key': publicKey, 'X-API-Private-Key': privateKey, Accept: 'application/json' }
}

async function call(path, publicKey, privateKey) {
  if (!publicKey || !privateKey) throw new Error('Byteful public and private keys are needed')
  const res = await fetch(`${BASE}${path}`, { headers: headers(publicKey, privateKey), signal: AbortSignal.timeout(20000) })
  const json = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(json.message || `Byteful returned HTTP ${res.status}`)
  return json
}

/** Bytes left on the residential plan, so the UI can warn before a run. */
export async function summary(publicKey, privateKey) {
  const json = await call('/user/residential/summary', publicKey, privateKey)
  const d = json.data || {}
  return {
    users: d.proxy_user_ids || [],
    total: Number(d.residential_bytes) || 0,
    left: Number(d.residential_bytes_left) || 0,
    used: Number(d.residential_bytes_used) || 0,
  }
}

/**
 * Bought static IPs already on the account, ready to import. These are the
 * permanent ones — no session token, no expiry — so they are imported as ISP
 * proxies and marked sticky.
 */
export async function ownedStatic({ publicKey, privateKey, country = 'gb' }) {
  const json = await call(`/user/proxy/search?proxy_type=isp&country_id=${country}&per_page=100`, publicKey, privateKey)
  return (json.data || [])
    .filter(p => p.proxy_ip_address && (p.proxy_http_port || p.proxy_socks5_port))
    .map((p, i) => ({
      label: `Byteful static ${String(i + 1).padStart(3, '0')}`,
      kind: 'isp',
      protocol: 'http',
      host: p.proxy_ip_address,
      port: String(p.proxy_http_port || p.proxy_socks5_port),
      username: p.default_proxy_user_username || '',
      password: p.default_proxy_user_password || '',
      country: String(p.country_id || country).toUpperCase(),
      sticky: true,
      notes: [p.asn_name, p.city_name].filter(Boolean).join(' · ') || 'Byteful static residential',
    }))
}

/**
 * Generate `count` sticky sessions. Each is parsed into the shape the store
 * keeps, complete with the reasoning in `notes` — these are build artefacts,
 * not bought IPs, and their session token is what makes them sticky.
 */
export async function buildSessions({ publicKey, privateKey, proxyUserId, count, country = 'gb', ttl = MAX_TTL }) {
  const n = Math.min(200, Math.max(1, Number(count) || 1))
  const user = proxyUserId || (await summary(publicKey, privateKey)).users[0]
  if (!user) throw new Error('No Byteful proxy user on this account')
  const qs = new URLSearchParams({
    list_count: String(n),
    list_format: 'http',
    country_id: country.toLowerCase(),
    list_session_type: 'sticky',
    list_session_ttl: ttl,
    proxy_user_id: user,
  })
  const json = await call(`/user/residential/list?${qs}`, publicKey, privateKey)
  return (json.data || []).map((line, i) => {
    const url = new URL(line)
    const session = decodeURIComponent(url.username).match(/_s_([^_]+)/)?.[1] || ''
    return {
      label: `Byteful ${country.toUpperCase()} ${String(i + 1).padStart(3, '0')}`,
      kind: 'residential',
      protocol: 'http',
      host: url.hostname,
      port: url.port,
      username: decodeURIComponent(url.username),
      password: decodeURIComponent(url.password),
      country: country.toUpperCase(),
      sticky: true,
      notes: `Byteful stick ${session}, ${ttl} session, traffic metered`,
    }
  })
}
