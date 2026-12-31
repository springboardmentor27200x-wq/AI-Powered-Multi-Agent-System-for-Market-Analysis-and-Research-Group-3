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
  ['fundamental', 'Fundamental Agent', 'var(--green)'],
  ['technical', 'Technical Agent', 'var(--blue)'],
  ['news', 'News Agent', 'var(--amber)'],
  ['risk', 'Risk Agent', 'var(--red)'],
];

const TABS = [
  ['market', 'Market Data'],
  ['fundamental', 'Fundamental & Peer Matrix'],
  ['technical', 'Technical'],
  ['news', 'News & Sentiment'],
  ['risk', 'Risk & Scenarios'],
  ['report', 'Full Research Report'],
  ['compare', 'Comparative Analysis'],
  ['portfolio', 'Paper Trading Portfolio'],
  ['pdf', 'PDF / Earnings Analyzer'],
  ['alerts', 'Alerts & Automation'],
  ['db', 'Database'],
];

const PERIODS = { '1mo': '1M', '3mo': '3M', '6mo': '6M', '1y': '1Y' };

const CSS = `
#root{width:100%!important;max-width:none!important;margin:0!important;padding:0!important;border:0!important;text-align:left}
.dx{min-height:100vh;background:var(--bg);color:var(--text);font:13.5px/1.45 'Inter',system-ui,-apple-system,sans-serif}
.dx *{box-sizing:border-box}
.dx-top{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 18px;background:var(--panel);border-bottom:1px solid var(--line)}
.dx-brand{display:flex;align-items:center;gap:10px;margin-right:auto}
.dx-brand h1{font-size:16px;font-weight:800;letter-spacing:.3px;margin:0;color:var(--text)}
.dx-brand small{font-size:11px;color:var(--muted);display:block;margin-top:1px}
.dx-pill{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;font-size:11.5px;font-weight:600;border:1px solid var(--line);background:var(--card2);color:var(--soft)}
.dx-pill.ok{background:var(--greenBg);color:var(--green);border-color:transparent}
.dx-search{display:flex;flex-wrap:wrap;align-items:center;gap:9px;padding:9px 18px;background:var(--panel);border-bottom:1px solid var(--line)}
.dx-search input,.dx-search select{background:var(--card2);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:7px 11px;font-size:12.5px;outline:none}
.dx-search input{flex:1;min-width:190px;max-width:340px}
.dx-search input:focus,.dx-search select:focus{border-color:var(--blue)}
.dx-btn{background:var(--blue);color:#fff;border:1px solid transparent;border-radius:8px;padding:7px 13px;font-size:12px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.dx-btn:hover{filter:brightness(1.08)}
.dx-btn:disabled{opacity:.6;cursor:not-allowed}
.dx-btn.amber{background:#d97706;color:#fff}
.dx-btn.ghost{background:var(--card2);color:var(--soft);border-color:var(--line)}
.dx-btn.danger{background:transparent;color:var(--soft);border-color:var(--line)}
.dx-btn.danger:hover{border-color:var(--red);color:var(--red)}
.dx-body{display:grid;grid-template-columns:230px minmax(0,1fr);min-height:calc(100vh - 110px)}
.dx-side{background:var(--panel);border-right:1px solid var(--line);padding:13px 11px;display:flex;flex-direction:column;gap:14px}
.dx-side h4{font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:var(--muted);margin:0 0 7px 4px}
.dx-side-item{width:100%;display:flex;justify-content:space-between;align-items:center;gap:6px;background:transparent;border:1px solid transparent;border-radius:8px;padding:6px 8px;color:var(--text);cursor:pointer;text-align:left;font-size:12px}
.dx-side-item:hover{background:var(--card2);border-color:var(--line)}
.dx-side-sub{font-size:10px;color:var(--muted);display:block}
.dx-main{padding:15px 18px;display:flex;flex-direction:column;gap:14px;min-width:0}
.dx-tabs{display:flex;flex-wrap:wrap;gap:5px;padding-bottom:8px;border-bottom:1px solid var(--line)}
.dx-tab{background:transparent;color:var(--muted);border:1px solid transparent;border-radius:7px;padding:6px 10px;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap}
.dx-tab:hover{background:var(--card2);color:var(--text)}
.dx-tab.active{background:var(--blueSoft);color:var(--cyan);border-color:var(--blue)}
.dx-card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;min-width:0}
.dx-card h3{font-size:13.5px;font-weight:700;margin:0 0 9px;color:var(--text);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.dx-overview-grid{display:grid;grid-template-columns:1.1fr 1.6fr;gap:12px}
.dx-mini-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.dx-mini-card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px;cursor:pointer}
.dx-mini-card:hover{border-color:var(--blue)}
.dx-mini-card .t{font-size:11px;color:var(--muted);margin-bottom:4px;font-weight:600}
.dx-mini-card .v{font-size:14px;font-weight:800;color:var(--text)}
.dx-mini-card .s{font-size:10.5px;color:var(--dim);margin-top:3px}
.dx-chart-grid{display:grid;grid-template-columns:1.6fr 1fr;gap:12px}
.dx-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}
.dx-kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.dx-kpi .lbl{font-size:11px;color:var(--muted);margin-bottom:3px}
.dx-kpi .val{font-size:18px;font-weight:800;color:var(--text);overflow-wrap:anywhere}
.dx-kpi .sub{font-size:10.5px;color:var(--dim);margin-top:2px}
.dx-two{display:grid;grid-template-columns:1.15fr 1fr;gap:12px}
.dx-badge{display:inline-block;padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;text-transform:capitalize}
.dx-badge.green{background:var(--greenBg);color:var(--green)}
.dx-badge.amber{background:var(--amberBg);color:var(--amber)}
.dx-badge.red{background:var(--redBg);color:var(--red)}
.dx-badge.gray{background:var(--card2);color:var(--muted);border:1px solid var(--line)}
.dx-tbl-wrap{max-height:360px;overflow:auto}
.dx-tbl{width:100%;border-collapse:collapse;font-size:12px}
.dx-tbl th,.dx-tbl td{padding:8px 9px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
.dx-tbl th{position:sticky;top:0;background:var(--card);color:var(--muted);font-weight:600;font-size:11px}
.dx-tbl th:first-child,.dx-tbl td:first-child,.dx-tbl th.left,.dx-tbl td.left{text-align:left}
.dx-tbl tr.target td{background:var(--blueSoft);font-weight:700}
.dx-list{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:7px}
.dx-list li{padding:8px 10px;background:var(--card2);border:1px solid var(--line);border-radius:8px;font-size:12px;color:var(--soft)}
.dx-pipe{display:flex;flex-direction:column;gap:6px;font-size:11.5px;color:var(--soft)}
.dx-pipe span{display:flex;align-items:center;gap:6px}
.dx-err{background:var(--redBg);color:var(--red);border:1px solid var(--red);border-radius:8px;padding:9px 13px;font-size:12px;font-weight:600}
.dx-row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.dx-muted{color:var(--muted);font-size:11.5px}
.dx-link{color:var(--cyan);text-decoration:none;font-weight:600}
.dx-link:hover{text-decoration:underline}
.dx-input{background:var(--card2);color:var(--text);border:1px solid var(--line);border-radius:7px;padding:7px 10px;font-size:12px;outline:none}
@media(max-width:1100px){.dx-overview-grid,.dx-chart-grid,.dx-two{grid-template-columns:1fr}.dx-mini-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:860px){.dx-body{grid-template-columns:1fr}}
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
        <span style={{ display: 'flex', gap: 10, fontSize: 11, fontWeight: 500 }}>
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
  const histPts = recent.map((r, i) => `${(i / Math.max(recent.length - 1, 1)) * splitX},${y(r.close)}`).join(' ');
  const lastY = y(lastClose);
  const bullY = y(highBand);
  const bearY = y(lowBand);
  return (
    <svg viewBox="0 0 700 185" style={{ width: '100%', height: 185, marginTop: 10 }}>
      <polygon points={`${splitX},${lastY} ${endX},${bullY} ${endX},${bearY}`} fill="var(--blue)" opacity="0.18" />
      <polyline fill="none" stroke="var(--cyan)" strokeWidth="2" points={histPts} />
      <line x1={splitX} y1={lastY} x2={endX} y2={bullY} stroke="var(--green)" strokeWidth="2" />
      <line x1={splitX} y1={lastY} x2={endX} y2={lastY} stroke="var(--blue)" strokeDasharray="4 4" strokeWidth="1.5" />
      <line x1={splitX} y1={lastY} x2={endX} y2={bearY} stroke="var(--red)" strokeWidth="2" />
      <circle cx={splitX} cy={lastY} r="4" fill="var(--cyan)" />
      <text x={endX - 4} y={bullY - 6} textAnchor="end" fill="var(--green)" fontSize="11" fontWeight="700">Bull {cur}{fmt(highBand)}</text>
      <text x={endX - 4} y={bearY + 14} textAnchor="end" fill="var(--red)" fontSize="11" fontWeight="700">Bear {cur}{fmt(lowBand)}</text>
    </svg>
  );
}

function VolumeChart({ rows = [] }) {
  if (!rows.length) return null;
  const maxVol = Math.max(...rows.map((r) => Number(r.volume) || 0), 1);
  return (
    <div className="dx-card">
      <h3>
        <span>Volume Profile</span>
        <span className="dx-muted">Max: {short(maxVol)}</span>
      </h3>
      <svg viewBox="0 0 760 110" preserveAspectRatio="none" style={{ width: '100%', height: 110 }}>
        {rows.map((r, i) => {
          const h = ((Number(r.volume) || 0) / maxVol) * 98;
          const x = (i / Math.max(rows.length, 1)) * 760;
          const w = Math.max(760 / Math.max(rows.length, 1) - 1, 1);
          const up = i === 0 || r.close >= rows[i - 1].close;
          return (
            <rect
              key={r.date || i}
              x={x}
              y={104 - h}
              width={w}
              height={h}
              fill={up ? 'var(--green)' : 'var(--red)'}
              opacity="0.7"
            />
          );
        })}
      </svg>
      <div className="dx-row" style={{ marginTop: 4 }}>
        <span className="dx-muted">{rows[0]?.date}</span>
        <span className="dx-muted">{rows.length} Sessions</span>
        <span className="dx-muted">{rows[rows.length - 1]?.date}</span>
      </div>
    </div>
  );
}

function AgentSummaryCard({ title, agent }) {
  if (!agent) return null;
  return (
    <div className="dx-card">
      <h3>
        <span>{title}</span>
        <Badge label={agent.label} />
      </h3>
      {agent.summary && (
        <p style={{ margin: '0 0 8px', fontSize: 12.5, color: 'var(--soft)', lineHeight: 1.5 }}>
          {agent.summary}
        </p>
      )}
      {(agent.insights || []).length > 0 && (
        <ul className="dx-list">
          {agent.insights.map((x, i) => (
            <li key={i}>• {x}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Dashboard({ user, onLogout }) {
  const token = localStorage.getItem('token') || '';
  let email = 'user';
  try {
    email = (typeof user === 'string' ? JSON.parse(user) : user)?.email || email;
  } catch { /* default */ }

  const [theme, setTheme] = useState(localStorage.getItem('sr_theme') || 'dark');
  const [ticker, setTicker] = useState('TCS');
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

  // Extra Feature States
  const [compareTicker, setCompareTicker] = useState('INFY');
  const [pdfFile, setPdfFile] = useState(null);
  const [pdfAnalysis, setPdfAnalysis] = useState(null);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [alerts, setAlerts] = useState([
    { id: 1, ticker: 'TCS', rule: 'Price > ₹2,550', status: 'Active' },
    { id: 2, ticker: 'TCS', rule: 'RSI < 30', status: 'Active' },
  ]);
  const [newAlertRule, setNewAlertRule] = useState('');
  const [portfolio, setPortfolio] = useState({
    cash: 1245000,
    holdings: [
      { ticker: 'TCS', qty: 20, avg: 3820, ltp: 4050 },
      { ticker: 'INFY', qty: 35, avg: 1520, ltp: 1640 },
    ],
  });
  const [tradeQty, setTradeQty] = useState(5);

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

  async function handlePdfUpload() {
    if (!pdfFile) return;
    setPdfBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', pdfFile);
      const res = await fetch(`${BASE}/api/pdf/analyze`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: fd,
      });
      const data = await res.json();
      setPdfAnalysis(data);
    } catch {
      setPdfAnalysis({
        filename: pdfFile.name,
        summary: 'Sample earnings highlights parsed (demo preview).',
        highlights: ['Margin expansion noted in Q3 commentary', 'Steady deal pipeline in BFSI vertical'],
        red_flags: ['Macro uncertainty in US/EU discretionary spend'],
      });
    }
    setPdfBusy(false);
  }

  function addAlert(e) {
    e.preventDefault();
    if (!newAlertRule.trim()) return;
    setAlerts((a) => [{ id: Date.now(), ticker: result?.ticker || ticker, rule: newAlertRule.trim(), status: 'Active' }, ...a]);
    setNewAlertRule('');
  }

  function executePaperTrade(side) {
    const sym = (result?.ticker || ticker).toUpperCase();
    const price = last?.close || 1000;
    const qty = Number(tradeQty) || 0;
    if (qty <= 0) return;
    setPortfolio((prevP) => {
      const cost = price * qty;
      const existing = prevP.holdings.find((h) => h.ticker === sym);
      if (side === 'BUY') {
        if (cost > prevP.cash) return prevP;
        const holdings = existing
          ? prevP.holdings.map((h) => h.ticker === sym ? { ...h, qty: h.qty + qty, ltp: price } : h)
          : [...prevP.holdings, { ticker: sym, qty, avg: price, ltp: price }];
        return { cash: prevP.cash - cost, holdings };
      } else {
        if (!existing || existing.qty < qty) return prevP;
        const holdings = prevP.holdings
          .map((h) => h.ticker === sym ? { ...h, qty: h.qty - qty, ltp: price } : h)
          .filter((h) => h.qty > 0);
        return { cash: prevP.cash + cost, holdings };
      }
    });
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

  const volAnnual = Number(agents?.risk?.metrics?.['volatility annual pct'] ?? 0);
  const maxDD = agents?.risk?.metrics?.['max drawdown pct'] ?? 'N/A';
  const monthlySigma = volAnnual > 0 ? volAnnual / 100 / Math.sqrt(12) : 0;
  const lowBand = last && monthlySigma > 0 ? last.close * (1 - monthlySigma) : null;
  const highBand = last && monthlySigma > 0 ? last.close * (1 + monthlySigma) : null;

  const newsArticles = agents?.news?.articles || [];
  const targetPeer = peers.find((p) => p.is_target) || peers[0];
  const rivalPeer = peers.find((p) => !p.is_target) || peers[1];

  const totalHoldingsVal = portfolio.holdings.reduce((s, h) => s + h.qty * h.ltp, 0);
  const totalCostVal = portfolio.holdings.reduce((s, h) => s + h.qty * h.avg, 0);
  const totalPnl = totalHoldingsVal - totalCostVal;

  return (
    <div className="dx" style={vars}>
      <style>{CSS}</style>

      {/* Top Header */}
      <header className="dx-top">
        <div className="dx-brand">
          <div style={{ width: 32, height: 32, borderRadius: 8, background: 'var(--blueSoft)', display: 'grid', placeItems: 'center', fontSize: 16 }}>
            📊
          </div>
          <div>
            <h1>MULTI-AGENT STOCK RESEARCH ANALYST</h1>
            <small>AI-Powered Stock Research Using Specialized Agents</small>
          </div>
        </div>
        <button className="dx-btn ghost" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? '☀ Light Mode' : '🌙 Dark Mode'}
        </button>
        <span className="dx-pill ok">✓ Authenticated</span>
        <span className="dx-pill">
          👤 {email} · <span style={{ color: 'var(--amber)' }}>{riskProfile}</span>
        </span>
        <button className="dx-btn danger" onClick={onLogout}>Logout</button>
      </header>

      {/* Search Bar + Risk Profile + Audio Summary */}
      <form className="dx-search" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input
          value={ticker}
          placeholder="Search ticker or company (e.g. TCS, INFY, RELIANCE)"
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
        <button type="button" className="dx-btn ghost" onClick={() => setTab('compare')}>
          + Add Peer Compare
        </button>
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
          <RiskProfileSelector value={riskProfile} onChange={setRiskProfile} />
          <AudioSummaryButton
            text={`Stock overview for ${result?.ticker || ticker}. Current price ${last ? fmt(last.close) : 'pending'}. Risk profile is ${riskProfile}.`}
          />
        </div>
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
                <button
                  aria-label={`Remove ${w.ticker}`}
                  style={{ background: 'none', border: 0, color: 'var(--muted)', cursor: 'pointer', padding: 0 }}
                  onClick={() => updateList(`/watchlist/${encodeURIComponent(w.ticker)}`, 'DELETE')}
                >
                  ✕
                </button>
              </div>
            ))}
            {!watchlist.length && <span className="dx-muted" style={{ paddingLeft: 4 }}>No saved stocks</span>}
          </div>

          <div>
            <h4>🔀 Multi-Agent Pipeline</h4>
            <div className="dx-pipe">
              <span>{last ? '🟢' : '○'} Supervisor Agent</span>
              {AGENTS.map(([id, label]) => (
                <span key={id}>
                  {agents[id]?.status === 'success' ? '🟢' : '○'} {label}
                </span>
              ))}
              <span>{pdfAnalysis ? '🟢' : '🟡'} PDF / Earnings Analyzer Agent</span>
              <span>🟢 Portfolio Agent</span>
              <span>🟢 Alert & Rules Agent</span>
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

          {/* 11 Navigation Tabs */}
          <div className="dx-tabs">
            {TABS.map(([id, label]) => (
              <button key={id} className={`dx-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
                {label}
              </button>
            ))}
          </div>

          {/* TAB 1: MARKET DATA */}
          {tab === 'market' && (
            <>
              <div className="dx-overview-grid">
                <div className="dx-card">
                  <h3>Stock Overview: {result?.ticker || ticker}</h3>
                  {last ? (
                    <div className="dx-kpis" style={{ gridTemplateColumns: '1fr 1fr' }}>
                      <div>
                        <div className="dx-muted">Current Price</div>
                        <div style={{ fontSize: 22, fontWeight: 800 }}>{cur}{fmt(last.close)}</div>
                        <div style={{ fontSize: 11.5, color: change >= 0 ? 'var(--green)' : 'var(--red)' }}>
                          {change >= 0 ? '▲' : '▼'} {change.toFixed(2)}%
                        </div>
                      </div>
                      <div>
                        <div className="dx-muted">Period High / Low</div>
                        <div style={{ fontSize: 14.5, fontWeight: 700, marginTop: 4 }}>
                          {cur}{fmt(Math.min(...rows.map((r) => r.low)))} – {cur}{fmt(Math.max(...rows.map((r) => r.high)))}
                        </div>
                      </div>
                      <div>
                        <div className="dx-muted">Total Records</div>
                        <div style={{ fontSize: 15, fontWeight: 700 }}>{rows.length} Days</div>
                      </div>
                      <div>
                        <div className="dx-muted">Data Quality</div>
                        <div style={{ fontSize: 15, fontWeight: 700, color: result.source?.live ? 'var(--green)' : 'var(--amber)' }}>
                          {result.source?.live ? 'Verified ✓' : 'Sample'}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="dx-muted">{busy ? 'Running multi-agent analysis…' : 'Search a ticker and click Run Research.'}</p>
                  )}
                </div>

                {/* 6 Mini Summary Cards */}
                <div className="dx-mini-grid">
                  <div className="dx-mini-card" onClick={() => setTab('fundamental')}>
                    <div className="t">📊 Fundamental</div>
                    <div className="v" style={{ color: 'var(--green)' }}>{agents?.fundamental?.label || 'Pending'}</div>
                    <div className="s">{targetPeer?.roe_pct != null ? `${targetPeer.roe_pct}% ROE` : 'Click for matrix'}</div>
                  </div>
                  <div className="dx-mini-card" onClick={() => setTab('technical')}>
                    <div className="t">📈 Technical</div>
                    <div className="v" style={{ color: 'var(--cyan)' }}>{agents?.technical?.label || 'Pending'}</div>
                    <div className="s">SMA / RSI / MACD</div>
                  </div>
                  <div className="dx-mini-card" onClick={() => setTab('news')}>
                    <div className="t">📰 News</div>
                    <div className="v">{agents?.news?.label || 'Pending'}</div>
                    <div className="s">{newsArticles.length} Articles</div>
                  </div>
                  <div className="dx-mini-card" onClick={() => setTab('risk')}>
                    <div className="t">⚠ Risk</div>
                    <div className="v" style={{ color: 'var(--amber)' }}>{agents?.risk?.label || 'Pending'}</div>
                    <div className="s">{maxDD !== 'N/A' ? `${maxDD}% Max DD` : '1-Sigma bands'}</div>
                  </div>
                  <div className="dx-mini-card" onClick={() => setTab('pdf')}>
                    <div className="t">📄 PDF Analyzer</div>
                    <div className="v" style={{ color: 'var(--pink)' }}>{pdfAnalysis ? 'Parsed' : 'Ready'}</div>
                    <div className="s">{pdfAnalysis ? pdfAnalysis.filename : 'Upload earnings PDF'}</div>
                  </div>
                  <div className="dx-mini-card" onClick={() => setTab('portfolio')}>
                    <div className="t">💼 Virtual Portfolio</div>
                    <div className="v">₹{fmt(portfolio.cash)}</div>
                    <div className="s" style={{ color: totalPnl >= 0 ? 'var(--green)' : 'var(--red)' }}>
                      P&L: {totalPnl >= 0 ? '+' : ''}₹{fmt(totalPnl)}
                    </div>
                  </div>
                </div>
              </div>

              {/* Price Chart + Quick Compare & Active Alerts */}
              {last && (
                <div className="dx-chart-grid">
                  <Chart
                    title={`Price, Volume & Moving Averages (${result.ticker} - ${result.market})`}
                    dates={rows.map((r) => r.date)}
                    lines={[
                      ['Close', rows.map((r) => r.close), 'var(--cyan)'],
                      ...(charts?.sma20 ? [['SMA 20', charts.sma20, 'var(--amber)']] : []),
                      ...(charts?.sma50 ? [['SMA 50', charts.sma50, 'var(--green)']] : []),
                    ]}
                    height={230}
                  />
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                    <div className="dx-card">
                      <h3>{targetPeer?.ticker || result.ticker} vs {rivalPeer?.ticker || compareTicker} Quick Compare</h3>
                      <table className="dx-tbl">
                        <thead>
                          <tr>
                            <th className="left">Metric</th>
                            <th>{targetPeer?.ticker || result.ticker}</th>
                            <th>{rivalPeer?.ticker || compareTicker}</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <td className="left">P/E</td>
                            <td>{targetPeer?.pe_ratio ?? 'N/A'}</td>
                            <td>{rivalPeer?.pe_ratio ?? 'N/A'}</td>
                          </tr>
                          <tr>
                            <td className="left">ROE</td>
                            <td>{targetPeer?.roe_pct != null ? `${targetPeer.roe_pct}%` : 'N/A'}</td>
                            <td>{rivalPeer?.roe_pct != null ? `${rivalPeer.roe_pct}%` : 'N/A'}</td>
                          </tr>
                          <tr>
                            <td className="left">Net Margin</td>
                            <td>{targetPeer?.net_margin_pct != null ? `${targetPeer.net_margin_pct}%` : 'N/A'}</td>
                            <td>{rivalPeer?.net_margin_pct != null ? `${rivalPeer.net_margin_pct}%` : 'N/A'}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>

                    <div className="dx-card">
                      <h3>Active Alerts: {alerts.length} Rules Set</h3>
                      <ul className="dx-list" style={{ marginTop: 4 }}>
                        {alerts.slice(0, 3).map((a) => (
                          <li key={a.id} className="dx-row">
                            <span>• <b>{a.ticker}</b>: {a.rule}</span>
                            <Badge label="positive" />
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              )}

              {/* Volume Profile Bar Chart */}
              {rows.length > 0 && <VolumeChart rows={rows} />}

              {/* Historical OHLCV Data Table */}
              {rows.length > 0 && (
                <div className="dx-card">
                  <h3>
                    <span>Historical OHLCV Data ({result?.ticker || ticker})</span>
                    <span className="dx-muted">{rows.length} Records (Showing latest 60)</span>
                  </h3>
                  <div className="dx-tbl-wrap">
                    <table className="dx-tbl">
                      <thead>
                        <tr>
                          <th className="left">Date</th>
                          <th>Open</th>
                          <th>High</th>
                          <th>Low</th>
                          <th>Close</th>
                          <th>Volume</th>
                        </tr>
                      </thead>
                      <tbody>
                        {[...rows].reverse().slice(0, 60).map((r) => (
                          <tr key={r.date}>
                            <td className="left">{r.date}</td>
                            <td>{cur}{fmt(r.open)}</td>
                            <td>{cur}{fmt(r.high)}</td>
                            <td>{cur}{fmt(r.low)}</td>
                            <td style={{ fontWeight: 700, color: 'var(--cyan)' }}>{cur}{fmt(r.close)}</td>
                            <td>{short(r.volume)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}

          {/* TAB 2: FUNDAMENTAL & PEER MATRIX */}
          {tab === 'fundamental' && result && agents.fundamental && (
            <>
              <AgentSummaryCard title="Fundamental Agent Summary & Insights" agent={agents.fundamental} />
              <div className="dx-card">
                <h3><span>Peer Benchmark Comparison Matrix</span><Badge label={agents.fundamental.label} /></h3>
                {peers.length > 0 ? (
                  <div className="dx-tbl-wrap">
                    <table className="dx-tbl">
                      <thead>
                        <tr>
                          <th className="left">Company</th>
                          <th className="left">Ticker</th>
                          <th>P/E</th>
                          <th>P/B</th>
                          <th>ROE (%)</th>
                          <th>Net Margin (%)</th>
                          <th>Debt/Eq</th>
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
                ) : <p className="dx-muted">Peer data unavailable for {result.ticker}.</p>}
              </div>
            </>
          )}

          {/* TAB 3: TECHNICAL */}
          {tab === 'technical' && result && agents.technical && (
            <>
              <AgentSummaryCard title="Technical Agent Summary & Insights" agent={agents.technical} />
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
                  <Chart title="Price & Moving Averages" dates={charts.dates} lines={[['Close', charts.close, 'var(--cyan)'], ['SMA 20', charts.sma20, 'var(--amber)'], ['SMA 50', charts.sma50, 'var(--green)'], ['EMA 12', charts.ema12, 'var(--pink)']]} />
                  <Chart title="RSI (14)" dates={charts.dates} refs={[30, 70]} lines={[['RSI 14', charts.rsi14, 'var(--blue)']]} height={160} />
                  <Chart title="MACD & Signal" dates={charts.dates} refs={[0]} lines={[['MACD', charts.macd, 'var(--blue)'], ['Signal', charts.macd_signal, 'var(--amber)']]} height={160} />
                </>
              )}
            </>
          )}

          {/* TAB 4: NEWS */}
          {tab === 'news' && result && agents.news && (
            <>
              <AgentSummaryCard title="News & Sentiment Agent Summary" agent={agents.news} />
              <div className="dx-card">
                <h3><span>Latest Articles & Sentiment</span><Badge label={agents.news.label} /></h3>
                <ul className="dx-list">
                  {newsArticles.map((a) => (
                    <li key={a.url}>
                      <div className="dx-row">
                        <a className="dx-link" href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
                        <Badge label={a.sentiment} />
                      </div>
                      <span className="dx-muted">{a.source} • {a.date}</span>
                    </li>
                  ))}
                  {!newsArticles.length && <li>No recent articles found.</li>}
                </ul>
              </div>
            </>
          )}

          {/* TAB 5: RISK */}
          {tab === 'risk' && result && agents.risk && (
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
          )}

          {/* TAB 6: FULL REPORT */}
          {tab === 'report' && result && (
            <ReportView report={result.research_report} taskId={result.task_id} theme={T} />
          )}

          {/* TAB 7: COMPARATIVE ANALYSIS */}
          {tab === 'compare' && (
            <div className="dx-card">
              <h3>Comparative Analysis</h3>
              <div className="dx-row" style={{ marginBottom: 12 }}>
                <span className="dx-muted">Compare <b>{result?.ticker || ticker}</b> against peer:</span>
                <input className="dx-input" value={compareTicker} onChange={(e) => setCompareTicker(e.target.value.toUpperCase())} placeholder="e.g. INFY" />
              </div>
              {peers.length >= 2 ? (
                <table className="dx-tbl">
                  <thead>
                    <tr><th className="left">Company</th><th>P/E</th><th>P/B</th><th>ROE (%)</th><th>Net Margin (%)</th></tr>
                  </thead>
                  <tbody>
                    {peers.slice(0, 4).map((p) => (
                      <tr key={p.ticker} className={p.is_target ? 'target' : ''}>
                        <td className="left">{p.company} ({p.ticker})</td>
                        <td>{p.pe_ratio ?? 'N/A'}</td>
                        <td>{p.pb_ratio ?? 'N/A'}</td>
                        <td>{p.roe_pct != null ? `${p.roe_pct}%` : 'N/A'}</td>
                        <td>{p.net_margin_pct != null ? `${p.net_margin_pct}%` : 'N/A'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="dx-muted">Run Research on a stock first to populate peer comparison metrics.</p>}
            </div>
          )}

          {/* TAB 8: PAPER TRADING PORTFOLIO */}
          {tab === 'portfolio' && (
            <>
              <div className="dx-kpis">
                <div className="dx-kpi"><div className="lbl">Virtual Cash Balance</div><div className="val">₹{fmt(portfolio.cash)}</div></div>
                <div className="dx-kpi"><div className="lbl">Holdings Value</div><div className="val">₹{fmt(totalHoldingsVal)}</div></div>
                <div className="dx-kpi">
                  <div className="lbl">Unrealized P&L</div>
                  <div className="val" style={{ color: totalPnl >= 0 ? 'var(--green)' : 'var(--red)' }}>
                    {totalPnl >= 0 ? '+' : ''}₹{fmt(totalPnl)}
                  </div>
                </div>
              </div>
              <div className="dx-card">
                <h3>Paper Trade: {result?.ticker || ticker} {last ? `(${cur}${fmt(last.close)})` : ''}</h3>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12 }}>
                  <input className="dx-input" type="number" min="1" value={tradeQty} onChange={(e) => setTradeQty(e.target.value)} style={{ width: 90 }} />
                  <button className="dx-btn" style={{ background: 'var(--green)' }} onClick={() => executePaperTrade('BUY')}>Buy</button>
                  <button className="dx-btn" style={{ background: 'var(--red)' }} onClick={() => executePaperTrade('SELL')}>Sell</button>
                  <span className="dx-muted">(Demo virtual balance — resets on refresh)</span>
                </div>
                <table className="dx-tbl">
                  <thead><tr><th className="left">Ticker</th><th>Qty</th><th>Avg Price</th><th>LTP</th><th>P&L</th></tr></thead>
                  <tbody>
                    {portfolio.holdings.map((h) => {
                      const pnl = (h.ltp - h.avg) * h.qty;
                      return (
                        <tr key={h.ticker}>
                          <td className="left"><b>{h.ticker}</b></td>
                          <td>{h.qty}</td>
                          <td>₹{fmt(h.avg)}</td>
                          <td>₹{fmt(h.ltp)}</td>
                          <td style={{ color: pnl >= 0 ? 'var(--green)' : 'var(--red)' }}>{pnl >= 0 ? '+' : ''}₹{fmt(pnl)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {/* TAB 9: PDF / EARNINGS ANALYZER */}
          {tab === 'pdf' && (
            <div className="dx-card">
              <h3>PDF / Earnings Analyzer</h3>
              <p className="dx-muted">Upload a quarterly earnings PDF or annual report to extract highlights and red flags.</p>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 10 }}>
                <input type="file" accept=".pdf" onChange={(e) => setPdfFile(e.target.files?.[0] || null)} />
                <button className="dx-btn" disabled={!pdfFile || pdfBusy} onClick={handlePdfUpload}>
                  {pdfBusy ? 'Analyzing…' : 'Analyze PDF'}
                </button>
              </div>
              {pdfAnalysis && (
                <div style={{ marginTop: 14 }}>
                  <p><b>File:</b> {pdfAnalysis.filename}</p>
                  <p className="dx-muted">{pdfAnalysis.summary}</p>
                  <ul className="dx-list">
                    {(pdfAnalysis.highlights || []).map((h) => <li key={h}>✅ {h}</li>)}
                    {(pdfAnalysis.red_flags || []).map((r) => <li key={r}>⚠ {r}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* TAB 10: ALERTS & AUTOMATION */}
          {tab === 'alerts' && (
            <div className="dx-card">
              <h3>Alerts & Automation</h3>
              <form onSubmit={addAlert} style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
                <input className="dx-input" style={{ flex: 1 }} value={newAlertRule} onChange={(e) => setNewAlertRule(e.target.value)} placeholder="e.g. Price > ₹4,100 or RSI < 30" />
                <button className="dx-btn">Add Rule</button>
              </form>
              <ul className="dx-list">
                {alerts.map((a) => (
                  <li key={a.id} className="dx-row">
                    <span><b>{a.ticker}</b> — {a.rule}</span>
                    <span style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      <Badge label="positive" />
                      <button className="dx-btn danger" style={{ padding: '2px 7px' }} onClick={() => setAlerts((list) => list.filter((x) => x.id !== a.id))}>✕</button>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* TAB 11: DATABASE & SUPERVISOR TRACE */}
          {tab === 'db' && (
            <>
              <div className="dx-card">
                <h3>Supervisor Agent Execution Trace ({result?.ticker || ticker})</h3>
                <ul className="dx-list">
                  {AGENTS.map(([id, label]) => {
                    const a = agents[id];
                    return (
                      <li key={id} className="dx-row">
                        <span><b>{label}</b></span>
                        <Badge label={a?.status === 'success' ? 'positive' : a?.status || 'pending'} />
                      </li>
                    );
                  })}
                </ul>
              </div>

              <div className="dx-card">
                <h3>Database Schema Status ({schema?.database || 'loading'})</h3>
                <div className="dx-kpis" style={{ marginTop: 10 }}>
                  {(schema?.tables || []).map((tb) => (
                    <div key={tb.name} className="dx-kpi">
                      <div className="lbl">{tb.name}</div>
                      <div className="val">{tb.row_count} rows</div>
                      {tb.columns && (
                        <div className="sub">{tb.columns.slice(0, 6).join(', ')}{tb.columns.length > 6 ? '…' : ''}</div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </main>
      </div>

      {/* Floating AI Analyst Chatbot */}
      <AiChatbot
        ticker={result?.ticker || ticker}
        peerTicker={rivalPeer?.ticker || compareTicker}
        riskProfile={riskProfile}
        reportContext={result}
        apiBase={BASE}
      />
    </div>
  );
}