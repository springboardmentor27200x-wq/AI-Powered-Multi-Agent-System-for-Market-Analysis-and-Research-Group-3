import { useEffect, useState } from "react";
import { listTasks } from "../api.js";
import { AGENTS, QUICK_PICKS, formatDate, formatMetric, sentimentLabel } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import AgentProgress from "../components/AgentProgress.jsx";
import { PriceChart } from "../components/charts.jsx";
import Icon from "../components/Icon.jsx";
import MarketIndices from "../components/MarketIndices.jsx";
import DashboardPanels from "../components/DashboardPanels.jsx";
import StockBar from "../components/StockBar.jsx";
import { Button, Card, CardHeader, Disclaimer, MetricCard, PageHeader, Pill, Skeleton } from "../components/ui.jsx";
import { navigate } from "../lib/router.js";

const TREND = {
  upward: ["Upward", "gain"], downward: ["Downward", "loss"], mixed: ["Mixed", "warn"], insufficient_data: ["Not enough data", undefined],
};

function RecentResearch() {
  const { openTask } = useResearch();
  const [tasks, setTasks] = useState(null);
  useEffect(() => { listTasks().then((t) => setTasks(t.slice(0, 5))).catch(() => setTasks([])); }, []);
  return (
    <Card>
      <CardHeader title="Recent research" action={<Button variant="ghost" onClick={() => navigate("/history")}>View all</Button>} />
      {tasks === null ? <div className="space-y-2 p-5"><Skeleton className="h-9" /><Skeleton className="h-9" /></div>
        : tasks.length === 0 ? <p className="px-5 py-8 text-center text-sm text-muted">Your completed research will appear here.</p>
        : (
          <ul className="divide-y divide-line">
            {tasks.map((t) => (
              <li key={t.task_id}>
                <button type="button" onClick={() => openTask(t)} className="flex w-full items-center justify-between gap-3 px-5 py-3 text-left hover:bg-canvas">
                  <span className="num text-sm font-semibold">{t.ticker}</span>
                  <span className="text-xs text-muted">{t.market} · {t.requested_period} · {formatDate(t.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
    </Card>
  );
}

function Welcome() {
  const { market, selectStock } = useResearch();
  return (
    <div className="space-y-5">
      <PageHeader title="Overview" description="Search for a listed company, run the research agents, then read the technical, fundamental, news and risk views." />
      <MarketIndices />
      <Card className="p-6">
        <h2 className="text-lg font-semibold">Start with a stock</h2>
        <p className="mt-1 text-sm text-muted">Pick one to open its price chart, or search in the bar above.</p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {QUICK_PICKS[market].map((p) => (
            <button key={p.symbol} type="button" onClick={() => selectStock(p)}
                    className="flex items-center justify-between rounded-xl border border-line px-4 py-3 text-left hover:border-accent">
              <span><span className="num block text-sm font-semibold">{p.symbol.replace(/\.(NS|BO)$/, "")}</span><span className="text-xs text-muted">{p.name}</span></span>
              <Icon name="trend" size={16} className="text-faint" />
            </button>
          ))}
        </div>
      </Card>
      <DashboardPanels />
      <RecentResearch />
    </div>
  );
}

export default function OverviewPage() {
  const r = useResearch();
  if (!r.selected) return <Welcome />;
  const { results, history, hasResults } = r;
  const tech = results.technical, fund = results.fundamental, news = results.news, risk = results.risk;
  const trend = TREND[tech?.artifacts?.trend] ?? [];
  const sent = sentimentLabel(news?.metrics?.net_sentiment?.value, news?.metrics?.positive_share?.value, news?.metrics?.negative_share?.value);
  const conflicts = r.report ? r.report.conflicts.map((c) => c.statement) : risk?.artifacts?.conflicts ?? [];
  const findings = AGENTS.flatMap((a) => (results[a.id]?.findings ?? []).slice(0, 3).map((f) => ({ ...f, agent: a.label })));
  const limitations = [...new Set(Object.values(results).flatMap((o) => o.limitations ?? []))].slice(0, 6);
  const dd = risk?.metrics?.max_drawdown;

  return (
    <div className="space-y-5">
      <PageHeader title="Overview" description="Where this company stands across the four research views." />
      <StockBar />
      <AgentProgress />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <MetricCard label="Indicator trend" value={trend[0] ?? "–"} tone={trend[1]} note={tech ? `${tech.artifacts.signals} signals as of ${tech.artifacts.last_price_date}` : "Run research"} />
        <MetricCard label="P/E ratio" value={formatMetric(fund?.metrics?.pe)} note={fund ? (fund.metrics.pe?.value == null ? fund.metrics.pe?.note : `FY${fund.artifacts.latest_fiscal_year} earnings`) : "Run research"} />
        <MetricCard label="News sentiment" value={sent.text} tone={sent.tone} note={news ? `${news.metrics.article_count?.value ?? 0} articles` : "Run research"} />
        <MetricCard label="Max drawdown" value={formatMetric(dd)} tone={dd?.value != null && dd.value < -0.2 ? "loss" : undefined} note={risk ? "Over the analysis period" : "Run research"} />
      </div>

      {conflicts.length > 0 && (
        <div role="note" className="flex items-start gap-3 rounded-xl border border-warn/30 bg-warn-soft px-5 py-4 text-sm text-warn">
          <Icon name="alert" className="mt-0.5 shrink-0" />
          <div><p className="font-semibold">The agents disagree</p><ul className="mt-1 list-disc space-y-0.5 pl-5">{conflicts.map((c) => <li key={c}>{c}</li>)}</ul></div>
        </div>
      )}

      {hasResults && (
        <div className="grid gap-5 lg:grid-cols-5">
          <Card className="lg:col-span-3">
            <CardHeader title="Key findings" subtitle="The first few from each agent. Open each analysis page for the full list." />
            <ul className="divide-y divide-line">
              {findings.map((f, i) => (
                <li key={i} className="flex items-start gap-3 px-5 py-3 text-sm">
                  <Pill tone="accent" className="mt-0.5 shrink-0">{f.agent}</Pill><span>{f.statement}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader title="Limitations" />
            <ul className="list-disc space-y-1.5 px-5 py-4 pl-9 text-sm text-muted">
              {limitations.length ? limitations.map((l) => <li key={l}>{l}</li>) : <li>None recorded.</li>}
            </ul>
          </Card>
        </div>
      )}

      {history?.bars?.length > 0 && (
        <Card>
          <CardHeader title="Price" subtitle={`${r.period} of ${r.interval === "1d" ? "daily" : r.interval === "1wk" ? "weekly" : "monthly"} prices`}
                      action={<Button variant="ghost" onClick={() => navigate("/research")}>Open chart</Button>} />
          <div className="p-5"><PriceChart bars={history.bars} interval={history.interval} volume={false} height={300} currency={history.currency} /></div>
        </Card>
      )}
      <DashboardPanels />
      <Disclaimer />
    </div>
  );
}
