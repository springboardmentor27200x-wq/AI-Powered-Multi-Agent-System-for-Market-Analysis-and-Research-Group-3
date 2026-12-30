import { useEffect, useState } from "react";
import { getHistory } from "../api.js";

/** Latest daily close and change for saved stocks (first 12, to spare the data provider). */
export function useQuotes(rows) {
  const [quotes, setQuotes] = useState({});
  useEffect(() => {
    let live = true;
    (rows ?? []).slice(0, 12).forEach((r) => {
      getHistory(r.ticker, r.market, "1mo", "1d").then((h) => {
        const [prev, last] = h.bars.slice(-2);
        if (live && last) setQuotes((q) => ({ ...q, [r.ticker]: { close: last.close, date: last.date, volume: last.volume, chg: (last.close / prev.close - 1) * 100 } }));
      }).catch(() => { if (live) setQuotes((q) => ({ ...q, [r.ticker]: null })); });
    });
    return () => { live = false; };
  }, [rows]);
  return quotes;
}

export function Quote({ q }) {
  if (!q) return <span className="text-xs text-muted">{q === null ? "Price unavailable" : "–"}</span>;
  return (
    <span className="num text-right text-sm" title={`Daily close ${q.date}, may be delayed`}>
      <b className="block">{q.close.toFixed(2)}</b>
      <span className={q.chg >= 0 ? "text-gain" : "text-loss"}>{q.chg >= 0 ? "+" : ""}{q.chg.toFixed(2)}%</span>
    </span>
  );
}
