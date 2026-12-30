import { useEffect, useState } from "react";
import { getCalculationsCheck, getEvaluationSummary } from "../api.js";
import Icon from "../components/Icon.jsx";
import { Button, Card, CardHeader, Empty, ErrorNote, MetricCard, PageHeader, Pill, Skeleton } from "../components/ui.jsx";

const pct = (v) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);
const ms = (v) => (v == null ? "–" : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);
const usd = (v) => (v == null ? "n/a" : `$${v.toFixed(4)}`);
const AGENT_LABEL = { technical: "Technical", fundamental: "Fundamental", news: "News", risk: "Risk" };

function SelfTest() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);

  const run = () => { setData(null); setError(""); getCalculationsCheck().then(setData).catch((e) => setError(e.message)); };
  useEffect(run, []);

  return (
    <Card>
      <CardHeader title="Calculation accuracy" subtitle="Every indicator and ratio, computed by the real code and checked against a second, independently written implementation on a fixed dataset."
                  action={<Button onClick={run}><Icon name="refresh" size={15} />Run again</Button>} />
      <div className="p-5">
        {error && <ErrorNote>{error}</ErrorNote>}
        {!data && !error && <Skeleton className="h-24" />}
        {data && (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-3">
              <Pill tone={data.summary.pass_rate === 1 ? "gain" : "loss"}>{data.summary.passed} of {data.summary.total} checks passed</Pill>
              <button type="button" onClick={() => setOpen((o) => !o)} className="text-sm font-medium text-accent hover:underline">
                {open ? "Hide details" : "Show details"}
              </button>
            </div>
            {open && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="border-b border-line text-left text-xs text-muted">
                    <th className="py-2 pr-4 font-medium">Check</th><th className="py-2 pr-4 text-right font-medium">Computed</th>
                    <th className="py-2 pr-4 text-right font-medium">Reference</th><th className="py-2 pr-4 text-right font-medium">Deviation</th><th className="py-2 text-right font-medium">Result</th>
                  </tr></thead>
                  <tbody>{data.checks.map((c) => (
                    <tr key={c.name} className="border-b border-line last:border-0">
                      <td className="num py-2 pr-4">{c.name}</td>
                      <td className="num py-2 pr-4 text-right">{c.actual?.toFixed(6)}</td>
                      <td className="num py-2 pr-4 text-right">{c.expected?.toFixed(6)}</td>
                      <td className="num py-2 pr-4 text-right">{c.deviation?.toExponential(2)}</td>
                      <td className="py-2 text-right"><Pill tone={c.passed ? "gain" : "loss"}>{c.passed ? "Pass" : "Fail"}</Pill></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}

function AgentCompletion({ data }) {
  const rows = Object.entries(data.per_agent);
  return (
    <Card>
      <CardHeader title="Agent completion rate" subtitle="Share of agent runs that finished with success or partial data, rather than failing or being unavailable." />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-line text-left text-xs text-muted">
            <th className="px-5 py-2 font-medium">Agent</th><th className="px-3 py-2 text-right font-medium">Runs</th>
            <th className="px-3 py-2 text-right font-medium">Success</th><th className="px-3 py-2 text-right font-medium">Partial</th>
            <th className="px-3 py-2 text-right font-medium">Failed</th><th className="px-3 py-2 text-right font-medium">Unavailable</th>
            <th className="px-5 py-2 text-right font-medium">Completion</th>
          </tr></thead>
          <tbody>{rows.map(([name, a]) => (
            <tr key={name} className="border-b border-line last:border-0">
              <td className="px-5 py-2.5 font-medium">{AGENT_LABEL[name] ?? name}</td>
              <td className="num px-3 py-2.5 text-right">{a.planned}</td>
              <td className="num px-3 py-2.5 text-right">{a.success}</td>
              <td className="num px-3 py-2.5 text-right">{a.partial}</td>
              <td className="num px-3 py-2.5 text-right">{a.failed}</td>
              <td className="num px-3 py-2.5 text-right">{a.unavailable}</td>
              <td className="num px-5 py-2.5 text-right font-semibold">{pct(a.completion_rate)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </Card>
  );
}

export default function EvaluationPage() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");

  const run = () => { setSummary(null); setError(""); getEvaluationSummary().then(setSummary).catch((e) => setError(e.message)); };
  useEffect(run, []);

  const empty = summary && summary.scope.tasks_considered === 0;

  return (
    <div className="space-y-5">
      <PageHeader title="Evaluation" description="How well the system is actually performing: calculation accuracy, citation quality, agent reliability, response time and cost." />
      <SelfTest />

      {error && <ErrorNote>{error}</ErrorNote>}
      {!summary && !error && <Card className="p-5"><Skeleton className="h-40" /></Card>}
      {empty && (
        <Card><Empty icon="gauge" title="No supervised research yet" text="Run research on a stock (Overview → Run research) and these metrics will fill in from that run." /></Card>
      )}

      {summary && !empty && (
        <>
          <p className="text-sm text-muted">{summary.scope.note} Based on the {summary.scope.tasks_considered} most recent task(s) ({summary.scope.window}).</p>

          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <MetricCard label="Agent completion rate" value={pct(summary.agent_completion.overall_completion_rate)} note={`${summary.agent_completion.total_agent_runs} agent runs`} />
            <MetricCard label="Error recovery rate" value={summary.error_recovery.recovery_rate != null ? pct(summary.error_recovery.recovery_rate) : "No retries yet"}
                       note={`${summary.error_recovery.agent_runs_that_needed_a_retry} run(s) needed a retry`} />
            <MetricCard label="Avg. response time" value={ms(summary.response_time_ms.avg_ms)} note={summary.response_time_ms.samples ? `p95 ${ms(summary.response_time_ms.p95_ms)}` : "No data yet"} />
            <MetricCard label="Report completeness" value={pct(summary.report_quality.avg_completeness_score)} note={`${summary.report_quality.reports_evaluated} report(s)`} />
          </div>

          <Card>
            <CardHeader title="Quality scores" subtitle="Completeness, then citation links, cited metrics and matching numbers. A dash means nothing to measure." />
            <div className="space-y-3 p-5">
              {[["Report completeness", "avg_completeness_score"], ["News citation coverage", "avg_news_citation_coverage"],
                ["Finding evidence coverage", "avg_finding_evidence_coverage"], ["Numerical correctness", "avg_finding_evidence_correctness"]].map(([label, key]) => {
                const v = summary.report_quality[key];
                return (
                  <div key={key} className="text-sm">
                    <div className="mb-1 flex justify-between"><span>{label}</span><b className="num">{pct(v)}</b></div>
                    <div className="h-2 rounded bg-canvas"><div className="h-2 rounded bg-navy" style={{ width: `${(v ?? 0) * 100}%` }} /></div>
                  </div>
                );
              })}
            </div>
          </Card>

          <AgentCompletion data={summary.agent_completion} />

          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader title="Citation quality" subtitle="How well claims in the report are backed by a real, matching source or metric." />
              <dl className="grid grid-cols-2 gap-4 p-5 text-sm">
                <div><dt className="text-xs text-muted">News articles with a link and date</dt><dd className="num text-lg font-semibold">{pct(summary.report_quality.avg_news_citation_coverage)}</dd></div>
                <div><dt className="text-xs text-muted">Calculated findings with a cited metric</dt><dd className="num text-lg font-semibold">{pct(summary.report_quality.avg_finding_evidence_coverage)}</dd></div>
                <div className="col-span-2"><dt className="text-xs text-muted">Those findings whose numbers match the metric they cite</dt><dd className="num text-lg font-semibold">{pct(summary.report_quality.avg_finding_evidence_correctness)}</dd></div>
              </dl>
            </Card>
            <Card>
              <CardHeader title="Operational cost" subtitle="Estimated from LLM token usage, if a price per million tokens is configured on the server." />
              <dl className="grid grid-cols-2 gap-4 p-5 text-sm">
                <div><dt className="text-xs text-muted">Tasks that used an LLM</dt><dd className="num text-lg font-semibold">{summary.cost.tasks_with_llm_calls}</dd></div>
                <div><dt className="text-xs text-muted">Tokens (in / out)</dt><dd className="num text-lg font-semibold">{summary.cost.total_input_tokens} / {summary.cost.total_output_tokens}</dd></div>
                <div><dt className="text-xs text-muted">Estimated cost per report</dt><dd className="num text-lg font-semibold">{usd(summary.cost.estimated_usd_per_task)}</dd></div>
                <div><dt className="text-xs text-muted">Estimated total</dt><dd className="num text-lg font-semibold">{usd(summary.cost.estimated_total_usd)}</dd></div>
              </dl>
              {summary.cost.note && <p className="border-t border-line px-5 py-3 text-xs text-muted">{summary.cost.note}</p>}
            </Card>
          </div>

          <Card>
            <CardHeader title="Workflow reliability" />
            <div className="grid grid-cols-2 gap-4 p-5 md:grid-cols-4">
              {[["Completed", summary.workflow_reliability.completed, "gain"], ["Completed with gaps", summary.workflow_reliability.completed_with_gaps, "warn"],
                ["Failed", summary.workflow_reliability.failed, "loss"], ["Failure rate", pct(summary.workflow_reliability.failure_rate), undefined]]
                .map(([label, value, tone]) => <MetricCard key={label} label={label} value={String(value)} tone={parseFloat(value) > 0 ? tone : undefined} />)}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
