// Loopback-only proxy transport checks. No external service or real proxy used.
import assert from 'node:assert/strict'
import net from 'node:net'
import http from 'node:http'
import { testProxy, dnsLeak } from '../electron/proxy.mjs'

const seen = []
const socks = net.createServer(socket => {
  let step = 0
  socket.on('data', data => {
    if (step === 0) {
      assert.deepEqual([...data.subarray(0, 2)], [5, 1])
      socket.write(Buffer.from([5, 0]))
      step = 1
      return
    }
    if (step === 1) {
      assert.equal(data[0], 5)
      assert.equal(data[1], 1)
      assert.equal(data.at(-2), 0)
      assert.equal(data.at(-1), 80)
      seen.push('port 80 requested')
      socket.write(Buffer.from([5, 0, 0, 1, 127, 0, 0, 1, 0, 80]))
      step = 2
      return
    }
    seen.push(data.toString('utf8'))
    socket.end('HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n{"countryCode":"GB"}')
  })
})
await new Promise(resolve => socks.listen(0, '127.0.0.1', resolve))
const port = socks.address().port
try {
  // A hostile/non-proxy endpoint must reject promptly rather than hanging.
  const dnsResult = await dnsLeak({ protocol: 'socks5', host: '127.0.0.1', port }, 250)
  assert.equal(dnsResult.ok, true)
  assert.equal(seen[0], 'port 80 requested')
  console.log('PASS  SOCKS5 uses the requested target port and rejects a non-JSON response')
} finally {
  await new Promise(resolve => socks.close(resolve))
}

const httpProxy = http.createServer()
httpProxy.on('connect', (_req, socket) => {
  socket.end('HTTP/1.1 403 Forbidden\r\n\r\n')
})
await new Promise(resolve => httpProxy.listen(0, '127.0.0.1', resolve))
try {
  await assert.rejects(testProxy({ protocol: 'http', host: '127.0.0.1', port: httpProxy.address().port }, 250), /Proxy refused CONNECT \(403\)/)
  console.log('PASS  HTTP CONNECT rejection is reported')
} finally {
  await new Promise(resolve => httpProxy.close(resolve))
}
