import { useEffect, useState } from "react";
import { PERIODS, formatCompact, formatPrice } from "../format.js";
import { addSaved, downloadReport, listSaved, removeSaved } from "../api.js";
import { useResearch } from "../state/ResearchContext.jsx";
import Icon from "./Icon.jsx";
import { Button, Card, Pill, Segmented, Skeleton } from "./ui.jsx";

/** Company summary and the run controls, shown at the top of every stock page. */
export default function StockBar() {
  const r = useResearch();
  const { selected, profile, history, loading, running, hasResults } = r;
  const bars = history?.bars ?? [];
  const last = bars[bars.length - 1];
  const prev = bars[bars.length - 2];
  const change = last && prev ? last.close - prev.close : null;
  const pct = change != null ? (change / prev.close) * 100 : null;
  const up = change != null && change >= 0;
  const currency = history?.currency;
  const name = profile?.name || selected.name;
  const facts = [profile?.sector, profile?.industry, profile?.exchange].filter(Boolean);
  const ready = bars.length > 0 && !loading;
  const [downloadError, setDownloadError] = useState("");
  const [watched, setWatched] = useState(null); // null = not known yet

  useEffect(() => {
    let cancelled = false;
    setWatched(null);
    listSaved().then((rows) => { if (!cancelled) setWatched(rows.some((row) => row.ticker === selected.symbol)); })
      .catch(() => { if (!cancelled) setWatched(false); });
    return () => { cancelled = true; };
  }, [selected.symbol]);

  async function toggleWatch() {
    try {
      if (watched) { await removeSaved(selected.symbol); setWatched(false); }
      else { await addSaved(selected.symbol, selected.market, name); setWatched(true); }
    } catch (e) {
      setDownloadError(e.message);
    }
  }

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-4">
          <span aria-hidden="true" className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-navy text-lg font-semibold text-white">
            {name.replace(/[^A-Za-z]/g, "").slice(0, 1).toUpperCase() || "?"}
          </span>
          <div className="min-w-0">
            <h1 className="truncate text-xl font-semibold tracking-tight">{name}</h1>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <Pill tone="accent" className="num">{selected.symbol}</Pill>
              <button type="button" onClick={toggleWatch} disabled={watched === null} aria-pressed={!!watched}
                      className={`no-print flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium transition-colors ${
                        watched ? "border-warn bg-warn-soft text-warn" : "border-line text-muted hover:border-faint"}`}>
                <Icon name="star" size={13} />{watched ? "Watching" : "Watch"}
              </button>
              {facts.map((f) => <span key={f} className="text-sm text-muted">{f}</span>)}
              {profile?.market_cap ? <span className="num text-sm text-muted">Market cap {formatCompact(profile.market_cap)} {currency ?? ""}</span> : null}
            </div>
          </div>
        </div>
        <div className="text-right">
          {last ? (
            <>
              <p className="num text-2xl font-semibold tracking-tight">{formatPrice(last.close, currency)}</p>
              {change != null && (
                <p className="mt-0.5"><Pill tone={up ? "gain" : "loss"} className="num">{up ? "+" : ""}{change.toFixed(2)} ({up ? "+" : ""}{pct.toFixed(2)}%)</Pill></p>
              )}
            </>
          ) : <Skeleton className="h-10 w-32" />}
        </div>
      </div>

      <div className="no-print mt-5 flex flex-wrap items-end gap-4 border-t border-line pt-4">
        <div>
          <p className="mb-1 text-xs text-muted">Analysis period</p>
          <Segmented label="Period" options={PERIODS} value={r.period} onChange={r.setPeriod} size="sm" />
        </div>
        <label className="text-xs text-muted">
          Research focus (optional)
          <input type="text" value={r.question} onChange={(e) => r.setQuestion(e.target.value)} placeholder="e.g. Is it risky? or: news only" maxLength={300} disabled={running}
                 className="mt-1 block w-56 rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm text-ink outline-none focus:border-accent" />
        </label>
        <label className="text-xs text-muted">
          Peer tickers (optional)
          <input type="text" value={r.peers} onChange={(e) => r.setPeers(e.target.value)} placeholder="e.g. TCS, INFY" maxLength={120} disabled={running}
                 className="mt-1 block w-44 rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm text-ink outline-none focus:border-accent" />
        </label>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {r.report && r.taskId && (
            <>
              <Button onClick={() => downloadReport(r.taskId, `${selected.symbol}-research-report.md`).catch((e) => setDownloadError(e.message))}>
                <Icon name="download" size={16} />Markdown
              </Button>
              <Button onClick={() => window.print()}><Icon name="print" size={16} />PDF</Button>
            </>
          )}
          <Button variant="primary" onClick={r.runAnalysis} disabled={!ready || running}>
            <Icon name={running ? "refresh" : "play"} size={16} className={running ? "animate-spin" : ""} />
            {running ? "Running research" : hasResults ? "Run again" : "Run research"}
          </Button>
        </div>
      </div>
      {(r.runError || downloadError) && <p role="alert" className="mt-3 text-sm text-loss">{r.runError || downloadError}</p>}
    </Card>
  );
}
