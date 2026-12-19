// SENSEI: Vercel serverless function that forwards /api/* and /static/* to the
// backend on Hugging Face Spaces, so the browser only ever talks to Vercel
// (no CORS setup, and the backend URL lives in one env var).
//
// Vercel env var: SENSEI_BACKEND_URL = https://<hf-user>-<space-name>.hf.space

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
    if (!HOP_BY_HOP.has(k.toLowerCase()) && v !== undefined) headers[k] = Array.isArray(v) ? v.join(', ') : v
  }
  headers['accept-encoding'] = 'identity'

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
    res.end(JSON.stringify({ code: 502, msg: `Backend unreachable (it may be waking up): ${err?.message || err}`, data: null }))
    return
  }

  res.statusCode = upstream.status
  upstream.headers.forEach((value, key) => {
    const k = key.toLowerCase()
    if (!HOP_BY_HOP.has(k) && k !== 'content-encoding') res.setHeader(key, value)
  })
  const buf = Buffer.from(await upstream.arrayBuffer())
  res.setHeader('content-length', String(buf.length))
  res.end(method === 'HEAD' ? undefined : buf)
}
