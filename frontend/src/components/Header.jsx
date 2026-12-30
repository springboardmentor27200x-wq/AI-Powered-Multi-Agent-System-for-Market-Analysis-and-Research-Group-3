import { useEffect, useRef, useState } from "react";
import { searchStocks } from "../api.js";
import { MARKETS } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { Brand } from "./Sidebar.jsx";
import Icon from "./Icon.jsx";

// Scheduled exchange hours only; holidays are not known to the app.
function MarketStatus({ market }) {
  const us = market === "US";
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: us ? "America/New_York" : "Asia/Kolkata", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date()).map((x) => [x.type, x.value]));
  const t = p.hour * 60 + +p.minute;
  const open = !/Sat|Sun/.test(p.weekday) && t >= (us ? 570 : 555) && t < (us ? 960 : 930);
  return <span className="market-status hidden text-xs md:inline" title="Based on scheduled hours; holidays not included. Prices may be delayed."><span className={open ? "text-gain" : "text-faint"}>● </span>{open ? "Scheduled open" : "Closed"}</span>;
}

function SearchBox() {
  const { market, selectStock } = useResearch();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const box = useRef(null);

  useEffect(() => {
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setResults(null); };
    const esc = (e) => { if (e.key === "Escape") setResults(null); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, []);

  async function run(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setBusy(true); setError("");
    try { setResults(await searchStocks(query.trim(), market)); }
    catch (err) { setResults(null); setError(err.message); }
    finally { setBusy(false); }
  }

  function pick(r) { setResults(null); setQuery(""); selectStock(r); }

  return (
    <div ref={box} className="relative min-w-0 flex-1">
      <form onSubmit={run} role="search" className="flex items-center gap-2 rounded-xl border border-line bg-canvas px-3 py-1.5 focus-within:border-accent">
        <Icon name="search" size={17} className="shrink-0 text-faint" />
        <label htmlFor="company-search" className="sr-only">Search a company or ticker</label>
        <input id="company-search" value={query} onChange={(e) => setQuery(e.target.value)} autoComplete="off"
               placeholder={market === "US" ? "Search a company or ticker, e.g. Apple" : "Search a company or ticker, e.g. Reliance"}
               className="min-w-0 flex-1 bg-transparent py-1 text-sm outline-none placeholder:text-faint" />
        <button type="submit" disabled={busy} className="rounded-lg bg-navy px-3 py-1 text-xs font-medium text-white hover:bg-navy-hover disabled:opacity-60">
          {busy ? "Searching" : "Search"}
        </button>
      </form>
      {(results || error) && (
        <div className="absolute left-0 right-0 top-full z-30 mt-2 overflow-hidden rounded-xl border border-line bg-white shadow-lg">
          {error && <p role="alert" className="px-4 py-3 text-sm text-loss">{error}</p>}
          {results && results.length === 0 && <p className="px-4 py-3 text-sm text-muted">No matches for “{query.trim()}” on {market}. Try the company name or its ticker.</p>}
          {results && results.length > 0 && (
            <ul className="max-h-80 divide-y divide-line overflow-y-auto">
              {results.map((r) => (
                <li key={r.symbol}>
                  <button type="button" onClick={() => pick(r)} className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left hover:bg-canvas">
                    <span className="min-w-0"><span className="num block text-sm font-semibold">{r.symbol}</span><span className="block truncate text-xs text-muted">{r.name}</span></span>
                    <span className="shrink-0 text-xs text-faint">{r.exchange ?? r.market}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function ProfileMenu({ user, onLogout }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const initial = (user.email[0] ?? "?").toUpperCase();
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}
              className="flex items-center gap-2 rounded-xl border border-line bg-white py-1 pl-1 pr-2.5 hover:border-faint">
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-navy text-xs font-semibold text-white">{initial}</span>
        <Icon name="chevron" size={15} className="text-faint" />
        <span className="sr-only">Account menu</span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-full z-30 mt-2 w-60 overflow-hidden rounded-xl border border-line bg-white shadow-lg">
          <div className="border-b border-line px-4 py-3"><p className="text-xs text-faint">Signed in as</p><p className="truncate text-sm font-medium">{user.email}</p></div>
          <button role="menuitem" type="button" onClick={onLogout} className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-muted hover:bg-canvas hover:text-ink">
            <Icon name="logout" size={16} />Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export default function Header({ user, onLogout }) {
  const { market, setMarket } = useResearch();
  return (
    <header className="app-top no-print relative z-20">
      <div className="mx-auto flex max-w-[1320px] flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
        <a href="#/overview" className="mr-3 lg:hidden"><Brand /></a>
        <div className="order-last flex w-full min-w-0 md:order-none md:w-auto md:max-w-xl md:flex-1"><SearchBox /></div>
        <div className="ml-auto flex items-center gap-3">
          <MarketStatus market={market} />
          <label className="sr-only" htmlFor="market-select">Market</label>
          <select id="market-select" value={market} onChange={(e) => setMarket(e.target.value)}
                  className="rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm font-medium">
            {MARKETS.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </select>
          <ProfileMenu user={user} onLogout={onLogout} />
        </div>
      </div>
    </header>
  );
}
