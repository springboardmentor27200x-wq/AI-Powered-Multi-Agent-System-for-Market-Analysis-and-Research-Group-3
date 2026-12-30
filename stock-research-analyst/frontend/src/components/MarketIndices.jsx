import { useCallback, useEffect, useState } from "react";
import { getHistory } from "../api.js";
import { Button, Card, CardHeader, Skeleton } from "./ui.jsx";
import { PriceChart } from "./charts.jsx";

const INDICES = [["NIFTY 50", "^NSEI", "NSE"], ["SENSEX", "^BSESN", "BSE"], ["NIFTY BANK", "^NSEBANK", "NSE"]];
const num = (v) => v.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export default function MarketIndices() {
  const [data, setData] = useState(null);
  const [at, setAt] = useState(null);
  const [pick, setPick] = useState(0);
  const load = useCallback(() => {
    setData(null);
    Promise.allSettled(INDICES.map(([, s, m]) => getHistory(s, m, "6mo", "1d")))
      .then((r) => { setData(r.map((x) => x.value?.bars?.length > 1 ? x.value : null)); setAt(new Date()); });
  }, []);
  useEffect(load, [load]);
  const sel = data?.[pick];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        {INDICES.map(([name], i) => {
          if (!data) return <Skeleton key={name} className="h-24" />;
          const bars = data[i]?.bars;
          const last = bars?.at(-1).close, prev = bars?.at(-2).close;
          const chg = bars ? (last / prev - 1) * 100 : null;
          return (
            <button key={name} type="button" onClick={() => setPick(i)} aria-pressed={pick === i}
                    className={`rounded-xl border bg-white p-4 text-left ${pick === i ? "border-accent" : "border-line"}`}>
              <span className="text-xs text-muted">{name}</span>
              <span className="num block text-2xl font-semibold">{bars ? num(last) : "Unavailable"}</span>
              {bars && <span className={`num text-xs ${chg >= 0 ? "text-gain" : "text-loss"}`}>{chg >= 0 ? "+" : ""}{chg.toFixed(2)}% on last daily bar</span>}
            </button>
          );
        })}
      </div>
      {sel && (
        <Card>
          <CardHeader title={`${INDICES[pick][0]}, 6 months`} subtitle={`Daily data, may be delayed. Fetched ${at.toLocaleTimeString()}.`} action={<Button variant="ghost" onClick={load}>Refresh</Button>} />
          <div className="p-4"><PriceChart bars={sel.bars} interval="1d" volume={false} height={260} currency={sel.currency} /></div>
        </Card>
      )}
      {data && !sel && <Button variant="ghost" onClick={load}>Retry index data</Button>}
      <p className="text-xs text-faint">Market-wide movers and news are not available from the current data service.</p>
    </div>
  );
}
