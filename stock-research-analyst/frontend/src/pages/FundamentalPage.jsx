import { METRIC_LABELS, formatCompact, formatMetric } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { FinancialsChart } from "../components/charts.jsx";
import NeedsRun from "../components/NeedsRun.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Card, CardHeader, Disclaimer, Findings, Limitations, MetricGrid, PageHeader, SourceList, StatusPill } from "../components/ui.jsx";

const ABOUT = "Revenue, profit margins, growth, debt and valuation ratios from the company's annual statements, with optional peer medians.";
const GROUPS = [
  { title: "Profitability", keys: ["revenue", "net_income", "net_margin", "operating_margin", "roe"] },
  { title: "Growth", keys: ["revenue_growth_yoy", "net_income_growth_yoy", "revenue_cagr"] },
  { title: "Leverage and liquidity", keys: ["debt_to_equity", "current_ratio", "interest_coverage"] },
  { title: "Valuation", keys: ["eps", "pe", "pb"] },
];
const PEER_ROWS = ["pe", "pb", "roe", "net_margin", "debt_to_equity"];
const pct = (v) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);

export default function FundamentalPage() {
  const { selected, results } = useResearch();
  if (!selected) return <div className="space-y-5"><PageHeader title="Fundamental analysis" /><NoStock /></div>;
  const out = results.fundamental;
  const currency = out?.artifacts?.currency;
  const history = out?.artifacts?.history ?? [];
  const peerRows = out ? PEER_ROWS.filter((k) => out.metrics?.[`peer_median_${k}`]) : [];
  const hasMetrics = out && Object.keys(out.metrics ?? {}).length > 0;

  return (
    <div className="space-y-5">
      <PageHeader title="Fundamental analysis" description={ABOUT} actions={out && <StatusPill status={out.status} />} />
      <StockBar />
      {!out ? <NeedsRun agent="fundamental" about={ABOUT} /> : (
        <>
          {out.artifacts?.financial_company && (
            <div role="note" className="rounded-xl border border-accent/30 bg-accent-soft px-5 py-3 text-sm text-ink">
              <span className="font-semibold">Financial company.</span> Banks and insurers do not report operating income or a current balance
              sheet, so current ratio, interest coverage, debt to equity and (usually) operating margin are shown as N/A rather than missing.
              Bank-specific measures such as net interest margin, capital adequacy and non-performing assets are not included.
            </div>
          )}
          {!hasMetrics && (
            <Card><p className="px-5 py-6 text-sm text-muted">Financial statements were not available for this company, so no ratios were calculated and nothing was estimated.</p></Card>
          )}
          {hasMetrics && (
            <p className="text-sm text-muted">Latest fiscal year FY{out.artifacts.latest_fiscal_year}{currency ? `, statements in ${currency}` : ""}. Reported figures come from the company's filings via the data provider; ratios are calculated here.</p>
          )}
          {hasMetrics && GROUPS.map((g) => (
            <section key={g.title} aria-label={g.title} className="space-y-3">
              <h2 className="text-sm font-semibold">{g.title}</h2>
              <MetricGrid items={g.keys.map((key) => ({ key }))} metrics={out.metrics} currency={currency} labels={METRIC_LABELS} />
            </section>
          ))}

          {history.length > 0 && (
            <div className="grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Revenue and net income" subtitle="Annual figures" />
                <div className="p-5"><FinancialsChart history={history} currency={currency} /></div>
              </Card>
              <Card>
                <CardHeader title="Historical comparison" />
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead><tr className="border-b border-line text-left text-xs text-muted">
                      <th className="px-5 py-2 font-medium">Year</th><th className="px-3 py-2 text-right font-medium">Revenue</th><th className="px-3 py-2 text-right font-medium">Net income</th><th className="px-3 py-2 text-right font-medium">Margin</th><th className="px-5 py-2 text-right font-medium">Growth</th>
                    </tr></thead>
                    <tbody>{[...history].reverse().map((h) => (
                      <tr key={h.fiscal_year} className="border-b border-line last:border-0">
                        <td className="num px-5 py-2.5 font-medium">FY{h.fiscal_year}</td>
                        <td className="num px-3 py-2.5 text-right">{h.revenue == null ? "–" : formatCompact(h.revenue)}</td>
                        <td className="num px-3 py-2.5 text-right">{h.net_income == null ? "–" : formatCompact(h.net_income)}</td>
                        <td className="num px-3 py-2.5 text-right">{pct(h.net_margin)}</td>
                        <td className="num px-5 py-2.5 text-right">{pct(h.revenue_growth_yoy)}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}

          {peerRows.length > 0 && (
            <Card>
              <CardHeader title="Peer comparison" subtitle="This company against the median of the peers you entered." />
              <table className="w-full text-sm">
                <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-2 font-medium">Metric</th><th className="px-5 py-2 text-right font-medium">Company</th><th className="px-5 py-2 text-right font-medium">Peer median</th></tr></thead>
                <tbody>{peerRows.map((k) => (
                  <tr key={k} className="border-b border-line last:border-0">
                    <td className="px-5 py-2.5 font-medium">{METRIC_LABELS[k] ?? k}</td>
                    <td className="num px-5 py-2.5 text-right">{formatMetric(out.metrics[k], currency)}</td>
                    <td className="num px-5 py-2.5 text-right">{formatMetric(out.metrics[`peer_median_${k}`], currency)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </Card>
          )}

          <Findings findings={out.findings} />
          <SourceList sources={out.sources} />
          <Limitations items={out.limitations} error={out.error} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
