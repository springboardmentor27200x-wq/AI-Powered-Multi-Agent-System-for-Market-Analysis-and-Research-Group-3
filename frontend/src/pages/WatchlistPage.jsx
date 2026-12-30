import { useEffect, useState } from "react";
import { addSaved, listSaved, removeSaved } from "../api.js";
import { MARKETS, formatDate } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { Quote, useQuotes } from "../components/Quotes.jsx";
import AlertPanel from "../components/AlertPanel.jsx";
import Icon from "../components/Icon.jsx";
import { Button, Card, Empty, ErrorNote, PageHeader, Pill, Skeleton } from "../components/ui.jsx";

export default function WatchlistPage() {
  const { selectStock } = useResearch();
  const [find, setFind] = useState("");
  const [az, setAz] = useState(false);
  const [market, setMarket] = useState(MARKETS[0].id);
  const [ticker, setTicker] = useState("");
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState("");
  const quotes = useQuotes(saved);
  const [busy, setBusy] = useState(false);

  useEffect(() => { listSaved().then(setSaved).catch((e) => setError(e.message)); }, []);

  async function add(e) {
    e.preventDefault();
    if (!ticker.trim()) return;
    setBusy(true);
    setError("");
    try {
      const row = await addSaved(ticker.trim().toUpperCase(), market, null);
      setSaved((s) => [row, ...(s ?? []).filter((r) => r.ticker !== row.ticker)]);
      setTicker("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(row) {
    const prev = saved;
    setSaved((s) => s.filter((r) => r.saved_stock_id !== row.saved_stock_id));
    try {
      await removeSaved(row.ticker);
    } catch (e) {
      setSaved(prev);
      setError(e.message);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Watchlist" description="Stocks you want to come back to. Open one to research it." />
      <Card className="p-4">
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          {MARKETS.map((m) => (
            <label key={m.id} className="flex items-center gap-1.5 text-sm">
              <input type="radio" name="market" checked={market === m.id} onChange={() => setMarket(m.id)} />
              {m.label}
            </label>
          ))}
          <label className="text-sm">
            <span className="mb-1 block text-muted">Ticker</span>
            <input value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="e.g. RELIANCE" maxLength={32}
                   className="w-48 rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm outline-none focus:border-accent" />
          </label>
          <Button variant="primary" type="submit" disabled={busy || !ticker.trim()}><Icon name="star" size={15} />Add to watchlist</Button>
        </form>
      </Card>

      {error && <ErrorNote>{error}</ErrorNote>}
      <Card>
        {saved === null ? <div className="space-y-3 p-5"><Skeleton className="h-12" /><Skeleton className="h-12" /></div>
          : saved.length === 0 ? <Empty icon="star" title="Your watchlist is empty" text="Add a ticker above, or open a stock from Stock research and star it there." />
          : (
            <>
            <div className="flex gap-2 p-3">
              <input aria-label="Search watchlist" placeholder="Search watchlist" value={find} onChange={(e) => setFind(e.target.value)} className="flex-1 rounded-lg border bg-white px-3 py-1.5 text-sm" />
              <Button variant="ghost" onClick={() => setAz((v) => !v)}>{az ? "Sorted A to Z" : "Sort A to Z"}</Button>
            </div>
            <ul className="divide-y divide-line">
              {saved.filter((r) => `${r.ticker} ${r.name ?? ""}`.toLowerCase().includes(find.toLowerCase())).sort((a, b) => az ? a.ticker.localeCompare(b.ticker) : 0).map((r) => (
                <li key={r.saved_stock_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3.5">
                  <div className="min-w-[140px] flex-1">
                    <p className="num text-sm font-semibold">{r.ticker}</p>
                    <p className="text-xs text-muted">{r.name || "—"} · added {formatDate(r.created_at)}</p>
                  </div>
                  <Quote q={quotes[r.ticker]} />
                  <Pill tone="neutral">{r.market}</Pill>
                  <Button onClick={() => selectStock({ symbol: r.ticker, name: r.name || r.ticker, market: r.market })}>Research</Button>
                  <Button variant="ghost" onClick={() => remove(r)} aria-label={`Remove ${r.ticker} from watchlist`}>
                    <Icon name="x" size={15} />Remove
                  </Button>
                </li>
              ))}
            </ul>
            </>
          )}
      </Card>
      {saved !== null && <AlertPanel saved={saved} />}
    </div>
  );
}
