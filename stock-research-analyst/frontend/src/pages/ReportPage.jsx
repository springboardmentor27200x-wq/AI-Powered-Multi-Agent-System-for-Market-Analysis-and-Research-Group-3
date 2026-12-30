import { downloadReport } from "../api.js";
import { formatDateTime } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { DrawdownChart, FinancialsChart, PriceChart } from "../components/charts.jsx";
import FindingExplanation from "../components/FindingExplanation.jsx";
import Icon from "../components/Icon.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Button, Card, CardHeader, Disclaimer, Empty, Limitations, PageHeader, Pill, Skeleton, SourceList, StatusPill } from "../components/ui.jsx";

const ABOUT = "One consolidated report: the four analyses, where they disagree, every source with its timestamp, and what could not be checked.";
const KIND_TONE = { reported: "neutral", calculated: "accent" };
const SENTIMENT = { positive: "gain", negative: "loss", neutral: "neutral" };

function Summary({ s }) {
  const ai = s.generated_by === "llm";
  return (
    <Card>
      <CardHeader title="Executive summary" action={<Pill tone={ai ? "accent" : "neutral"}>{ai ? "AI-written, checked against the data" : "Rule-based summary"}</Pill>} />
      <div className="px-5 py-4">
        <p className="text-[15px] leading-relaxed">{s.text}</p>
        <p className="mt-3 text-xs text-faint">Interpretation, not a recommendation.{s.rejected_reason ? ` An AI-written summary was not used because ${s.rejected_reason}.` : ""}</p>
      </div>
    </Card>
  );
}

function Section({ s }) {
  return (
    <Card>
      <CardHeader title={s.title} action={s.planned ? <StatusPill status={s.status === "not_run" ? "unavailable" : s.status} /> : <Pill tone="neutral">Not in the plan</Pill>} />
      {!s.planned ? <p className="px-5 py-4 text-sm text-muted">Your research focus narrowed the plan, so this analysis was not run.</p> : (
        <>
          {s.error && <p className="px-5 pt-4 text-sm text-loss">{s.error}</p>}
          {s.metrics.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-2 font-medium">Metric</th><th className="px-5 py-2 font-medium">Value</th><th className="px-5 py-2 font-medium">Type</th></tr></thead>
                <tbody>{s.metrics.map((m) => (
                  <tr key={m.name} className="border-b border-line last:border-0">
                    <td className="px-5 py-2.5">{m.label}{m.note && <span className="block text-xs text-faint">{m.note}</span>}</td>
                    <td className="num px-5 py-2.5 font-medium">{m.value}</td>
                    <td className="px-5 py-2.5"><Pill tone={KIND_TONE[m.kind] ?? "neutral"}>{m.kind}</Pill></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          {s.items?.length > 0 && (
            <ul className="divide-y divide-line border-t border-line">
              {s.items.map((i, n) => (
                <li key={n} className="px-5 py-3 text-sm">
                  <span className="mr-2"><Pill tone={KIND_TONE[i.kind] ?? "neutral"}>{i.kind}</Pill></span>{i.text}
                  <FindingExplanation text={i.text} />
                </li>
              ))}
            </ul>
          )}
          {s.articles.length > 0 && (
            <ul className="divide-y divide-line border-t border-line">
              {s.articles.map((a) => (
                <li key={a.url} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5 text-sm">
                  <a href={a.url} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 font-medium text-accent hover:underline">{a.title}</a>
                  <Pill tone={SENTIMENT[a.sentiment] ?? "neutral"}>{a.sentiment}</Pill>
                  <span className="text-xs text-faint">{a.source ? `${a.source} · ` : ""}{formatDateTime(a.published_at).split(",").slice(0, 2).join(",")}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  );
}

export default function ReportPage() {
  const { selected, report, taskId, running, runAnalysis, history, loading, results } = useResearch();
  if (!selected) return <div className="space-y-5"><PageHeader title="Research report" /><NoStock /></div>;

  const ready = !!history?.bars?.length && !loading;
  return (
    <div className="space-y-5">
      <PageHeader title="Research report" description={ABOUT}
                  actions={report && (
                    <div className="no-print flex gap-2">
                      <Button onClick={() => downloadReport(taskId, `${selected.symbol}-research-report.md`)}><Icon name="download" size={16} />Markdown</Button>
                      <Button onClick={() => window.print()}><Icon name="print" size={16} />PDF</Button>
                    </div>)} />
      <StockBar />
      {!report ? (
        running ? <Card className="p-5" role="status"><p className="mb-4 text-sm text-muted">The report is written after all analyses finish.</p><Skeleton className="h-64" /></Card>
          : <Card><Empty icon="file" title="No report yet" text="Run the research and the supervisor will combine the four analyses into one report."
                         action={<Button variant="primary" onClick={runAnalysis} disabled={!ready}><Icon name="play" size={16} />Run research</Button>} /></Card>
      ) : (
        <>
          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div><h2 className="text-lg font-semibold">{report.title}</h2><p className="mt-0.5 text-sm text-muted">Generated {formatDateTime(report.generated_at)} · Plan: {report.plan.agents.join(", ")}</p></div>
              <div className="flex items-center gap-2">
                <Pill tone={report.completeness.score === 1 ? "gain" : "warn"}>{report.completeness.completed} of {report.completeness.planned} analyses complete</Pill>
              </div>
            </div>
            {report.question && <p className="mt-2 text-sm text-muted">Research focus: “{report.question}”</p>}
          </Card>

          <Summary s={report.executive_summary} />

          {report.conflicts.length > 0 && (
            <div role="note" className="flex items-start gap-3 rounded-xl border border-warn/30 bg-warn-soft px-5 py-4 text-sm text-warn">
              <Icon name="alert" className="mt-0.5 shrink-0" />
              <div><p className="font-semibold">Conflicting findings</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">{report.conflicts.map((c) => <li key={c.id}>{c.statement} <span className="opacity-75">({c.agents.join(" vs ")})</span></li>)}</ul></div>
            </div>
          )}

          <Card>
            <CardHeader title="Company overview" />
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4 text-sm md:grid-cols-4">
              {report.overview.map((o) => <div key={o.label}><dt className="text-xs text-faint">{o.label}</dt><dd className="font-medium">{o.value}</dd></div>)}
            </dl>
          </Card>

          {(history?.bars?.length > 1 || results.fundamental?.artifacts?.history?.length > 0) && (
            <Card>
              <CardHeader title="Charts" subtitle="The price history and financials behind this report. They are included when you save the page as a PDF." />
              <div className="space-y-6 p-5">
                {history?.bars?.length > 1 && (
                  <>
                    <div><p className="mb-2 text-sm font-medium">Price</p><PriceChart bars={history.bars} interval={history.interval} volume={false} smaWindows={[50]} height={300} currency={history.currency} /></div>
                    <div><p className="mb-2 text-sm font-medium">Drawdown from peak</p><DrawdownChart bars={history.bars} height={220} /></div>
                  </>
                )}
                {results.fundamental?.artifacts?.history?.length > 0 && (
                  <div><p className="mb-2 text-sm font-medium">Revenue and net income</p><FinancialsChart history={results.fundamental.artifacts.history} currency={results.fundamental.artifacts.currency} height={240} /></div>
                )}
              </div>
            </Card>
          )}

          {report.sections.map((s) => <Section key={s.id} s={s} />)}

          {report.gaps.length > 0 && (
            <Card>
              <CardHeader title="Missing or outdated information" />
              <ul className="list-disc space-y-1.5 px-5 py-4 pl-9 text-sm">{report.gaps.map((g) => <li key={g}>{g}</li>)}</ul>
            </Card>
          )}
          <SourceList sources={report.sources.map((s) => ({ ...s, title: s.title }))} />
          <Limitations items={report.limitations} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
