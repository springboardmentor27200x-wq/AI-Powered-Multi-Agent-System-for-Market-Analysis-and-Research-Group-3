import { formatDateTime } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";

const CHECK = {
  numbers_match: ["text-gain", "The figures match the cited metrics. Small whole numbers and years are not checked."],
  numbers_unmatched: ["text-warn", "Some figures could not be matched to the cited metrics. Verify before relying on them."],
  not_checked: ["text-muted", "Metrics are cited, but there is no figure to check."],
  no_evidence: ["text-warn", "Missing evidence: no supporting metric was recorded for this finding."],
  missing_metric: ["text-warn", "Missing evidence: a cited metric has no value in this report."],
};

/** "Why this finding?" panel. Shows nothing until the saved report contains the same finding. */
export default function FindingExplanation({ text }) {
  const { report } = useResearch();
  const why = report?.sections?.flatMap((s) => s.items).find((i) => i.text === text)?.explanation;
  if (!why) return null;
  const [tone, message] = CHECK[why.check];
  return (
    <details className="mt-1.5 text-xs">
      <summary className="cursor-pointer font-medium text-accent">Why this finding?</summary>
      <div className="mt-2 space-y-2 rounded-lg border border-line bg-canvas p-3">
        <p>{why.basis}</p>
        <p className={tone}>{message}</p>
        {why.metrics.map((m) => (
          <div key={m.name}>
            <p className="flex justify-between gap-3 font-semibold"><span>{m.label}</span><span className="num">{m.value}</span></p>
            {m.formula && <p className="text-muted">How it is calculated: {m.formula}</p>}
            {m.note && <p className="text-muted">{m.note}</p>}
          </div>
        ))}
        {why.missing.length > 0 && <p className="text-muted">Not available: {why.missing.join(", ")}</p>}
        {why.conflicts.map((c) => <p key={c} className="text-warn">Conflict involving this analysis: {c}</p>)}
        <div>
          <p className="font-semibold">Sources for this section</p>
          {why.sources.length === 0 ? <p className="text-muted">None recorded.</p> : why.sources.map((s, i) => (
            <p key={i} className="text-muted">
              {s.url ? <a className="text-accent hover:underline" href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a> : s.title}
              {s.retrieved_at && `, retrieved ${formatDateTime(s.retrieved_at)}`}
            </p>
          ))}
        </div>
        {why.generated_at && <p className="text-muted">Report generated {formatDateTime(why.generated_at)}</p>}
      </div>
    </details>
  );
}
