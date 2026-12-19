// Sensei: Vercel serverless function that forwards /api/* and /static/* to the backend
// (Render), so the browser only talks to this site: session cookies stay first-party and
// HttpOnly, and there is no CORS to open up.
//
// Vercel env vars:
//   SENSEI_BACKEND_URL   = https://<service>.onrender.com
//   SENSEI_PROXY_SECRET  = the same random value as on the backend. The backend then refuses
//                          requests that skip this proxy, and trusts the visitor IP it sends.

// Only these request headers go to the backend; anything else (including a forged
// x-sensei-proxy or x-sensei-client-ip) is dropped.
const FORWARD = new Set([
  'accept', 'accept-language', 'content-type', 'cookie', 'origin', 'referer', 'user-agent',
  'x-sensei', 'range', 'if-none-match', 'if-modified-since',
])

const HOP_BY_HOP = new Set([
  'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te',
  'trailer', 'transfer-encoding', 'upgrade', 'host', 'content-length',
])

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = []
    req.on('data', c => chunks.push(typeof c === 'string' ? Buffer.from(c) : c))
    req.on('end', () => resolve(Buffer.concat(chunks)))
    req.on('error', reject)
  })
}

export default async function handler(req, res) {
  const backend = (process.env.SENSEI_BACKEND_URL || '').trim().replace(/\/+$/, '')
  if (!backend) {
    res.statusCode = 500
    res.setHeader('content-type', 'application/json')
    res.end(JSON.stringify({ code: 500, msg: 'SENSEI_BACKEND_URL is not set in the Vercel project settings', data: null }))
    return
  }

  const incoming = new URL(req.url, 'http://localhost')
  const path = (incoming.searchParams.get('__path') || '').replace(/^\/+/, '')
  incoming.searchParams.delete('__path')
  if (!/^(api|static)\//.test(path)) {
    res.statusCode = 404
    res.end('Not found')
    return
  }
  const query = incoming.searchParams.toString()
  const target = `${backend}/${path}${query ? `?${query}` : ''}`

  const headers = {}
  for (const [k, v] of Object.entries(req.headers)) {
    const key = k.toLowerCase()
    if (FORWARD.has(key) && v !== undefined) headers[key] = Array.isArray(v) ? v.join(key === 'cookie' ? '; ' : ', ') : v
  }
  headers['accept-encoding'] = 'identity'
  headers['x-forwarded-proto'] = 'https'
  const secret = (process.env.SENSEI_PROXY_SECRET || '').trim()
  if (secret) {
    headers['x-sensei-proxy'] = secret
    // Vercel sets x-real-ip to the visitor's address; clients can't override it.
    const ip = String(req.headers['x-real-ip'] || req.socket?.remoteAddress || '').trim()
    if (ip) headers['x-sensei-client-ip'] = ip
  }

  const method = (req.method || 'GET').toUpperCase()
  let body
  if (method !== 'GET' && method !== 'HEAD') {
    body = req.body !== undefined && !Buffer.isBuffer(req.body) && typeof req.body === 'object'
      ? Buffer.from(JSON.stringify(req.body))
      : (Buffer.isBuffer(req.body) ? req.body : (typeof req.body === 'string' ? Buffer.from(req.body) : await readBody(req)))
  }

  let upstream
  try {
    upstream = await fetch(target, { method, headers, body, redirect: 'manual' })
  } catch (err) {
    res.statusCode = 502
    res.setHeader('content-type', 'application/json')
    res.end(JSON.stringify({ code: 502, msg: 'Sensei is waking up. Please try again in a minute.', data: null }))
    return
  }

  res.statusCode = upstream.status
  upstream.headers.forEach((value, key) => {
    const k = key.toLowerCase()
    if (!HOP_BY_HOP.has(k) && k !== 'content-encoding' && k !== 'set-cookie') res.setHeader(key, value)
  })
  // Several cookies can't be joined into one header, so pass each one on.
  const cookies = typeof upstream.headers.getSetCookie === 'function' ? upstream.headers.getSetCookie() : []
  if (cookies.length) res.setHeader('set-cookie', cookies)
  const buf = Buffer.from(await upstream.arrayBuffer())
  res.setHeader('content-length', String(buf.length))
  res.end(method === 'HEAD' ? undefined : buf)
}
