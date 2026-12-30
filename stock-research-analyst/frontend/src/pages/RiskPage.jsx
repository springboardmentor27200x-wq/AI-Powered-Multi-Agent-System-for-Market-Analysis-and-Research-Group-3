import { formatMetric, formatPercent } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { DrawdownChart } from "../components/charts.jsx";
import Icon from "../components/Icon.jsx";
import NeedsRun from "../components/NeedsRun.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Card, CardHeader, Disclaimer, Findings, Limitations, MetricCard, PageHeader, StatusPill } from "../components/ui.jsx";

const ABOUT = "Volatility, worst drawdown and loss estimates, plus any places where the other three views disagree or data is missing.";
const RANK = { info: 0, low: 1, medium: 2, high: 3 };
const TONE = { high: "loss", medium: "warn" };

/** Highest severity among the agent's findings that cite this metric. */
function toneFor(out, key) {
  const sev = (out.findings ?? []).filter((f) => f.evidence?.includes(key)).reduce((a, f) => (RANK[f.severity] > RANK[a] ? f.severity : a), "info");
  return TONE[sev];
}

export default function RiskPage() {
  const { selected, results, history } = useResearch();
  if (!selected) return <div className="space-y-5"><PageHeader title="Risk analysis" /><NoStock /></div>;
  const out = results.risk;
  const conflicts = out?.artifacts?.conflicts ?? [];
  const gaps = out?.artifacts?.missing_or_outdated ?? [];
  const scenarios = out?.artifacts?.scenarios ?? [];
  // Conflicts are also recorded as findings, and data gaps have their own card, so list each item once.
  const warnings = [...new Set([
    ...(out?.findings ?? [])
      .filter((f) => (f.severity === "high" || f.severity === "medium") && !f.statement.startsWith("Missing or outdated"))
      .map((f) => f.statement),
    ...conflicts,
  ])];
  const bars = history?.bars ?? [];

  return (
    <div className="space-y-5">
      <PageHeader title="Risk analysis" description={ABOUT} actions={out && <StatusPill status={out.status} />} />
      <StockBar />
      {!out ? <NeedsRun agent="risk" about={ABOUT} /> : (
        <>
          {warnings.length > 0 && (
            <div role="alert" className="flex items-start gap-3 rounded-xl border border-warn/30 bg-warn-soft px-5 py-4 text-sm text-warn">
              <Icon name="alert" className="mt-0.5 shrink-0" />
              <div>
                <p className="font-semibold">Warnings</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">
                  {warnings.map((t) => <li key={t}>{t}</li>)}
                </ul>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <MetricCard label="Volatility (annualised)" value={formatMetric(out.metrics.hist_vol_annualized)} tone={toneFor(out, "hist_vol_annualized")} note="Std dev of daily log returns" />
            <MetricCard label="Maximum drawdown" value={formatMetric(out.metrics.max_drawdown)} tone={toneFor(out, "max_drawdown")} note={out.metrics.max_drawdown?.note} />
            <MetricCard label="1-day VaR (95%)" value={formatMetric(out.metrics.var_95_1d)} note="Historical, loss as a fraction" />
            <MetricCard label="Data gaps" value={String(gaps.length)} tone={gaps.length ? "warn" : undefined} note={gaps.length ? "See the list below" : "None found"} />
          </div>

          {bars.length > 1 && (
            <Card>
              <CardHeader title="Drawdown from peak" subtitle="How far below its running high the price has been, calculated from the price data on the Stock research page." />
              <div className="p-5"><DrawdownChart bars={bars} /></div>
            </Card>
          )}

          <div className="grid gap-5 lg:grid-cols-2">
            {scenarios.length > 0 && (
              <Card>
                <CardHeader title="Illustrative scenarios" subtitle="21 trading days. Extrapolations of past moves, not forecasts." />
                <table className="w-full text-sm"><tbody>{scenarios.map((s) => (
                  <tr key={s.name} className="border-b border-line last:border-0">
                    <td className="px-5 py-3">{s.name}</td>
                    <td className={`num px-5 py-3 text-right font-medium ${s.return >= 0 ? "text-gain" : "text-loss"}`}>{formatPercent(s.return * 100)}</td>
                  </tr>
                ))}</tbody></table>
              </Card>
            )}
            <Card>
              <CardHeader title="Missing or outdated information" />
              {gaps.length === 0 ? <p className="px-5 py-4 text-sm text-muted">Every input was available and recent.</p>
                : <ul className="list-disc space-y-1.5 px-5 py-4 pl-9 text-sm">{gaps.map((g) => <li key={g}>{g}</li>)}</ul>}
            </Card>
          </div>

          <Findings findings={out.findings} />
          <Limitations items={out.limitations} error={out.error} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
