import React, { useCallback, useEffect, useState } from 'react';
import ReportView from './ReportView';

const BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';
const DARK = { bg: '#07102b', card: '#0e1a3d', nav: '#0b1120', line: '#23346b', text: '#f4f7ff', soft: '#dbe4ff', muted: '#9aabda', dim: '#6f80b0', blue: '#1677ff', green: '#22d38a', amber: '#ffb020', red: '#ff5563', cyan: '#22b8ff' };
const LIGHT = { bg: '#eef2fb', card: '#ffffff', nav: '#ffffff', line: '#d8e0f2', text: '#0f1a3a', soft: '#27365f', muted: '#5a6a95', dim: '#8593b8', blue: '#1668e3', green: '#079669', amber: '#c77700', red: '#d92d43', cyan: '#0284c7' };
const AGENTS = [['fundamental', 'Fundamental', 'var(--green)'], ['technical', 'Technical', 'var(--blue)'], ['news', 'News & Sentiment', 'var(--amber)'], ['risk', 'Risk Analysis', 'var(--red)']];
const TABS = [['market', 'Market Data'], ...AGENTS, ['report', 'Research Report'], ['db', 'Database']];
const PERIODS = { '1mo': '1M', '3mo': '3M', '6mo': '6M', '1y': '1Y' };

const CSS = `
#root{width:100%!important;max-width:none!important;margin:0!important;border:0!important;text-align:left}
.dx{min-height:100vh;background:var(--bg);color:var(--text);font:14px system-ui,sans-serif}
.dx *{box-sizing:border-box}
.dx header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding:16px 24px;border-bottom:1px solid var(--line);background:linear-gradient(100deg,var(--nav) 55%,#4b2bb055,var(--nav))}
.dx h1{font-size:20px;font-weight:800;margin:0;margin-right:auto;color:var(--text)}
.dx h3{font-size:15px;font-weight:700;margin:0 0 10px;color:var(--text)}
.dx .layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:16px;padding:16px}
.dx aside,.dx main{display:flex;flex-direction:column;gap:14px;min-width:0}
.dx .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;min-width:0}
.dx button{background:var(--blue);color:#fff;border:1px solid transparent;border-radius:8px;padding:9px 15px;font-weight:600;cursor:pointer}
.dx button.off{background:var(--card);color:var(--soft);border-color:var(--line)}
.dx button.gold{background:transparent;color:var(--amber);border-color:var(--amber)}
.dx button.link{background:none;color:var(--soft);padding:6px}
.dx .row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;width:100%}
.dx input,.dx select{background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:10px}
.dx input{flex:1;min-width:180px}
.dx small{color:var(--muted);font-size:12px;display:block}
.dx a{color:var(--cyan)}
.dx .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.dx .grid b{display:block;font-size:17px;overflow-wrap:anywhere}
.dx ul{list-style:disc;padding-left:18px;margin:8px 0;line-height:1.7;color:var(--soft)}
.dx .table{max-height:380px;overflow:auto}
.dx table{width:100%;border-collapse:collapse}
.dx th,.dx td{padding:9px;text-align:right;border-bottom:1px solid var(--line)}
.dx th{position:sticky;top:0;background:var(--card);color:var(--muted)}
.dx th:first-child,.dx td:first-child{text-align:left}
.dx tr.target-row td{background:#1677ff1c;font-weight:700}
@media(max-width:900px){.dx .layout{grid-template-columns:minmax(0,1fr)}}
`;

async function api(path, token, method = 'GET', body) {
  const res = await fetch(`${BASE}/api${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new Error('Backend se connect nahi ho paya (port 8000).'); });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(Array.isArray(d) ? d.map((e) => e.msg).join('. ') : d || 'Something went wrong');
  }
  return data;
}

const fmt = (n) => Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });
const short = (n) => new Intl.NumberFormat('en-US', { notation: 'compact' }).format(n);
const ago = (s) => {
  const t = new Date(/Z|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`);
  const m = Math.max(0, Math.round((Date.now() - t) / 60000));
  return m < 60 ? `${m} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : `${Math.floor(m / 1440)} d ago`;
};

const tone = (label) => {
  const l = String(label).toLowerCase();
  if (['strong', 'uptrend', 'positive', 'low'].includes(l)) return '#059669';
  if (['moderate', 'sideways', 'neutral', 'mixed'].includes(l)) return '#d97706';
  return l === 'unavailable' ? '#64748b' : '#dc2626';
};

const Badge = ({ label }) => (
  <span style={{ background: tone(label), color: '#fff', borderRadius: 6, padding: '2px 8px', fontSize: 12, fontWeight: 700 }}>{label}</span>
);

function Chart({ title, dates, lines, refs = [] }) {
  const all = lines.flatMap(([, v]) => v || []).filter((v) => v != null);
  if (all.length < 2) return null;
  const min = Math.min(...all, ...refs), max = Math.max(...all, ...refs);
  const y = (v) => 190 - ((v - min) / (max - min || 1)) * 180;
  return (
    <div className="card">
      <h3>{title}</h3>
      <div className="row" style={{ justifyContent: 'flex-start' }}>
        {lines.map(([name, , color]) => <span key={name} style={{ color }}>━ {name}</span>)}
      </div>
      <svg viewBox="0 0 700 200" preserveAspectRatio="none" style={{ width: '100%', height: 200 }}>
        {refs.map((v) => <line key={v} x1="0" x2="700" y1={y(v)} y2={y(v)} stroke="var(--dim)" strokeDasharray="4 4" />)}
        {lines.map(([name, values, color]) => (
          <polyline key={name} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke"
            points={(values || []).map((v, i) => (v == null ? null : `${(i / (values.length - 1)) * 700},${y(v)}`)).filter(Boolean).join(' ')} />
        ))}
      </svg>
      <div className="row"><small>{dates[0]}</small><small>{fmt(min)} to {fmt(max)}</small><small>{dates[dates.length - 1]}</small></div>
    </div>
  );
}

function AgentCard({ title, color, agent, full }) {
  const ok = agent.status === 'success';
  const numbers = agent.counts || agent.metrics || {};
  return (
    <div className="card" style={{ borderColor: color }}>
      <h3>{title} Agent <Badge label={agent.label} /></h3>
      <small>status: {agent.status}{ok && ' | ✓ Supervisor Validated'}</small>
      {full && <p>{agent.summary}</p>}
      {full && (
        <div className="grid">
          {Object.entries(numbers).map(([k, v]) => <div key={k} className="card"><b>{v ?? 'N/A'}</b><small>{k}</small></div>)}
        </div>
      )}
      {full && agent.articles?.map((a) => (
        <p key={a.url}>
          <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
          <small>{a.source}, {a.date} <Badge label={a.sentiment} /></small>
        </p>
      ))}
      <ul>{(agent.insights || []).slice(0, full ? 20 : 3).map((x) => <li key={x}>{x}</li>)}</ul>
      {full && agent.conflicts?.map((c) => <p key={c} style={{ color: 'var(--red)' }}>⚠ {c}</p>)}
      {full && agent.limitations?.length > 0 && (
        <div className="card" style={{ borderColor: 'var(--amber)' }}>
          <b style={{ color: 'var(--amber)' }}>Limitations</b>
          <ul>{agent.limitations.map((x) => <li key={x} style={{ color: 'var(--amber)' }}>{x}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

export default function Dashboard({ user, onLogout }) {
  const token = localStorage.getItem('token') || '';
  let email = 'user';
  try { email = (typeof user === 'string' ? JSON.parse(user) : user)?.email || email; } catch { /* default */ }

  const [theme, setTheme] = useState(localStorage.getItem('sr_theme') || 'dark');
  const [ticker, setTicker] = useState('RELIANCE');
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState([]);
  const [market, setMarket] = useState(localStorage.getItem(`market:${email}`) || 'NSE');
  const [period, setPeriod] = useState(localStorage.getItem(`period:${email}`) || '1y');
  const [tab, setTab] = useState('market');
  const [result, setResult] = useState(null);
  const [peers, setPeers] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [history, setHistory] = useState([]);
  const [watchlist, setWatchlist] = useState([]);
  const [schema, setSchema] = useState(null);
  const T = theme === 'dark' ? DARK : LIGHT;

  useEffect(() => { localStorage.setItem('sr_theme', theme); }, [theme]);
  useEffect(() => {
    localStorage.setItem(`market:${email}`, market);
    localStorage.setItem(`period:${email}`, period);
  }, [email, market, period]);

  const refresh = useCallback(() => {
    api('/research/history', token).then(setHistory).catch(() => {});
    api('/watchlist', token).then(setWatchlist).catch(() => {});
    api('/db/schema', token).then(setSchema).catch(() => {});
  }, [token]);
  useEffect(() => { refresh(); }, [refresh]);

  useEffect(() => {
    setMatches([]);
    if (query.trim().length < 2) return;
    let active = true;
    const timer = setTimeout(() => {
      api(`/universe?q=${encodeURIComponent(query)}`, token).then((r) => active && setMatches(r)).catch(() => {});
    }, 400);
    return () => { active = false; clearTimeout(timer); };
  }, [query, token]);

  async function run(t = ticker, m = market, p = period) {
    if (!t.trim() || busy) return;
    setTicker(t); setMarket(m); setPeriod(p); setQuery(''); setBusy(true); setError(''); setPeers([]);
    try {
      const data = await api('/research', token, 'POST', { ticker: t.trim(), market: m, period: p });
      setResult(data);
      // Optional Peer Comparison fetch (fails silently if endpoint is not added yet)
      api(`/peers/${encodeURIComponent(data.ticker)}?market=${encodeURIComponent(data.market)}`, token)
        .then((res) => setPeers(res?.peers || []))
        .catch(() => setPeers([]));
      refresh();
    } catch (e) {
      setResult(null);
      setError(e.message);
    }
    setBusy(false);
  }

  async function submit() {
    const q = ticker.trim();
    if (!q) return;
    setError('');
    try {
      const found = await api(`/universe?q=${encodeURIComponent(q)}`, token);
      const Q = q.toUpperCase();
      const hit = found.find((s) => s.ticker === Q && s.market === market)
        || found.find((s) => s.market === market)
        || found[0];
      if (hit) run(hit.ticker, hit.market);
      else setError(`"${q}" naam ki koi listed company nahi mili. Spelling ya poora naam try karo.`);
    } catch (e) {
      setError(e.message);
    }
  }

  const updateList = (path, method, body) => api(path, token, method, body).then(refresh).catch((e) => setError(e.message));

  const rows = result?.rows || [];
  const last = rows[rows.length - 1];
  const prev = rows[rows.length - 2];
  const change = last && prev ? ((last.close - prev.close) / prev.close) * 100 : 0;
  const cur = result?.market === 'US' ? '$' : '₹';
  const agents = result?.agents;
  const cap = agents?.fundamental?.profile?.market_cap;
  const charts = agents?.technical?.charts;
  const maxVol = Math.max(...rows.map((r) => r.volume), 1);
  const active = AGENTS.find((a) => a[0] === tab);
  const vars = Object.fromEntries(Object.entries(T).map(([k, v]) => [`--${k}`, v]));

  // 1-Sigma 1-Month Forward Scenario calculation for Risk tab
  const volAnnual = Number(agents?.risk?.metrics?.['volatility annual pct'] ?? 0);
  const monthlySigma = volAnnual > 0 ? volAnnual / 100 / Math.sqrt(12) : 0;
  const lowBand = last && monthlySigma > 0 ? last.close * (1 - monthlySigma) : null;
  const highBand = last && monthlySigma > 0 ? last.close * (1 + monthlySigma) : null;

  // News Sentiment breakdown counts
  const newsArticles = agents?.news?.articles || [];
  const posCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'positive').length;
  const negCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'negative').length;
  const neuCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'neutral').length;

  return (
    <div className="dx" style={vars}>
      <style>{CSS}</style>
      <header>
        <h1>📊 MULTI-AGENT STOCK RESEARCH ANALYST</h1>
        <span>✅ Authenticated</span>
        <button className="off" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? '☀ Light' : '🌙 Dark'}</button>
        <span>👤 {email}</span>
        <button style={{ background: '#7a1f3d' }} onClick={onLogout}>Logout</button>
      </header>

      <div className="layout">
        <aside>
          <div className="card">
            <h3>🕘 Search history</h3>
            {history.map((h) => (
              <button key={h.market + h.ticker} className="link row" onClick={() => run(h.ticker, h.market, h.period)}>
                <span>{h.ticker}</span><small>{h.market}, {ago(h.created_at)}</small>
              </button>
            ))}
            {!history.length && <small>No searches yet</small>}
          </div>
          <div className="card">
            <h3>⭐ Saved watchlist</h3>
            {watchlist.map((w) => (
              <div key={w.ticker} className="row">
                <button className="link" onClick={() => run(w.ticker, history.find((h) => h.ticker === w.ticker)?.market || market)}>★ {w.ticker}</button>
                <button className="link" aria-label={`Remove ${w.ticker}`} onClick={() => updateList(`/watchlist/${encodeURIComponent(w.ticker)}`, 'DELETE')}>🗑</button>
              </div>
            ))}
            {!watchlist.length && <small>No saved stocks</small>}
          </div>
          <div className="card" style={{ background: 'linear-gradient(160deg,#0b3aa8,#2a1d7a)', color: '#fff', textAlign: 'center', padding: 24 }}>
            <b>Smarter Research.<br />Better Decisions.</b><p>Powered by Multi-Agent AI</p>
          </div>
        </aside>

        <main>
          <form className="card row" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <input value={ticker} placeholder="Company name ya ticker" aria-label="Company or ticker"
              onChange={(e) => { setTicker(e.target.value); setQuery(e.target.value); }} />
            <select value={market} onChange={(e) => setMarket(e.target.value)}>{['NSE', 'BSE', 'US'].map((m) => <option key={m}>{m}</option>)}</select>
            <select value={period} onChange={(e) => setPeriod(e.target.value)}>{Object.entries(PERIODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <button disabled={busy}>{busy ? 'Running Agents…' : '▶ Run Research'}</button>
            <button type="button" className="gold" onClick={() => ticker.trim() && updateList('/watchlist', 'POST', { ticker })}>
              {watchlist.some((w) => w.ticker === ticker.trim().toUpperCase()) ? '★ Saved' : '☆ Save Stock'}
            </button>
          </form>

          {matches.length > 0 && (
            <div className="card">
              {matches.map((s) => (
                <button key={s.market + s.ticker} className="link row" onClick={() => run(s.ticker, s.market)}>
                  <span>{s.name}</span><small>{s.ticker} ({s.market})</small>
                </button>
              ))}
            </div>
          )}

          {error && <div className="card" role="alert" style={{ color: 'var(--red)' }}>{error}</div>}

          <div className="row" style={{ justifyContent: 'flex-start' }}>
            {TABS.map(([id, label]) => <button key={id} className={tab === id ? '' : 'off'} onClick={() => setTab(id)}>{label}</button>)}
          </div>

          {tab === 'db' && (
            <div className="card">
              <h3>Database Schema Status ({schema?.database || 'loading'})</h3>
              {result && <p>Latest synced: Task #{result.task_id} ({result.ticker})</p>}
              <div className="grid">{schema?.tables.map((t) => <div key={t.name} className="card"><b>{t.row_count} rows</b><small>{t.name}</small></div>)}</div>
            </div>
          )}
          {tab !== 'db' && !result && <div className="card">{busy ? 'Agents research kar rahe hain…' : 'Run Research dabao.'}</div>}

          {tab === 'market' && last && (
            <>
              <div className="card">
                <div className="row">
                  <h3>Key Metrics: {result.ticker} ({result.market})</h3>
                  <span>{Object.entries(PERIODS).map(([k, v]) => <button key={k} className={result.period === k ? '' : 'off'} onClick={() => run(result.ticker, result.market, k)}>{v}</button>)}</span>
                </div>
                <p><Badge label={result.source.live ? 'low' : 'unavailable'} /> {result.source.live ? 'Live data: Yahoo Finance' : 'Sample data'}</p>
                <div className="grid">
                  {[
                    ['Last price', cur + fmt(last.close)],
                    ['Day change', `${change.toFixed(2)}%`],
                    ['Period high', cur + fmt(Math.max(...rows.map((r) => r.high)))],
                    ['Period low', cur + fmt(Math.min(...rows.map((r) => r.low)))],
                    ['Market cap', cap ? cur + short(cap) : 'N/A'],
                  ].map(([l, v]) => <div key={l} className="card"><b>{v}</b><small>{l}</small></div>)}
                </div>
              </div>

              <Chart title="Historical Stock Price" dates={rows.map((r) => r.date)} lines={[['Close', rows.map((r) => r.close), 'var(--cyan)']]} />

              <div className="card">
                <h3>Volume</h3>
                <svg viewBox="0 0 700 80" preserveAspectRatio="none" style={{ width: '100%', height: 80 }}>
                  {rows.map((r, i) => <rect key={r.date} x={(i * 700) / rows.length} y={80 - (r.volume / maxVol) * 80} width={(700 / rows.length) * 0.7} height={(r.volume / maxVol) * 80} fill="var(--blue)" />)}
                </svg>
              </div>

              <div className="grid">{AGENTS.map(([id, title, color]) => agents[id] && <AgentCard key={id} title={title} color={color} agent={agents[id]} />)}</div>

              <div className="card">
                <h3>Supervisor Agent: Research Workflow</h3>
                <div className="row">
                  {[['Fetch Data', true], ...AGENTS.map(([id, title]) => [title, agents[id]?.status === 'success']), ['Report', !!result.research_report]].map(([n, ok]) => <span key={n}>{ok ? '✅' : '❌'} {n}</span>)}
                </div>
              </div>

              <div className="card table">
                <table>
                  <thead><tr>{['Date', 'Open', 'High', 'Low', 'Close', 'Volume'].map((h) => <th key={h}>{h}</th>)}</tr></thead>
                  <tbody>
                    {[...rows].reverse().map((r) => (
                      <tr key={r.date}><td>{r.date}</td><td>{fmt(r.open)}</td><td>{fmt(r.high)}</td><td>{fmt(r.low)}</td><td>{fmt(r.close)}</td><td>{short(r.volume)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="card">
                <h3>Data Quality Verification Log</h3>
                {result.log.map((s) => <p key={s.step}>{s.status === 'ok' ? '✅' : '⚠'} <b>{s.step}</b><small>{s.detail}</small></p>)}
                <small>Source: <a href={result.source.url} target="_blank" rel="noreferrer">Yahoo Finance</a>, {new Date(result.source.retrieved_at).toLocaleString()}</small>
              </div>
              <button onClick={() => setTab('report')}>View Full Research Report</button>
            </>
          )}

          {/* News Sentiment Count Breakdown (NEW) */}
          {result && tab === 'news' && newsArticles.length > 0 && (
            <div className="grid">
              <div className="card"><b>{newsArticles.length}</b><small>Articles Evaluated</small></div>
              <div className="card" style={{ borderColor: 'var(--green)' }}><b style={{ color: 'var(--green)' }}>{posCount}</b><small>Positive</small></div>
              <div className="card" style={{ borderColor: 'var(--red)' }}><b style={{ color: 'var(--red)' }}>{negCount}</b><small>Negative</small></div>
              <div className="card" style={{ borderColor: 'var(--amber)' }}><b style={{ color: 'var(--amber)' }}>{neuCount}</b><small>Neutral</small></div>
            </div>
          )}

          {/* 1-Sigma Forward Scenario Projection (NEW) */}
          {result && tab === 'risk' && lowBand !== null && highBand !== null && (
            <div className="card" style={{ borderColor: 'var(--amber)' }}>
              <h3>📈 1-Sigma Forward Scenario Projection (1 Month)</h3>
              <div className="grid">
                <div className="card"><b>{cur}{fmt(lowBand)}</b><small>Bearish Scenario (-1σ)</small></div>
                <div className="card"><b>{cur}{fmt(last.close)}</b><small>Base Case (Current)</small></div>
                <div className="card"><b>{cur}{fmt(highBand)}</b><small>Bullish Scenario (+1σ)</small></div>
                <div className="card"><b>{volAnnual.toFixed(2)}%</b><small>Annualized Volatility</small></div>
              </div>
            </div>
          )}

          {result && active && agents[tab] && <AgentCard title={active[1]} color={active[2]} agent={agents[tab]} full />}

          {/* Peer Benchmark Comparison Matrix (NEW) */}
          {result && tab === 'fundamental' && peers.length > 0 && (
            <div className="card table">
              <h3>Peer Benchmark Comparison Matrix</h3>
              <table>
                <thead>
                  <tr>{['Rank', 'Ticker', 'P/E', 'P/B', 'ROE %', 'Net Margin %', 'D/E', 'Rev Growth %'].map((h) => <th key={h}>{h}</th>)}</tr>
                </thead>
                <tbody>
                  {peers.map((p) => (
                    <tr key={p.ticker} className={p.is_target ? 'target-row' : ''}>
                      <td>#{p.rank}</td>
                      <td>{p.ticker}</td>
                      <td>{p.pe_ratio ?? 'N/A'}</td>
                      <td>{p.pb_ratio ?? 'N/A'}</td>
                      <td>{p.roe_pct ?? 'N/A'}</td>
                      <td>{p.net_margin_pct ?? 'N/A'}</td>
                      <td>{p.debt_to_equity ?? 'N/A'}</td>
                      <td>{p.rev_growth_pct ?? 'N/A'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === 'technical' && charts && (
            <>
              <Chart title="Price and moving averages" dates={charts.dates} lines={[['Close', charts.close, 'var(--blue)'], ['SMA 20', charts.sma20, 'var(--amber)'], ['SMA 50', charts.sma50, 'var(--green)'], ['EMA 12', charts.ema12, 'var(--red)']]} />
              <Chart title="RSI (14)" dates={charts.dates} refs={[30, 70]} lines={[['RSI', charts.rsi14, 'var(--blue)']]} />
              <Chart title="MACD" dates={charts.dates} refs={[0]} lines={[['MACD', charts.macd, 'var(--blue)'], ['Signal', charts.macd_signal, 'var(--amber)']]} />
            </>
          )}
          {result && tab === 'report' && <ReportView report={result.research_report} taskId={result.task_id} theme={T} />}
        </main>
      </div>
    </div>
  );
}