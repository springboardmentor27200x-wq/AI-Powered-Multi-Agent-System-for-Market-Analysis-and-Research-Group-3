import { useMemo, useState } from "react";
import { formatDate, formatMetric, sentimentLabel } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import Icon from "../components/Icon.jsx";
import NeedsRun from "../components/NeedsRun.jsx";
import NoStock from "../components/NoStock.jsx";
import StockBar from "../components/StockBar.jsx";
import { Card, Chip, Disclaimer, Empty, Findings, Limitations, MetricCard, PageHeader, Pill, StatusPill } from "../components/ui.jsx";

const ABOUT = "Recent articles about the company, each with its source link and date, classified as positive, negative or neutral.";
const TONE = { positive: "gain", negative: "loss", neutral: "neutral" };
const EVENTS = ["earnings", "acquisition", "regulatory"];

function SentimentBar({ m }) {
  const parts = [["positive", m.positive_share?.value ?? 0, "bg-gain"], ["neutral", m.neutral_share?.value ?? 0, "bg-line"], ["negative", m.negative_share?.value ?? 0, "bg-loss"]];
  return (
    <Card className="p-5">
      <div className="flex h-3 overflow-hidden rounded-full bg-canvas" role="img" aria-label={parts.map(([n, v]) => `${n} ${(v * 100).toFixed(0)}%`).join(", ")}>
        {parts.map(([n, v, c]) => <div key={n} className={c} style={{ width: `${v * 100}%` }} />)}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
        {parts.map(([n, v, c]) => <span key={n} className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${c}`} />{n[0].toUpperCase() + n.slice(1)} <span className="num font-medium text-ink">{(v * 100).toFixed(0)}%</span></span>)}
      </div>
    </Card>
  );
}

export default function NewsPage() {
  const { selected, results } = useResearch();
  const [sentiment, setSentiment] = useState("all");
  const [event, setEvent] = useState("all");
  const out = results.news;
  const items = out?.artifacts?.items ?? [];
  const shown = useMemo(() => items.filter((i) => (sentiment === "all" || i.sentiment === sentiment) && (event === "all" || i.events?.includes(event))), [items, sentiment, event]);

  if (!selected) return <div className="space-y-5"><PageHeader title="News and sentiment" /><NoStock /></div>;
  const m = out?.metrics ?? {};
  const net = m.net_sentiment?.value;
  const sent = sentimentLabel(net, m.positive_share?.value, m.negative_share?.value);

  return (
    <div className="space-y-5">
      <PageHeader title="News and sentiment" description={ABOUT} actions={out && <StatusPill status={out.status} />} />
      <StockBar />
      {!out ? <NeedsRun agent="news" about={ABOUT} /> : (
        <>
          {out.status === "unavailable" && (
            <Card><Empty icon="news" title="News analysis is unavailable for this run" text={`${out.error ?? ""} Nothing has been inferred in its place.`} /></Card>
          )}
          {items.length > 0 && (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <MetricCard label="Articles" value={formatMetric(m.article_count)} note={`Last ${out.artifacts.window_days} days`} />
                <MetricCard label="Positive" value={formatMetric(m.positive_share)} tone="gain" />
                <MetricCard label="Negative" value={formatMetric(m.negative_share)} tone="loss" />
                <MetricCard label="Net sentiment" value={net == null ? "–" : `${net >= 0 ? "+" : ""}${net.toFixed(2)}`} note={sent.text} tone={sent.tone} />
              </div>
              <SentimentBar m={m} />

              <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
                {["all", "positive", "neutral", "negative"].map((s) => <Chip key={s} active={sentiment === s} onClick={() => setSentiment(s)}>{s === "all" ? "All sentiment" : s[0].toUpperCase() + s.slice(1)}</Chip>)}
                <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />
                {["all", ...EVENTS].map((e) => <Chip key={e} active={event === e} onClick={() => setEvent(e)}>{e === "all" ? "All events" : e[0].toUpperCase() + e.slice(1)}</Chip>)}
                <span className="ml-auto text-xs text-muted">{shown.length} of {items.length} articles</span>
              </div>

              {shown.length === 0 ? <Card><p className="px-5 py-8 text-center text-sm text-muted">No articles match these filters.</p></Card> : (
                <ul className="grid gap-4 md:grid-cols-2">
                  {shown.map((it) => (
                    <li key={it.url} className="flex flex-col rounded-xl border border-line bg-white p-5 shadow-card">
                      <div className="flex items-center justify-between gap-3 text-xs text-muted">
                        <span className="truncate font-medium">{it.source ?? "Unknown source"}</span><span className="shrink-0">{formatDate(it.published_at)}</span>
                      </div>
                      <h3 className="mt-2 line-clamp-3 text-[15px] font-semibold leading-snug">{it.title}</h3>
                      <div className="mt-3 flex flex-wrap items-center gap-1.5">
                        <Pill tone={TONE[it.sentiment] ?? "neutral"}>{it.sentiment}</Pill>
                        {it.events?.map((e) => <Pill key={e} tone="accent">{e}</Pill>)}
                      </div>
                      <a href={it.url} target="_blank" rel="noopener noreferrer" className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline">
                        Read article<Icon name="external" size={14} /><span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          <Findings findings={out.findings} />
          <Limitations items={out.limitations} error={out.status === "unavailable" ? null : out.error} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
