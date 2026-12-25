// Bounded warm-search check for make live-postgres. No configurable remote target.
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'

const api = 'http://127.0.0.1:8000/api'
const requests = 1000
const concurrency = 24
const tickers = [
  'SHOP', 'AAPL', 'NVDA', 'BRK-B', 'KO', 'V',
  'RELIANCE.NS', 'SUZLON.NS', 'INFY.NS', 'TCS.BO', 'HDFCBANK.BO', 'ITC.BO',
]

// Fail before making requests if any query would trigger remote discovery.
const pidFile = new URL('../.postgres-live/data/postmaster.pid', import.meta.url)
const socket = readFileSync(pidFile, 'utf8').split('\n')[4]
if (!/^\/tmp\/research-pg\.\w+$/.test(socket)) throw Error('Start make live-postgres first.')
const sql = `SELECT provider_symbol, id FROM instruments WHERE is_active AND provider_symbol IN
  (${tickers.map(ticker => `'${ticker}'`).join(',')})`
const rows = execFileSync('psql', ['-XAt', '-h', socket, '-p', '5432', '-d', 'research', '-c', sql],
  { encoding: 'utf8' })
const ids = new Map(rows.trim().split('\n').map(row => row.split('|')))
for (const ticker of tickers) {
  if (!ids.has(ticker)) throw Error(`Missing local listing ${ticker}. Check directory sync.`)
}

async function request(path, options) {
  const response = await fetch(api + path, {
    ...options,
    signal: AbortSignal.timeout(10000),
    redirect: 'error',
  })
  const text = await response.text()
  if (!response.ok) throw Error(`HTTP ${response.status}`)
  return { headers: response.headers, data: text && JSON.parse(text) }
}

async function register() {
  const { headers } = await request('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: `load-${randomUUID()}@example.com`, password: randomUUID() }),
  })
  const cookies = headers.getSetCookie().map(value => value.split(';')[0])
  const access = cookies.find(cookie => cookie.startsWith('access_token='))
  const refresh = cookies.find(cookie => cookie.startsWith('refresh_token='))
  if (!access || !refresh) throw Error('Session cookies missing')
  return { access, refresh }
}

async function search(session, ticker) {
  const { data } = await request(`/instruments/search?q=${encodeURIComponent(ticker)}&limit=25`, {
    headers: { Cookie: session.access },
  })
  if (data.provider_unavailable || String(data.items[0]?.id) !== ids.get(ticker)) {
    throw Error('Unexpected search result')
  }
}

async function benchmark(sessions) {
  const times = []
  const errors = {}
  let next = 0
  async function worker() {
    while (next < requests) {
      const i = next++
      const start = performance.now()
      try {
        await search(sessions[Math.floor(i / tickers.length) % sessions.length], tickers[i % tickers.length])
        times.push(performance.now() - start)
      } catch (error) {
        errors[error.message] = (errors[error.message] ?? 0) + 1
      }
    }
  }

  const start = performance.now()
  await Promise.all(Array.from({ length: concurrency }, worker))
  const seconds = (performance.now() - start) / 1000
  times.sort((a, b) => a - b)
  const percentile = p => times.length ? +times[Math.ceil(times.length * p) - 1].toFixed(1) : null
  console.log(JSON.stringify({
    sessions: sessions.length, concurrency, requests, successes: times.length, errors,
    seconds: +seconds.toFixed(3), successesPerSecond: +(times.length / seconds).toFixed(1),
    p50Ms: percentile(0.5), p95Ms: percentile(0.95), p99Ms: percentile(0.99),
  }, null, 2))
  if (times.length !== requests) process.exitCode = 1
}

const sessions = []
try {
  for (let i = 0; i < 2; i++) {
    const session = await register()
    sessions.push(session)
    for (const ticker of tickers) await search(session, ticker)
  }
  await benchmark(sessions)
} finally {
  await Promise.all(sessions.map(session => request('/auth/logout', {
    method: 'POST', headers: { Cookie: session.refresh },
  })))
}
