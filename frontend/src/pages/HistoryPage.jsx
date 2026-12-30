import { useEffect, useMemo, useState } from "react";
import { getAgentResults, listTasks } from "../api.js";
import { AGENTS, MARKETS, formatDateTime } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { Button, Card, Chip, Empty, ErrorNote, PageHeader, Pill, Skeleton } from "../components/ui.jsx";

const STATUS = {
  completed: ["gain", "Complete"], completed_with_gaps: ["warn", "Complete with gaps"], failed: ["loss", "Failed"],
  analyzed: ["gain", "Analyzed"], running: ["accent", "Running"], data_collected: ["neutral", "Data only"],
};
const DOT = { success: "bg-gain", partial: "bg-warn", failed: "bg-loss", unavailable: "bg-faint" };

function AgentDots({ statuses }) {
  return (
    <span className="flex items-center gap-1.5">
      {AGENTS.map((a) => {
        const s = statuses?.[a.id];
        return <span key={a.id} title={`${a.label}: ${s ?? "not run"}`} className={`h-2.5 w-2.5 rounded-full ${s ? DOT[s] ?? "bg-faint" : "border border-line bg-white"}`} />;
      })}
      <span className="sr-only">{AGENTS.map((a) => `${a.label} ${statuses?.[a.id] ?? "not run"}`).join(", ")}</span>
    </span>
  );
}

export default function HistoryPage() {
  const { openTask } = useResearch();
  const [tasks, setTasks] = useState(null);
  const [error, setError] = useState("");
  const [statuses, setStatuses] = useState({});
  const [query, setQuery] = useState("");
  const [market, setMarket] = useState("all");

  useEffect(() => {
    let cancelled = false;
    listTasks().then(async (list) => {
      if (cancelled) return;
      setTasks(list);
      // Fetch each task's agent statuses (newest 30) so the row can show what was completed.
      const entries = await Promise.all(list.slice(0, 30).map((t) =>
        getAgentResults(t.task_id).then((rs) => [t.task_id, Object.fromEntries(rs.map((r) => [r.agent_name, r.status]))]).catch(() => [t.task_id, null])));
      if (!cancelled) setStatuses(Object.fromEntries(entries));
    }).catch((e) => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, []);

  const shown = useMemo(() => (tasks ?? []).filter((t) =>
    (market === "all" || t.market === market) && t.ticker.toLowerCase().includes(query.trim().toLowerCase())), [tasks, query, market]);

  return (
    <div className="space-y-5">
      <PageHeader title="Research history" description="Search your previous research and reopen any of it with its stored results." />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5">
          <label className="sr-only" htmlFor="history-search">Search by ticker</label>
          <input id="history-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by ticker, e.g. RELIANCE"
                 className="min-w-[220px] flex-1 rounded-lg border border-line bg-canvas px-3 py-2 text-sm outline-none focus:border-accent" />
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Market filter">
            {[{ id: "all", label: "All markets" }, ...MARKETS].map((m) => <Chip key={m.id} active={market === m.id} onClick={() => setMarket(m.id)}>{m.label}</Chip>)}
          </div>
        </div>

        {error ? <div className="p-5"><ErrorNote>{error}</ErrorNote></div>
          : tasks === null ? <div className="space-y-3 p-5"><Skeleton className="h-12" /><Skeleton className="h-12" /><Skeleton className="h-12" /></div>
          : tasks.length === 0 ? <Empty icon="history" title="No research yet" text="Run research on any stock and it will be saved here with its sources and timestamps." />
          : shown.length === 0 ? <p className="px-5 py-10 text-center text-sm text-muted">No research matches “{query}”.</p>
          : (
            <>
              <p className="border-b border-line px-5 py-2 text-xs text-muted" aria-live="polite">{shown.length} of {tasks.length} reports</p>
              <ul className="divide-y divide-line">
                {shown.map((t) => (
                  <li key={t.task_id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3.5">
                    <div className="min-w-[140px] flex-1">
                      <p className="num text-sm font-semibold">{t.ticker}</p>
                      <p className="text-xs text-muted">{formatDateTime(t.created_at)}</p>
                    </div>
                    <div className="flex items-center gap-2"><Pill tone="neutral">{t.market}</Pill><Pill tone="neutral">{t.requested_period}</Pill>{STATUS[t.status] && <Pill tone={STATUS[t.status][0]}>{STATUS[t.status][1]}</Pill>}</div>
                    <AgentDots statuses={statuses[t.task_id]} />
                    <Button onClick={() => openTask(t)}>Open</Button>
                  </li>
                ))}
              </ul>
            </>
          )}
      </Card>
    </div>
  );
}
