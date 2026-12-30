import { formatMetric } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { TechnicalChart } from "../components/charts.jsx";
import NeedsRun from "../components/NeedsRun.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Card, CardHeader, Disclaimer, Findings, Limitations, MetricCard, MetricGrid, PageHeader, StatusPill } from "../components/ui.jsx";

const ABOUT = "Moving averages, RSI and MACD on the price history, with an interactive chart and the trend the indicators point to.";
const TREND = { upward: ["Upward", "gain"], downward: ["Downward", "loss"], mixed: ["Mixed", "warn"], insufficient_data: ["Not enough data", "neutral"] };
const TILES = [
  { key: "last_close", label: "Last close" }, { key: "rsi_14", label: "RSI (14)" }, { key: "sma_50", label: "SMA 50" }, { key: "sma_200", label: "SMA 200" },
  { key: "macd", label: "MACD" }, { key: "ema_12", label: "EMA 12" }, { key: "ema_26", label: "EMA 26" }, { key: "hist_vol_annualized", label: "Volatility (annualised)" },
];

/** Plain-language reading of each indicator, derived only from the metric values. */
function readings(m) {
  const v = (k) => m[k]?.value;
  const rows = [];
  if (v("rsi_14") != null) rows.push(["RSI (14)", formatMetric(m.rsi_14), v("rsi_14") >= 70 ? "In the overbought zone (70 or above)" : v("rsi_14") <= 30 ? "In the oversold zone (30 or below)" : "In the neutral range"]);
  if (v("macd") != null && v("macd_signal") != null) rows.push(["MACD vs signal", `${v("macd").toFixed(2)} / ${v("macd_signal").toFixed(2)}`, v("macd") > v("macd_signal") ? "MACD is above its signal line" : "MACD is below its signal line"]);
  if (v("last_close") != null && v("sma_50") != null) rows.push(["Price vs SMA 50", `${v("last_close").toFixed(2)} / ${v("sma_50").toFixed(2)}`, v("last_close") > v("sma_50") ? "Price is above the 50-day average" : "Price is below the 50-day average"]);
  if (v("last_close") != null && v("sma_200") != null) rows.push(["Price vs SMA 200", `${v("last_close").toFixed(2)} / ${v("sma_200").toFixed(2)}`, v("last_close") > v("sma_200") ? "Price is above the 200-day average" : "Price is below the 200-day average"]);
  if (v("ema_12") != null && v("ema_26") != null) rows.push(["EMA 12 vs EMA 26", `${v("ema_12").toFixed(2)} / ${v("ema_26").toFixed(2)}`, v("ema_12") > v("ema_26") ? "Short-term average is above the longer one" : "Short-term average is below the longer one"]);
  if (v("hist_vol_20d_annualized") != null) rows.push(["Volatility, last 20 days", formatMetric(m.hist_vol_20d_annualized), v("hist_vol_annualized") != null && v("hist_vol_20d_annualized") > v("hist_vol_annualized") ? "Higher than the full-period figure" : "At or below the full-period figure"]);
  return rows;
}

export default function TechnicalPage() {
  const { selected, results } = useResearch();
  if (!selected) return <div className="space-y-5"><PageHeader title="Technical analysis" /><NoStock /></div>;
  const out = results.technical;
  const cd = out?.artifacts?.chart_data;
  const [trendText, trendTone] = TREND[out?.artifacts?.trend] ?? TREND.insufficient_data;

  return (
    <div className="space-y-5">
      <PageHeader title="Technical analysis" description={ABOUT} actions={out && <StatusPill status={out.status} />} />
      <StockBar />
      {!out ? <NeedsRun agent="technical" about={ABOUT} /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-4">
            <MetricCard label="Indicator trend" value={trendText} tone={trendTone === "neutral" ? undefined : trendTone}
                        note={out.artifacts.trend ? `Net ${out.artifacts.score >= 0 ? "+" : ""}${out.artifacts.score} across ${out.artifacts.signals} signals` : out.error} />
            <div className="grid grid-cols-2 gap-4 lg:col-span-3 lg:grid-cols-3">
              {["last_close", "rsi_14", "hist_vol_annualized"].map((k) => (
                <MetricCard key={k} label={TILES.find((t) => t.key === k).label} value={formatMetric(out.metrics[k])} note={out.metrics[k]?.value == null ? out.metrics[k]?.note : undefined} />
              ))}
            </div>
          </div>

          <MetricGrid items={TILES.filter((t) => ["sma_50", "sma_200", "macd", "ema_12", "ema_26"].includes(t.key))} metrics={out.metrics} cols="lg:grid-cols-5" />

          {cd && (
            <Card>
              <CardHeader title="Price, moving averages, RSI and MACD" subtitle={`Last ${cd.dates.length} sessions. Click a legend entry to show or hide an average (EMAs start hidden).`} />
              <div className="p-5"><TechnicalChart cd={cd} /></div>
            </Card>
          )}

          <Card>
            <CardHeader title="Indicator readings" subtitle="Each reading follows directly from the values shown." />
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-2 font-medium">Indicator</th><th className="px-5 py-2 font-medium">Value</th><th className="px-5 py-2 font-medium">Reading</th></tr></thead>
                <tbody>{readings(out.metrics).map(([name, value, reading]) => (
                  <tr key={name} className="border-b border-line last:border-0"><td className="px-5 py-2.5 font-medium">{name}</td><td className="num px-5 py-2.5">{value}</td><td className="px-5 py-2.5 text-muted">{reading}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </Card>

          <Findings findings={out.findings} />
          <Limitations items={out.limitations} error={out.error} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
