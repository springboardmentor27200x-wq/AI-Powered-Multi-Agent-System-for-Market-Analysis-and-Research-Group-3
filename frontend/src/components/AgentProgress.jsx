import { AGENTS } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import Icon from "./Icon.jsx";
import { Card, CardHeader, Pill, StatusPill } from "./ui.jsx";

const PLAN_SOURCE = { llm: "chosen by the AI planner", keywords: "from keywords in your question", default: "default plan" };
const EVENT_DOT = { retry: "bg-warn", error: "bg-loss", guard: "bg-warn", validation: "bg-warn", conflicts: "bg-accent", report: "bg-gain", finish: "bg-gain" };

function Step({ agent, index, last, info, maxAttempts, result }) {
  const state = info?.state ?? "idle";
  const attempts = info?.attempts ?? 0;
  const tone = state === "running" ? "border-accent bg-accent-soft text-accent"
    : state === "retrying" ? "border-warn bg-warn-soft text-warn"
    : state === "done" ? "border-gain bg-gain-soft text-gain" : "border-line bg-white text-faint";
  return (
    <li className="relative flex flex-1 items-start gap-3 sm:flex-col sm:gap-2">
      <div className="flex items-center sm:w-full">
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border text-sm font-semibold ${tone}`}>
          {state === "running" ? <Icon name="refresh" size={16} className="animate-spin" />
            : state === "retrying" ? <Icon name="alert" size={16} />
            : state === "done" ? <Icon name="check" size={16} />
            : state === "skipped" ? "–" : index + 1}
        </span>
        {!last && <span aria-hidden="true" className={`ml-2 hidden h-px flex-1 sm:block ${state === "done" ? "bg-gain/40" : "bg-line"}`} />}
      </div>
      <div className="min-w-0 pr-2">
        <p className="text-sm font-medium">{agent.long}</p>
        <div className="mt-1 text-xs text-muted">
          {state === "done" && (
            <span className="flex flex-wrap items-center gap-2">
              <StatusPill status={info.status ?? result?.status} />
              {info.ms ? <span className="num">{(info.ms / 1000).toFixed(1)}s</span> : null}
              {attempts > 1 ? <span>{attempts} attempts</span> : null}
            </span>
          )}
          {state === "running" && (attempts > 1 ? `Running, attempt ${attempts} of ${maxAttempts}` : "Running…")}
          {state === "retrying" && <span className="text-warn">Retrying: {info.error}</span>}
          {state === "waiting" && "Waiting"}
          {state === "skipped" && "Not in the plan"}
          {state === "idle" && "Not run"}
        </div>
        {state === "done" && info.status !== "success" && info.error && <p className="mt-1 text-xs text-loss">{info.error}</p>}
      </div>
    </li>
  );
}

function Activity({ workflow }) {
  const events = workflow?.events ?? [];
  if (!events.length) return null;
  return (
    <details className="border-t border-line px-5 py-3 text-sm" open={workflow.state === "running"}>
      <summary className="cursor-pointer select-none font-medium">Supervisor activity <span className="font-normal text-muted">({events.length} events)</span></summary>
      {workflow.plan?.length > 0 && (
        <p className="mt-3 text-muted">
          <span className="font-medium text-ink">Plan:</span> {workflow.plan.join(" → ")}
          {workflow.plan_source && <span> ({PLAN_SOURCE[workflow.plan_source] ?? workflow.plan_source})</span>}
          {workflow.question && <span>. Focus: “{workflow.question}”</span>}
        </p>
      )}
      <ol className="mt-3 max-h-56 space-y-1.5 overflow-y-auto pr-2">
        {events.map((e, i) => (
          <li key={i} className="flex items-start gap-2.5">
            <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${EVENT_DOT[e.kind] ?? "bg-line"}`} />
            <span className="num shrink-0 text-xs text-faint">{new Date(e.ts).toLocaleTimeString()}</span>
            <span>{e.message}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}

/** Live progress of the supervisor's workflow, one card per agent. */
export default function AgentProgress() {
  const { progress, results, workflow, running, capabilities } = useResearch();
  const planned = AGENTS.filter((a) => progress[a.id]?.state !== "skipped");
  const finished = planned.filter((a) => progress[a.id]?.state === "done").length;
  const maxAttempts = 1 + (capabilities.max_retries ?? 2);
  const subtitle = workflow?.state === "completed_with_gaps" ? "Finished, but some analyses are incomplete."
    : workflow?.state === "failed" ? "The research could not be completed."
    : running ? "The supervisor runs each agent, checks its output and retries transient failures." : "Technical, fundamental, news and risk analysis.";
  return (
    <Card>
      <CardHeader title="Research agents" subtitle={subtitle}
                  action={<span className="flex items-center gap-2 text-sm text-muted">
                    {workflow?.llm?.enabled && <Pill tone="accent">AI-assisted</Pill>}
                    <span className="num">{finished} of {planned.length} finished</span></span>} />
      <div className="px-5 pt-4" aria-hidden="true">
        <div className="h-1.5 overflow-hidden rounded-full bg-canvas"><div className="h-full rounded-full bg-accent transition-all" style={{ width: `${planned.length ? (finished / planned.length) * 100 : 0}%` }} /></div>
      </div>
      <ol className="flex flex-col gap-5 p-5 sm:flex-row sm:gap-3" aria-live="polite">
        {AGENTS.map((a, i) => <Step key={a.id} agent={a} index={i} last={i === AGENTS.length - 1} info={progress[a.id]} maxAttempts={maxAttempts} result={results[a.id]} />)}
      </ol>
      <Activity workflow={workflow} />
    </Card>
  );
}
