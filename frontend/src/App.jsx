import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";

const API = "http://localhost:8000/api";
const AGENTS = ["technical_agent", "fundamental_agent", "news_agent", "risk_agent", "supervisor_agent"];

function formatMoney(val, market) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const symbol = market === "NSE" || market === "BSE" ? "₹" : "$";
  return `${symbol}${num.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

function getAgentSummary(agentName, result, conflicts, sources) {
  if (!result) return "Ready";
  const agents = result.agents || {};
  const tech = agents.technical_agent?.output || result.bundle?.technical || {};
  const fund = agents.fundamental_agent?.output || result.bundle?.fundamental || {};
  const risk = agents.risk_agent?.output || result.bundle?.risk || {};
  const md = result.report?.markdown || "";

  if (agentName === "technical_agent") {
    const sig = tech.signal || tech.trend || (md.match(/\*\*([a-z]+)\*\*\s*signal/i)?.[1] || (md.match(/Signal:\*\*\s*(?:Completed\s*\/\s*)?([a-z]+)/i)?.[1]));
    return sig ? `Completed • ${sig}` : "Completed";
  }
  if (agentName === "fundamental_agent") {
    const margin = fund.profit_margin ?? md.match(/Profit Margin:\*\*\s*([^\n]+)/i)?.[1];
    return margin ? `Completed • ${margin}` : "Completed";
  }
  if (agentName === "news_agent") {
    const count = sources?.length || result.bundle?.news?.length || 0;
    return `Completed • ${count} Articles`;
  }
  if (agentName === "risk_agent") {
    const tier = risk.tier || risk.risk_tier || (md.match(/assigned a \*\*([^*]+)\*\*\s*tier/i)?.[1] || md.match(/Risk Tier:\*\*\s*([a-z]+)/i)?.[1]);
    return tier ? `Completed • ${tier}` : "Completed";
  }
  if (agentName === "supervisor_agent") {
    return `Completed • ${conflicts.length} Conflicts`;
  }
  return "Completed";
}

function getSentimentCounts(sources, md = "") {
  const posM = md.match(/(\d+)\s*Positive/i) || md.match(/Positive:\*{0,2}\s*(\d+)/i);
  const negM = md.match(/(\d+)\s*Negative/i) || md.match(/Negative:\*{0,2}\s*(\d+)/i);
  const neuM = md.match(/(\d+)\s*Neutral/i) || md.match(/Neutral:\*{0,2}\s*(\d+)/i);
  if (posM || negM || neuM) {
    return {
      pos: posM ? Number(posM[1]) : 0,
      neg: negM ? Number(negM[1]) : 0,
      neu: neuM ? Number(neuM[1]) : 0,
    };
  }
  let pos = 0, neg = 0, neu = 0;
  for (const s of sources || []) {
    const label = String(s.sentiment || s.label || "").toLowerCase();
    if (label.includes("pos")) pos += 1;
    else if (label.includes("neg")) neg += 1;
    else neu += 1;
  }
  return { pos, neu, neg };
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [ticker, setTicker] = useState("AAPL");
  const [market, setMarket] = useState("US");
  const [period, setPeriod] = useState("6mo");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [watchlist, setWatchlist] = useState([]);
  const [history, setHistory] = useState([]);
  const [sources, setSources] = useState([]);

  const headers = { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) };

  async function loadSidebar(tok = token) {
    if (!tok) return;
    const h = { Authorization: `Bearer ${tok}` };
    const [w, hist] = await Promise.all([fetch(`${API}/watchlist`, { headers: h }), fetch(`${API}/research/history`, { headers: h })]);
    if (w.ok) setWatchlist(await w.json());
    if (hist.ok) setHistory(await hist.json());
  }

  useEffect(() => { if (token) loadSidebar(token); }, [token]);

  async function handleAuth(e) {
    e.preventDefault(); setError("");
    const r = await fetch(`${API}/auth/${mode}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
    const d = await r.json();
    if (!r.ok) return setError(d.detail || "Auth failed");
    localStorage.setItem("token", d.access_token); setToken(d.access_token);
  }

  async function runResearch(sym = ticker) {
    setLoading(true); setError("");
    try {
      const r = await fetch(`${API}/research/run`, { method: "POST", headers, body: JSON.stringify({ ticker: sym, market, period }) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Research failed");
      setSources(d.bundle?.news || []); setResult(d); loadSidebar();
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }

  async function openHistory(taskId) {
    setLoading(true); setError("");
    try {
      const r = await fetch(`${API}/research/${taskId}`, { headers });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Could not load run");
      setTicker(d.ticker); setMarket(d.market); setPeriod(d.requested_period);
      setSources(d.sources || []);
      setResult({ task_id: d.task_id, status: d.status, bundle: { symbol: d.ticker, company_name: d.ticker, chart: [] }, agents: d.agents || {}, report: d.report });
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }

  async function deleteWatch(sym) {
    await fetch(`${API}/watchlist/${encodeURIComponent(sym)}`, { method: "DELETE", headers });
    loadSidebar();
  }

  async function saveWatch(sym) {
    await fetch(`${API}/watchlist`, { method: "POST", headers, body: JSON.stringify({ ticker: sym }) });
    loadSidebar();
  }

  function downloadMd() {
    if (!result?.report?.markdown) return;
    const blob = new Blob([result.report.markdown], { type: "text/markdown" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `${result.bundle?.symbol || ticker}_report.md`; a.click();
  }

  if (!token) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <form onSubmit={handleAuth} className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-8 space-y-4 shadow-xl">
          <div className="text-xs uppercase tracking-widest text-emerald-400">Gemini + LangGraph</div>
          <h1 className="text-2xl font-bold">Multi-Agent Stock Analyst</h1>
          <p className="text-sm text-slate-400">Research analysis only — not guaranteed financial advice.</p>
          {error && <div className="p-3 rounded bg-rose-950/70 border border-rose-800 text-rose-200 text-sm">{error}</div>}
          <input className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <input type="password" className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button className="w-full py-2.5 rounded-lg bg-emerald-500 text-slate-950 font-semibold hover:bg-emerald-400">{mode === "login" ? "Sign In" : "Create Account"}</button>
          <button type="button" onClick={() => setMode(mode === "login" ? "register" : "login")} className="w-full text-xs text-slate-400 hover:text-slate-200">{mode === "login" ? "Need an account? Register" : "Already have an account? Sign in"}</button>
        </form>
      </div>
    );
  }

  const chartData = result?.bundle?.chart || [];
  const conflicts = result?.agents?.conflicts || result?.agents?.supervisor_agent?.output?.conflicts || [];
  const md = result?.report?.markdown || "";
  const latestClose = result?.bundle?.latest_close ?? (chartData.length ? chartData[chartData.length - 1]?.close : null) ?? md.match(/Latest Close:\*\*\s*\$?([0-9.,]+)/i)?.[1];
  const periodReturn = result?.bundle?.period_return ?? md.match(/Period Return:\*\*\s*([+-]?[0-9.,]+%)/i)?.[1];
  const techSignal = result?.agents?.technical_agent?.output?.signal || (md.match(/\*\*([a-z]+)\*\*\s*signal/i)?.[1] || (md.match(/Signal:\*\*\s*(?:Completed\s*\/\s*)?([a-z]+)/i)?.[1])) || "—";
  const riskTier = result?.agents?.risk_agent?.output?.tier || (md.match(/assigned a \*\*([^*]+)\*\*\s*tier/i)?.[1] || md.match(/Risk Tier:\*\*\s*([a-z]+)/i)?.[1]) || "—";
  const sentiment = getSentimentCounts(sources, md);
  const returnNum = typeof periodReturn === "number" ? periodReturn : parseFloat(String(periodReturn || "").replace("%", ""));

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <aside className="w-64 bg-slate-900 border-r border-slate-800 p-5 flex flex-col gap-6">
        <div><div className="text-emerald-400 text-xs font-semibold uppercase">Stock Analyst</div><div className="font-bold text-lg">Watchlist & History</div></div>
        <div><div className="text-xs text-slate-400 mb-2">Saved Stocks</div><div className="flex flex-wrap gap-2">{watchlist.map((w) => <span key={w.id} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 text-xs border border-slate-700"><button onClick={() => { setTicker(w.ticker); runResearch(w.ticker); }} className="hover:text-emerald-300">{w.ticker}</button><button onClick={() => deleteWatch(w.ticker)} title="Remove" className="text-slate-400 hover:text-rose-400">×</button></span>)}</div></div>
        <div className="flex-1 overflow-auto"><div className="text-xs text-slate-400 mb-2">Recent Runs</div><div className="space-y-1.5">{history.map((h) => <button key={h.task_id} onClick={() => openHistory(h.task_id)} className="w-full text-left px-3 py-2 rounded bg-slate-800/70 hover:bg-slate-800 text-xs flex justify-between"><span>#{h.task_id} {h.ticker}</span><span className="text-emerald-400">{h.status}</span></button>)}</div></div>
        <button onClick={() => { localStorage.removeItem("token"); setToken(""); }} className="text-xs text-rose-400 hover:underline">Sign out</button>
      </aside>
      <main className="flex-1 p-6 space-y-6 max-w-6xl mx-auto">
        <header className="flex flex-wrap gap-3 items-center justify-between bg-slate-900 border border-slate-800 p-4 rounded-2xl">
          <div className="flex flex-wrap gap-2 items-center">
            <input className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 w-32 uppercase" value={ticker} onChange={(e) => setTicker(e.target.value)} />
            <select className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-700" value={market} onChange={(e) => setMarket(e.target.value)}><option value="US">US</option><option value="NSE">NSE</option><option value="BSE">BSE</option></select>
            <select className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-700" value={period} onChange={(e) => setPeriod(e.target.value)}><option value="3mo">3M</option><option value="6mo">6M</option><option value="1y">1Y</option></select>
            <button onClick={() => runResearch()} disabled={loading} className="px-4 py-2 rounded-lg bg-emerald-500 text-slate-950 font-semibold hover:bg-emerald-400 disabled:opacity-50">{loading ? "Running Agents..." : "Analyze Stock"}</button>
            <button onClick={() => saveWatch(ticker)} className="px-3 py-2 rounded-lg bg-slate-800 border border-slate-700 text-sm">+ Watch</button>
          </div>
          {result && <div className="flex gap-2"><button onClick={downloadMd} className="px-3 py-2 rounded-lg bg-sky-500/20 border border-sky-500/40 text-sky-300 text-sm">Export Markdown</button><button onClick={() => window.print()} className="px-3 py-2 rounded-lg bg-slate-800 border border-slate-700 text-slate-200 text-sm">Print / PDF</button></div>}
        </header>
        {error && <div className="p-4 rounded-xl bg-rose-950 border border-rose-800 text-rose-200 text-sm">{error}</div>}

        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-emerald-400">LangGraph Multi-Agent Workflow</h2>
            <span className="text-[11px] text-slate-400">{loading ? "Executing state graph..." : result ? "Run completed" : "Ready to run"}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-200 font-medium">1. Market Data</div>
            <span className="text-slate-500">→</span>
            <div className={`px-3 py-1.5 rounded-lg border font-medium ${result ? "bg-emerald-950/40 border-emerald-700/60 text-emerald-300" : "bg-slate-950 border-slate-700 text-slate-300"}`}>2. Technical + Fundamental + News + Risk</div>
            <span className="text-slate-500">→</span>
            <div className={`px-3 py-1.5 rounded-lg border font-medium ${result ? "bg-emerald-950/40 border-emerald-700/60 text-emerald-300" : "bg-slate-950 border-slate-700 text-slate-300"}`}>3. Supervisor Check</div>
            <span className="text-slate-500">→</span>
            <div className={`px-3 py-1.5 rounded-lg border font-medium ${result ? "bg-sky-950/40 border-sky-700/60 text-sky-300" : "bg-slate-950 border-slate-700 text-slate-300"}`}>4. Gemini Report</div>
            <span className="text-slate-500">→</span>
            <div className={`px-3 py-1.5 rounded-lg border font-medium ${result ? "bg-emerald-950/40 border-emerald-700/60 text-emerald-300" : "bg-slate-950 border-slate-700 text-slate-300"}`}>5. Neon PostgreSQL</div>
          </div>
        </section>

        <section className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {AGENTS.map((a) => (
            <div key={a} className="bg-slate-900 border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] text-slate-400 uppercase">{a.replace("_agent", "")}</div>
              <div className="text-sm font-semibold text-emerald-400 mt-1 truncate">{getAgentSummary(a, result, conflicts, sources)}</div>
            </div>
          ))}
        </section>

        {result && (
          <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-[11px] uppercase text-slate-400">Latest Close</div>
              <div className="text-xl font-bold text-slate-100 mt-1">{formatMoney(latestClose, market)}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-[11px] uppercase text-slate-400">Period Return</div>
              <div className={`text-xl font-bold mt-1 ${!Number.isNaN(returnNum) ? (returnNum >= 0 ? "text-emerald-400" : "text-rose-400") : "text-slate-100"}`}>
                {typeof periodReturn === "number" ? `${periodReturn >= 0 ? "+" : ""}${periodReturn.toFixed(2)}%` : (periodReturn || "—")}
              </div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-[11px] uppercase text-slate-400">Technical Signal</div>
              <div className="text-xl font-bold text-sky-300 mt-1 capitalize">{techSignal}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-[11px] uppercase text-slate-400">Risk Tier</div>
              <div className="text-xl font-bold text-amber-300 mt-1 capitalize">{riskTier}</div>
            </div>
          </section>
        )}

        {result && (
          conflicts.length > 0 ? (
            <section className="bg-amber-950/50 border border-amber-700 rounded-xl p-4 space-y-1">
              <div className="text-sm font-semibold text-amber-300">Conflicting Signals Detected</div>
              {conflicts.map((c, i) => <div key={i} className="text-xs text-amber-100">• {c}</div>)}
            </section>
          ) : (
            <section className="bg-emerald-950/30 border border-emerald-800/60 rounded-xl px-4 py-2.5 flex items-center justify-between text-xs">
              <span className="text-emerald-300 font-medium">Supervisor Check: No conflicts detected across agents</span>
              <span className="text-slate-400">Verified JSON synthesis</span>
            </section>
          )
        )}

        {chartData.length > 0 && (
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
            <h2 className="font-semibold mb-3">{result.bundle.company_name} ({result.bundle.symbol}) — Price, SMA20, EMA20</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #334155" }} />
                  <Legend />
                  <Line type="monotone" dataKey="close" stroke="#34d399" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="sma20" stroke="#38bdf8" dot={false} strokeWidth={1.5} />
                  <Line type="monotone" dataKey="ema20" stroke="#f59e0b" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>
        )}

        {result?.report?.markdown && (
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h2 className="font-semibold text-lg">Consolidated Research Report</h2>
            <div className="space-y-2.5 text-sm text-slate-200 leading-relaxed [&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-emerald-300 [&_h2]:mt-4 [&_h2]:mb-1.5 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:space-y-1 [&_strong]:text-slate-100">
              <ReactMarkdown>{result.report.markdown}</ReactMarkdown>
            </div>
            <div className="text-xs text-slate-400 border-t border-slate-800 pt-3">{result.report.limitations}</div>
          </section>
        )}

        {sources.length > 0 && (
          <section className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-base">Source Links & Timestamps</h2>
              <div className="flex gap-2 text-xs">
                <span className="px-2.5 py-0.5 rounded-full bg-emerald-950 border border-emerald-700/60 text-emerald-300">{sentiment.pos} Positive</span>
                <span className="px-2.5 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-slate-300">{sentiment.neu} Neutral</span>
                <span className="px-2.5 py-0.5 rounded-full bg-rose-950 border border-rose-700/60 text-rose-300">{sentiment.neg} Negative</span>
              </div>
            </div>
            <ul className="space-y-1.5 text-xs text-slate-300">
              {sources.map((src, i) => (
                <li key={i} className="flex flex-wrap justify-between gap-2 border-b border-slate-800/70 pb-1.5">
                  <span>{src.url ? <a href={src.url} target="_blank" rel="noreferrer" className="text-sky-400 hover:underline">{src.title}</a> : src.title}</span>
                  <span className="text-slate-400">{src.published_at || "timestamp unavailable"}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
