import { useMemo, useState } from "react";
import { INTERVALS, formatCompact, formatDateTime, formatPercent, formatPrice } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { PriceChart } from "../components/charts.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Card, CardHeader, Chip, ErrorNote, MetricCard, PageHeader, Pill, Segmented, Skeleton } from "../components/ui.jsx";

const SEVERITY = { error: "loss", warning: "warn", info: "neutral" };

function Stats({ bars, currency }) {
  const s = useMemo(() => {
    const first = bars[0], last = bars[bars.length - 1];
    return {
      ret: ((last.close - first.close) / first.close) * 100,
      high: Math.max(...bars.map((b) => b.high)), low: Math.min(...bars.map((b) => b.low)),
      volume: bars.reduce((a, b) => a + b.volume, 0) / bars.length,
    };
  }, [bars]);
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <MetricCard label="Return over period" value={formatPercent(s.ret)} tone={s.ret >= 0 ? "gain" : "loss"} note={`${bars.length} bars, ${bars[0].date} to ${bars[bars.length - 1].date}`} />
      <MetricCard label="Period high" value={formatPrice(s.high, currency)} />
      <MetricCard label="Period low" value={formatPrice(s.low, currency)} />
      <MetricCard label="Average volume" value={formatCompact(s.volume)} />
    </div>
  );
}

export default function ResearchPage() {
  const r = useResearch();
  const [kind, setKind] = useState("candles");
  const [sma, setSma] = useState([20]);
  const [volume, setVolume] = useState(true);
  if (!r.selected) return <div className="space-y-5"><PageHeader title="Stock research" /><NoStock /></div>;

  const { history, profile, loading, error } = r;
  const bars = history?.bars ?? [];
  const toggle = (w) => setSma((s) => (s.includes(w) ? s.filter((x) => x !== w) : [...s, w].sort((a, b) => a - b)));
  const issues = history?.validation?.issues ?? [];

  return (
    <div className="space-y-5">
      <PageHeader title="Stock research" description="Price history, company profile and the quality of the data behind them." />
      <StockBar />

      {error ? (
        <ErrorNote>{error} <button type="button" onClick={r.reload} className="ml-2 font-medium underline">Try again</button></ErrorNote>
      ) : (
        <>
          {bars.length > 0 && <Stats bars={bars} currency={history.currency} />}
          <Card>
            <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3">
              <Segmented label="Interval" options={INTERVALS} value={r.interval} onChange={r.setIntervalValue} size="sm" />
              <Segmented label="Chart type" options={[{ id: "candles", label: "Candles" }, { id: "line", label: "Line" }]} value={kind} onChange={setKind} size="sm" />
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Overlays">
                {[20, 50, 200].map((w) => <Chip key={w} active={sma.includes(w)} onClick={() => toggle(w)}>SMA {w}</Chip>)}
                <Chip active={volume} onClick={() => setVolume((v) => !v)}>Volume</Chip>
              </div>
              {loading && <span role="status" className="ml-auto text-sm text-muted">Loading price data…</span>}
            </div>
            <div className="p-5">
              {bars.length > 0
                ? <PriceChart bars={bars} interval={history.interval} kind={kind} volume={volume} smaWindows={sma} height={560} currency={history.currency} />
                : <Skeleton className="h-[560px]" />}
            </div>
          </Card>

          {bars.length > 0 && (
            <div className="grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Company profile" />
                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4 text-sm">
                  {[["Sector", profile?.sector], ["Industry", profile?.industry], ["Exchange", profile?.exchange], ["Country", profile?.country], ["Currency", history.currency]]
                    .filter(([, v]) => v).map(([k, v]) => <div key={k}><dt className="text-xs text-faint">{k}</dt><dd className="font-medium">{v}</dd></div>)}
                  {profile?.website && <div><dt className="text-xs text-faint">Website</dt><dd><a className="font-medium text-accent hover:underline" href={profile.website} target="_blank" rel="noopener noreferrer">{profile.website.replace(/^https?:\/\//, "")}</a></dd></div>}
                  {profile?.summary && <div className="col-span-2"><dt className="text-xs text-faint">About</dt><dd className="line-clamp-5 text-muted">{profile.summary}</dd></div>}
                </dl>
              </Card>
              <div className="space-y-5">
                <Card>
                  <CardHeader title="Data quality" subtitle={`${history.validation.rows_in} rows received, ${history.validation.rows_out} used`}
                              action={<Pill tone={history.validation.usable ? "gain" : "loss"}>{history.validation.usable ? "Usable" : "Not usable"}</Pill>} />
                  {issues.length === 0 ? <p className="px-5 py-4 text-sm text-muted">No missing values, duplicate dates or inconsistent bars were found.</p> : (
                    <ul className="divide-y divide-line">
                      {issues.map((i) => (
                        <li key={i.code} className="flex items-start gap-3 px-5 py-3 text-sm">
                          <Pill tone={SEVERITY[i.severity]} className="mt-0.5 shrink-0">{i.severity}</Pill>
                          <span>{i.message} <span className="text-faint">({i.count})</span></span>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
                <Card>
                  <CardHeader title="Data source" />
                  <dl className="space-y-2 px-5 py-4 text-sm">
                    <div className="flex justify-between gap-3"><dt className="text-muted">Provider</dt><dd><a className="font-medium text-accent hover:underline" href={history.source.source_url} target="_blank" rel="noopener noreferrer">{history.source.provider}</a></dd></div>
                    <div className="flex justify-between gap-3"><dt className="text-muted">Retrieved</dt><dd className="font-medium">{formatDateTime(history.source.retrieved_at)}</dd></div>
                    <div className="flex justify-between gap-3"><dt className="text-muted">Content hash</dt><dd className="num font-medium">{history.source.content_hash.slice(0, 16)}…</dd></div>
                  </dl>
                </Card>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
