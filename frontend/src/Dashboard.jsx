import React, { useCallback, useEffect, useState } from 'react';
import ReportView from './ReportView';
import AiChatbot from "./components/AiChatbot";
import { AudioSummaryButton, RiskProfileSelector } from "./components/DashboardAddons";

const BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

const DARK = {
  bg: '#0b1220',
  panel: '#0f172a',
  card: '#111b2e',
  card2: '#0d1526',
  line: '#1e2c48',
  text: '#f1f5f9',
  soft: '#cbd5e1',
  muted: '#8da2c0',
  dim: '#5b6f8e',
  blue: '#2563eb',
  blueSoft: '#1d4ed826',
  green: '#10b981',
  greenBg: '#064e3b88',
  amber: '#f59e0b',
  amberBg: '#78350f66',
  red: '#ef4444',
  redBg: '#7f1d1d66',
  cyan: '#38bdf8',
  pink: '#f472b6',
};

const LIGHT = {
  bg: '#f1f5f9',
  panel: '#ffffff',
  card: '#ffffff',
  card2: '#f8fafc',
  line: '#e2e8f0',
  text: '#0f172a',
  soft: '#334155',
  muted: '#64748b',
  dim: '#94a3b8',
  blue: '#2563eb',
  blueSoft: '#dbeafe',
  green: '#059669',
  greenBg: '#d1fae5',
  amber: '#d97706',
  amberBg: '#fef3c7',
  red: '#dc2626',
  redBg: '#fee2e2',
  cyan: '#0284c7',
  pink: '#db2777',
};

const AGENTS = [
  ['fundamental', 'Fundamental & Peer Matrix', 'var(--green)'],
  ['technical', 'Technical', 'var(--blue)'],
  ['news', 'News & Sentiment', 'var(--amber)'],
  ['risk', 'Risk & Scenarios', 'var(--red)'],
];

const TABS = [
  ['market', 'Market Data'],
  ['fundamental', 'Fundamental & Peer Matrix'],
  ['technical', 'Technical'],
  ['news', 'News & Sentiment'],
  ['risk', 'Risk & Scenarios'],
  ['report', 'Full Research Report'],
  ['db', 'Database'],
];

const PERIODS = { '1mo': '1M', '3mo': '3M', '6mo': '6M', '1y': '1Y' };

const CSS = `
#root{width:100%!important;max-width:none!important;margin:0!important;padding:0!important;border:0!important;text-align:left}
.dx{min-height:100vh;background:var(--bg);color:var(--text);font:13.5px/1.45 'Inter',system-ui,-apple-system,sans-serif}
.dx *{box-sizing:border-box}
.dx-top{display:flex;flex-wrap:wrap;align-items:center;gap:12px;padding:12px 20px;background:var(--panel);border-bottom:1px solid var(--line)}
.dx-brand{display:flex;align-items:center;gap:10px;margin-right:auto}
.dx-brand h1{font-size:17px;font-weight:800;letter-spacing:.3px;margin:0;color:var(--text)}
.dx-brand small{font-size:11px;color:var(--muted);display:block;margin-top:1px}
.dx-pill{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid var(--line);background:var(--card2);color:var(--soft)}
.dx-pill.ok{background:var(--greenBg);color:var(--green);border-color:transparent}
.dx-search{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 20px;background:var(--panel);border-bottom:1px solid var(--line)}
.dx-search input,.dx-search select{background:var(--card2);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:13px;outline:none}
.dx-search input{flex:1;min-width:200px;max-width:380px}
.dx-search input:focus,.dx-search select:focus{border-color:var(--blue)}
.dx-btn{background:var(--blue);color:#fff;border:1px solid transparent;border-radius:8px;padding:8px 14px;font-size:12.5px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.dx-btn:hover{filter:brightness(1.08)}
.dx-btn:disabled{opacity:.6;cursor:not-allowed}
.dx-btn.amber{background:#d97706;color:#fff}
.dx-btn.ghost{background:var(--card2);color:var(--soft);border-color:var(--line)}
.dx-btn.danger{background:transparent;color:var(--soft);border-color:var(--line)}
.dx-btn.danger:hover{border-color:var(--red);color:var(--red)}
.dx-body{display:grid;grid-template-columns:235px minmax(0,1fr);min-height:calc(100vh - 115px)}
.dx-side{background:var(--panel);border-right:1px solid var(--line);padding:14px 12px;display:flex;flex-direction:column;gap:16px}
.dx-side h4{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:var(--muted);margin:0 0 8px 4px}
.dx-side-item{width:100%;display:flex;justify-content:space-between;align-items:center;gap:6px;background:transparent;border:1px solid transparent;border-radius:8px;padding:7px 8px;color:var(--text);cursor:pointer;text-align:left;font-size:12.5px}
.dx-side-item:hover{background:var(--card2);border-color:var(--line)}
.dx-side-sub{font-size:10.5px;color:var(--muted);display:block}
.dx-main{padding:18px 22px;display:flex;flex-direction:column;gap:16px;min-width:0}
.dx-heading{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px}
.dx-heading h2{font-size:19px;font-weight:700;margin:0;color:var(--text)}
.dx-tabs{display:flex;flex-wrap:wrap;gap:6px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.dx-tab{background:transparent;color:var(--muted);border:1px solid transparent;border-radius:7px;padding:7px 12px;font-size:12.5px;font-weight:600;cursor:pointer}
.dx-tab:hover{background:var(--card2);color:var(--text)}
.dx-tab.active{background:var(--blue);color:#fff}
.dx-card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}
.dx-card h3{font-size:14px;font-weight:700;margin:0 0 10px;color:var(--text);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.dx-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}
.dx-kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px}
.dx-kpi .lbl{font-size:11.5px;color:var(--muted);margin-bottom:4px}
.dx-kpi .val{font-size:19px;font-weight:800;color:var(--text);overflow-wrap:anywhere}
.dx-kpi .sub{font-size:11px;color:var(--dim);margin-top:3px}
.dx-two{display:grid;grid-template-columns:1.15fr 1fr;gap:14px}
.dx-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;text-transform:capitalize}
.dx-badge.green{background:var(--greenBg);color:var(--green)}
.dx-badge.amber{background:var(--amberBg);color:var(--amber)}
.dx-badge.red{background:var(--redBg);color:var(--red)}
.dx-badge.gray{background:var(--card2);color:var(--muted);border:1px solid var(--line)}
.dx-tbl-wrap{max-height:360px;overflow:auto}
.dx-tbl{width:100%;border-collapse:collapse;font-size:12.5px}
.dx-tbl th,.dx-tbl td{padding:9px 10px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
.dx-tbl th{position:sticky;top:0;background:var(--card);color:var(--muted);font-weight:600;font-size:11.5px}
.dx-tbl th:first-child,.dx-tbl td:first-child,.dx-tbl th.left,.dx-tbl td.left{text-align:left}
.dx-tbl tr.target td{background:var(--blueSoft);font-weight:700}
.dx-list{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:8px}
.dx-list li{padding:9px 11px;background:var(--card2);border:1px solid var(--line);border-radius:8px;font-size:12.5px;color:var(--soft)}
.dx-pipe{display:flex;flex-direction:column;gap:7px;font-size:12px;color:var(--soft)}
.dx-pipe span{display:flex;align-items:center;gap:6px}
.dx-err{background:var(--redBg);color:var(--red);border:1px solid var(--red);border-radius:8px;padding:10px 14px;font-size:12.5px;font-weight:600}
.dx-row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.dx-muted{color:var(--muted);font-size:12px}
.dx-link{color:var(--cyan);text-decoration:none;font-weight:600}
.dx-link:hover{text-decoration:underline}
@media(max-width:980px){.dx-body{grid-template-columns:1fr}.dx-two{grid-template-columns:1fr}}
`;

async function api(path, token, method = 'GET', body) {
  const res = await fetch(`${BASE}/api${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new Error('Backend se connect nahi ho paya.'); });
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
  return m < 60 ? `${m}m ago` : m < 1440 ? `${Math.floor(m / 60)}h ago` : `${Math.floor(m / 1440)}d ago`;
};

const toneClass = (label) => {
  const l = String(label || '').toLowerCase();
  if (['strong', 'uptrend', 'positive', 'low', 'underpriced', 'high'].includes(l)) return 'green';
  if (['moderate', 'sideways', 'neutral', 'mixed', 'industry average'].includes(l)) return 'amber';
  if (l === 'unavailable' || !l) return 'gray';
  return 'red';
};

const Badge = ({ label }) => <span className={`dx-badge ${toneClass(label)}`}>{label || 'N/A'}</span>;

function Chart({ title, dates = [], lines = [], refs = [], height = 210 }) {
  const all = lines.flatMap(([, v]) => v || []).filter((v) => v != null && Number.isFinite(v));
  if (all.length < 2) return null;
  const min = Math.min(...all, ...refs);
  const max = Math.max(...all, ...refs);
  const y = (v) => 190 - ((v - min) / (max - min || 1)) * 175;
  return (
    <div className="dx-card">
      <h3>
        <span>{title}</span>
        <span style={{ display: 'flex', gap: 12, fontSize: 11.5, fontWeight: 500 }}>
          {lines.map(([name, , color]) => (
            <span key={name} style={{ color }}>━ {name}</span>
          ))}
        </span>
      </h3>
      <svg viewBox="0 0 760 200" preserveAspectRatio="none" style={{ width: '100%', height }}>
        {refs.map((v) => (
          <line key={v} x1="0" x2="760" y1={y(v)} y2={y(v)} stroke="var(--dim)" strokeDasharray="4 4" strokeWidth="1" />
        ))}
        {lines.map(([name, values, color]) => (
          <polyline
            key={name}
            fill="none"
            stroke={color}
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
            points={(values || [])
              .map((v, i) => (v == null ? null : `${(i / Math.max(values.length - 1, 1)) * 760},${y(v)}`))
              .filter(Boolean)
              .join(' ')}
          />
        ))}
      </svg>
      <div className="dx-row" style={{ marginTop: 6 }}>
        <span className="dx-muted">{dates[0]}</span>
        <span className="dx-muted">{fmt(min)} — {fmt(max)}</span>
        <span className="dx-muted">{dates[dates.length - 1]}</span>
      </div>
    </div>
  );
}

function ScenarioChart({ rows, lowBand, highBand, cur }) {
  if (!rows.length || lowBand == null || highBand == null) return null;
  const recent = rows.slice(-45);
  const lastClose = recent[recent.length - 1].close;
  const allVals = [...recent.map((r) => r.close), lowBand, highBand];
  const min = Math.min(...allVals);
  const max = Math.max(...allVals);
  const y = (v) => 170 - ((v - min) / (max - min || 1)) * 150;
  const splitX = 480;
  const endX = 680;
  const histPts = recent
    .map((r, i) => `${(i / Math.max(recent.length - 1, 1)) * splitX},${y(r.close)}`)
    .join(' ');
  const lastY = y(lastClose);
  const bullY = y(highBand);
  const bearY = y(lowBand);
  return (
    <svg viewBox="0 0 700 185" style={{ width: '100%', height: 185, marginTop: 10 }}>
      <polygon
        points={`${splitX},${lastY} ${endX},${bullY} ${endX},${bearY}`}
        fill="var(--blue)"
        opacity="0.18"
      />
      <polyline fill="none" stroke="var(--cyan)" strokeWidth="2" points={histPts} />
      <line x1={splitX} y1={lastY} x2={endX} y2={bullY} stroke="var(--green)" strokeWidth="2" />
      <line x1={splitX} y1={lastY} x2={endX} y2={lastY} stroke="var(--blue)" strokeDasharray="4 4" strokeWidth="1.5" />
      <line x1={splitX} y1={lastY} x2={endX} y2={bearY} stroke="var(--red)" strokeWidth="2" />
      <circle cx={splitX} cy={lastY} r="4" fill="var(--cyan)" />
      <text x={endX - 4} y={bullY - 6} textAnchor="end" fill="var(--green)" fontSize="11" fontWeight="700">
        Bull {cur}{fmt(highBand)}
      </text>
      <text x={endX - 4} y={bearY + 14} textAnchor="end" fill="var(--red)" fontSize="11" fontWeight="700">
        Bear {cur}{fmt(lowBand)}
      </text>
    </svg>
  );
}

export default function Dashboard({ user, onLogout }) {
  const token = localStorage.getItem('token') || '';
  let email = 'user';
  try {
    email = (typeof user === 'string' ? JSON.parse(user) : user)?.email || email;
  } catch { /* default */ }

  const [theme, setTheme] = useState(localStorage.getItem('sr_theme') || 'dark');
  const [ticker, setTicker] = useState('INFY');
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
  const [riskProfile, setRiskProfile] = useState('Moderate');

  const T = theme === 'dark' ? DARK : LIGHT;
  const vars = Object.fromEntries(Object.entries(T).map(([k, v]) => [`--${k}`, v]));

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
      api(`/universe?q=${encodeURIComponent(query)}`, token)
        .then((r) => active && setMatches(r))
        .catch(() => {});
    }, 350);
    return () => { active = false; clearTimeout(timer); };
  }, [query, token]);

  async function run(t = ticker, m = market, p = period) {
    if (!t.trim() || busy) return;
    setTicker(t); setMarket(m); setPeriod(p); setQuery(''); setBusy(true); setError(''); setPeers([]);
    try {
      const data = await api('/research', token, 'POST', { ticker: t.trim(), market: m, period: p });
      setResult(data);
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
      const hit =
        found.find((s) => s.ticker === Q && s.market === market) ||
        found.find((s) => s.market === market) ||
        found[0];
      if (hit) run(hit.ticker, hit.market);
      else setError(`"${q}" naam ki koi listed company nahi mili.`);
    } catch (e) {
      setError(e.message);
    }
  }

  const updateList = (path, method, body) =>
    api(path, token, method, body).then(refresh).catch((e) => setError(e.message));

  const rows = result?.rows || [];
  const last = rows[rows.length - 1];
  const prev = rows[rows.length - 2];
  const change = last && prev ? ((last.close - prev.close) / prev.close) * 100 : 0;
  const cur = result?.market === 'US' ? '$' : '₹';
  const agents = result?.agents || {};
  const charts = agents?.technical?.charts;
  const maxVol = Math.max(...rows.map((r) => r.volume), 1);

  const volAnnual = Number(agents?.risk?.metrics?.['volatility annual pct'] ?? 0);
  const maxDD = agents?.risk?.metrics?.['max drawdown pct'] ?? 'N/A';
  const monthlySigma = volAnnual > 0 ? volAnnual / 100 / Math.sqrt(12) : 0;
  const lowBand = last && monthlySigma > 0 ? last.close * (1 - monthlySigma) : null;
  const highBand = last && monthlySigma > 0 ? last.close * (1 + monthlySigma) : null;

  const newsArticles = agents?.news?.articles || [];
  const posCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'positive').length;
  const negCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'negative').length;
  const neuCount = newsArticles.filter((a) => String(a.sentiment).toLowerCase() === 'neutral').length;

  const headingMap = {
    market: 'Market Data & Historical OHLCV',
    fundamental: 'Peer Comparison & Scenarios',
    technical: 'Technical Analysis',
    news: 'News & Sentiment Agent',
    risk: 'Risk Assessment & Scenarios',
    report: `Consolidated Research Report: ${result?.ticker || ticker} (${result?.market || market})`,
    db: 'Database Schema Status',
  };

  return (
    <div className="dx" style={vars}>
      <style>{CSS}</style>

      {/* Top Header */}
      <header className="dx-top">
        <div className="dx-brand">
          <div style={{ width: 34, height: 34, borderRadius: 9, background: 'var(--blueSoft)', display: 'grid', placeItems: 'center', fontSize: 18 }}>
            📊
          </div>
          <div>
            <h1>MULTI-AGENT STOCK RESEARCH ANALYST</h1>
            <small>AI-Powered Stock Research Using Specialized Agents</small>
          </div>
        </div>
        <RiskProfileSelector value={riskProfile} onChange={setRiskProfile} />
        <AudioSummaryButton
          text={`Stock overview for ${result?.ticker || ticker}. Current risk profile is ${riskProfile}.`}
        />
        <button className="dx-btn ghost" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? '☀ Light Mode' : '🌙 Dark Mode'}
        </button>
        <span className="dx-pill ok">● Authenticated</span>
        <span className="dx-pill">👤 {email}</span>
        <button className="dx-btn danger" onClick={onLogout}>Logout</button>
      </header>

      {/* Search Bar */}
      <form className="dx-search" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input
          value={ticker}
          placeholder="Search ticker or company (e.g. INFY, TCS, RELIANCE)"
          onChange={(e) => { setTicker(e.target.value); setQuery(e.target.value); }}
        />
        <select value={market} onChange={(e) => setMarket(e.target.value)}>
          {['NSE', 'BSE', 'US'].map((m) => <option key={m}>{m}</option>)}
        </select>
        <select value={period} onChange={(e) => setPeriod(e.target.value)}>
          {Object.entries(PERIODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="dx-btn" disabled={busy}>
          {busy ? 'Running Agents…' : '▶ Run Research'}
        </button>
        <button
          type="button"
          className="dx-btn amber"
          onClick={() => ticker.trim() && updateList('/watchlist', 'POST', { ticker })}
        >
          {watchlist.some((w) => w.ticker === ticker.trim().toUpperCase()) ? '★ Saved' : '☆ Save Stock'}
        </button>
        <button
          type="button"
          className="dx-btn ghost"
          onClick={() => setTab('fundamental')}
        >
          ⇄ Add Peer Compare
        </button>
      </form>

      {/* Body */}
      <div className="dx-body">
        {/* Sidebar */}
        <aside className="dx-side">
          <div>
            <h4>🕘 Search History</h4>
            {history.slice(0, 6).map((h) => (
              <button key={h.market + h.ticker} className="dx-side-item" onClick={() => run(h.ticker, h.market, h.period)}>
                <span><b>{h.ticker}</b><span className="dx-side-sub">{h.market} • {ago(h.created_at)}</span></span>
              </button>
            ))}
            {!history.length && <span className="dx-muted" style={{ paddingLeft: 4 }}>No searches yet</span>}
          </div>

          <div>
            <h4>⭐ Saved Watchlist</h4>
            {watchlist.map((w) => (
              <div key={w.ticker} className="dx-side-item" style={{ cursor: 'default' }}>
                <button
                  style={{ background: 'none', border: 0, color: 'var(--text)', fontWeight: 600, cursor: 'pointer', padding: 0 }}
                  onClick={() => run(w.ticker, history.find((h) => h.ticker === w.ticker)?.market || market)}
                >
                  {w.ticker}
                </button>
                <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Badge label="low" />
                  <button
                    aria-label={`Remove ${w.ticker}`}
                    style={{ background: 'none', border: 0, color: 'var(--muted)', cursor: 'pointer', padding: 0 }}
                    onClick={() => updateList(`/watchlist/${encodeURIComponent(w.ticker)}`, 'DELETE')}
                  >
                    ✕
                  </button>
                </span>
              </div>
            ))}
            {!watchlist.length && <span className="dx-muted" style={{ paddingLeft: 4 }}>No saved stocks</span>}
          </div>

          <div>
            <h4>🔀 Multi-Agent Pipeline</h4>
            <div className="dx-pipe">
              <span>{last ? '✅' : '○'} Fetch OHLCV Data</span>
              {AGENTS.map(([id, label]) => (
                <span key={id}>
                  {agents[id]?.status === 'success' ? '✅' : '○'} {label.split(' ')[0]} Agent
                </span>
              ))}
              <span>{result?.research_report ? '✅' : '○'} Consolidated Report</span>
            </div>
          </div>
        </aside>

        {/* Main Content */}
        <main className="dx-main">
          {matches.length > 0 && (
            <div className="dx-card" style={{ padding: 8 }}>
              {matches.map((s) => (
                <button key={s.market + s.ticker} className="dx-side-item" onClick={() => run(s.ticker, s.market)}>
                  <span>{s.name}</span>
                  <span className="dx-muted">{s.ticker} ({s.market})</span>
                </button>
              ))}
            </div>
          )}

          {error && <div className="dx-err">{error}</div>}

          <div className="dx-heading">
            <h2>{headingMap[tab]}</h2>
            {result && tab === 'report' && (
              <span className="dx-pill ok">✓ Supervisor Validated</span>
            )}
          </div>

          {/* Navigation Tabs */}
          <div className="dx-tabs">
            {TABS.map(([id, label]) => (
              <button key={id} className={`dx-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
                {label}
              </button>
            ))}
          </div>

          {tab === 'db' && (
            <div className="dx-card">
              <h3>Database Schema Status ({schema?.database || 'loading'})</h3>
              {result && <p className="dx-muted">Latest synced: Task #{result.task_id} ({result.ticker})</p>}
              <div className="dx-kpis" style={{ marginTop: 10 }}>
                {(schema?.tables || []).map((tb) => (
                  <div key={tb.name} className="dx-kpi">
                    <div className="lbl">{tb.name}</div>
                    <div className="val">{tb.row_count} rows</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab !== 'db' && !result && (
            <div className="dx-card" style={{ textAlign: 'center', padding: 48 }}>
              <p className="dx-muted">
                {busy ? 'Multi-agent pipeline running…' : 'Enter a ticker (e.g. INFY, TCS) and click Run Research.'}
              </p>
            </div>
          )}

          {/* TAB 1: MARKET DATA */}
          {tab === 'market' && last && (
            <>
              <div className="dx-kpis">
                <div className="dx-kpi">
                  <div className="lbl">Current Price</div>
                  <div className="val">{cur}{fmt(last.close)}</div>
                  <div className="sub" style={{ color: change >= 0 ? 'var(--green)' : 'var(--red)' }}>
                    {change >= 0 ? '▲' : '▼'} {change.toFixed(2)}% (Day Change)
                  </div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Period High / Low</div>
                  <div className="val" style={{ fontSize: 16 }}>
                    {cur}{fmt(Math.max(...rows.map((r) => r.high)))} / {cur}{fmt(Math.min(...rows.map((r) => r.low)))}
                  </div>
                  <div className="sub">{PERIODS[result.period] || result.period} Trading Range</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Data Quality</div>
                  <div className="val" style={{ color: result.source.live ? 'var(--green)' : 'var(--amber)' }}>
                    {result.source.live ? 'Verified ✓' : 'Sample'}
                  </div>
                  <div className="sub">Via Yahoo Finance</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Total Records</div>
                  <div className="val">{rows.length} Days</div>
                  <div className="sub">Period: {PERIODS[result.period] || result.period} (Daily OHLCV)</div>
                </div>
              </div>

              <Chart
                title={`Price & Volume Chart (${result.ticker} - ${result.market}, ${PERIODS[result.period] || result.period})`}
                dates={rows.map((r) => r.date)}
                lines={[
                  ['Close', rows.map((r) => r.close), 'var(--cyan)'],
                  ...(charts?.sma20 ? [['SMA 20', charts.sma20, 'var(--amber)']] : []),
                  ...(charts?.sma50 ? [['SMA 50', charts.sma50, 'var(--green)']] : []),
                ]}
                height={230}
              />

              <div className="dx-card">
                <h3>Volume Profile</h3>
                <svg viewBox="0 0 760 70" preserveAspectRatio="none" style={{ width: '100%', height: 70 }}>
                  {rows.map((r, i) => (
                    <rect
                      key={r.date}
                      x={(i * 760) / rows.length}
                      y={70 - (r.volume / maxVol) * 68}
                      width={(760 / rows.length) * 0.7}
                      height={(r.volume / maxVol) * 68}
                      fill="var(--blue)"
                      opacity="0.75"
                    />
                  ))}
                </svg>
              </div>

              <div className="dx-card">
                <h3>Historical OHLCV Data Table</h3>
                <div className="dx-tbl-wrap">
                  <table className="dx-tbl">
                    <thead>
                      <tr>{['Date', 'Open', 'High', 'Low', 'Close', 'Volume'].map((h) => <th key={h}>{h}</th>)}</tr>
                    </thead>
                    <tbody>
                      {[...rows].reverse().map((r) => (
                        <tr key={r.date}>
                          <td>{r.date}</td>
                          <td>{fmt(r.open)}</td>
                          <td>{fmt(r.high)}</td>
                          <td>{fmt(r.low)}</td>
                          <td><b>{fmt(r.close)}</b></td>
                          <td>{short(r.volume)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {/* TAB 2: FUNDAMENTAL & PEER MATRIX */}
          {tab === 'fundamental' && result && agents.fundamental && (
            <>
              <div className="dx-card">
                <h3>
                  <span>Peer Benchmark Comparison Matrix</span>
                  <Badge label={agents.fundamental.label} />
                </h3>
                {peers.length > 0 ? (
                  <div className="dx-tbl-wrap">
                    <table className="dx-tbl">
                      <thead>
                        <tr>
                          <th className="left">Company</th>
                          <th className="left">Ticker</th>
                          <th>P/E Ratio</th>
                          <th>P/B Ratio</th>
                          <th>ROE (%)</th>
                          <th>Net Margin (%)</th>
                          <th>Debt / Equity</th>
                          <th>Rev Growth</th>
                          <th>Rank</th>
                        </tr>
                      </thead>
                      <tbody>
                        {peers.map((p) => (
                          <tr key={p.ticker} className={p.is_target ? 'target' : ''}>
                            <td className="left">{p.company}</td>
                            <td className="left">{p.ticker}</td>
                            <td>{p.pe_ratio ?? 'N/A'}</td>
                            <td>{p.pb_ratio ?? 'N/A'}</td>
                            <td>{p.roe_pct != null ? `${p.roe_pct}%` : 'N/A'}</td>
                            <td>{p.net_margin_pct != null ? `${p.net_margin_pct}%` : 'N/A'}</td>
                            <td>{p.debt_to_equity ?? 'N/A'}</td>
                            <td>{p.rev_growth_pct != null ? `${p.rev_growth_pct}%` : 'N/A'}</td>
                            <td>#{p.rank}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="dx-muted">Peer data unavailable for {result.ticker}.</p>
                )}
              </div>

              <div className="dx-two">
                <div className="dx-card">
                  <h3>1-Sigma Forward Scenario Projection</h3>
                  <div className="dx-kpis">
                    <div className="dx-kpi">
                      <div className="lbl">Volatility (Ann.)</div>
                      <div className="val">{volAnnual.toFixed(2)}%</div>
                    </div>
                    <div className="dx-kpi">
                      <div className="lbl">Max Drawdown</div>
                      <div className="val">{maxDD}%</div>
                    </div>
                  </div>
                  <ScenarioChart rows={rows} lowBand={lowBand} highBand={highBand} cur={cur} />
                </div>

                <div className="dx-card">
                  <h3>Comparative Fundamental Insights</h3>
                  <p className="dx-muted">{agents.fundamental.summary}</p>
                  <ul className="dx-list">
                    {(agents.fundamental.insights || []).map((x) => <li key={x}>{x}</li>)}
                  </ul>
                </div>
              </div>
            </>
          )}

          {/* TAB 3: TECHNICAL */}
          {tab === 'technical' && result && agents.technical && (
            <>
              <div className="dx-kpis">
                {Object.entries(agents.technical.metrics || {}).map(([k, v]) => (
                  <div key={k} className="dx-kpi">
                    <div className="lbl">{k.toUpperCase()}</div>
                    <div className="val" style={{ fontSize: 16 }}>{v ?? 'N/A'}</div>
                  </div>
                ))}
              </div>
              {charts && (
                <>
                  <Chart
                    title="Price & Moving Averages (Close vs SMA 20 vs SMA 50 vs EMA 12)"
                    dates={charts.dates}
                    lines={[
                      ['Close', charts.close, 'var(--cyan)'],
                      ['SMA 20', charts.sma20, 'var(--amber)'],
                      ['SMA 50', charts.sma50, 'var(--green)'],
                      ['EMA 12', charts.ema12, 'var(--pink)'],
                    ]}
                  />
                  <Chart
                    title="Relative Strength Index (RSI 14)"
                    dates={charts.dates}
                    refs={[30, 70]}
                    lines={[['RSI 14', charts.rsi14, 'var(--blue)']]}
                    height={165}
                  />
                  <Chart
                    title="MACD & Signal Line"
                    dates={charts.dates}
                    refs={[0]}
                    lines={[
                      ['MACD', charts.macd, 'var(--blue)'],
                      ['Signal', charts.macd_signal, 'var(--amber)'],
                    ]}
                    height={165}
                  />
                </>
              )}
            </>
          )}

          {/* TAB 4: NEWS & SENTIMENT */}
          {tab === 'news' && result && agents.news && (
            <>
              <div className="dx-kpis">
                <div className="dx-kpi">
                  <div className="lbl">Articles Evaluated</div>
                  <div className="val">{newsArticles.length}</div>
                  <div className="sub">Recent verified news</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Positive Articles</div>
                  <div className="val" style={{ color: 'var(--green)' }}>{posCount}</div>
                  <div className="sub">Bullish signals</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Negative Articles</div>
                  <div className="val" style={{ color: 'var(--red)' }}>{negCount}</div>
                  <div className="sub">Bearish signals</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Neutral Articles</div>
                  <div className="val" style={{ color: 'var(--amber)' }}>{neuCount}</div>
                  <div className="sub">Market commentary</div>
                </div>
              </div>

              <div className="dx-card">
                <h3>
                  <span>Latest Articles & Sentiment</span>
                  <Badge label={agents.news.label} />
                </h3>
                <ul className="dx-list">
                  {newsArticles.map((a) => (
                    <li key={a.url}>
                      <div className="dx-row">
                        <a className="dx-link" href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
                        <Badge label={a.sentiment} />
                      </div>
                      <span className="dx-muted" style={{ display: 'block', marginTop: 4 }}>
                        {a.source} • {a.date}
                      </span>
                    </li>
                  ))}
                  {!newsArticles.length && <li>No recent articles found.</li>}
                </ul>
              </div>
            </>
          )}

          {/* TAB 5: RISK & SCENARIOS */}
          {tab === 'risk' && result && agents.risk && (
            <>
              <div className="dx-kpis">
                <div className="dx-kpi">
                  <div className="lbl">Annualized Volatility</div>
                  <div className="val">{volAnnual.toFixed(2)}%</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Max Drawdown</div>
                  <div className="val" style={{ color: 'var(--red)' }}>{maxDD}%</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Bearish (-1σ, 1M)</div>
                  <div className="val">{lowBand != null ? `${cur}${fmt(lowBand)}` : 'N/A'}</div>
                </div>
                <div className="dx-kpi">
                  <div className="lbl">Bullish (+1σ, 1M)</div>
                  <div className="val" style={{ color: 'var(--green)' }}>{highBand != null ? `${cur}${fmt(highBand)}` : 'N/A'}</div>
                </div>
              </div>

              <div className="dx-two">
                <div className="dx-card">
                  <h3>1-Sigma Forward Scenario Band</h3>
                  <ScenarioChart rows={rows} lowBand={lowBand} highBand={highBand} cur={cur} />
                </div>
                <div className="dx-card">
                  <h3>Risk Insights <Badge label={agents.risk.label} /></h3>
                  <ul className="dx-list">
                    {(agents.risk.insights || []).map((x) => <li key={x}>{x}</li>)}
                  </ul>
                </div>
              </div>
            </>
          )}

          {/* TAB 6: FULL RESEARCH REPORT */}
          {tab === 'report' && result && (
            <ReportView report={result.research_report} taskId={result.task_id} theme={T} />
          )}
        </main>
      </div>

      {/* Floating AI Analyst Chatbot */}
      <AiChatbot
        ticker={result?.ticker || ticker}
        riskProfile={riskProfile}
        reportContext={result}
        apiBase={BASE}
      />
    </div>
  );
}