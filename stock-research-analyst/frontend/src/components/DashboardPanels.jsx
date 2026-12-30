import { useEffect, useState } from "react";
import { getEvaluationSummary, listSaved } from "../api.js";
import { formatDate } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { Card, CardHeader } from "./ui.jsx";
import { Quote, useQuotes } from "./Quotes.jsx";

const Note = ({ children }) => <p className="px-5 py-6 text-sm text-muted">{children}</p>;
const pct = (v) => (v == null ? "–" : `${(v * 100).toFixed(0)}%`);

export default function DashboardPanels() {
  const { results, selectStock } = useResearch();
  const [saved, setSaved] = useState(null);
  const [summary, setSummary] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    listSaved().then(setSaved).catch(() => setSaved([]));
    getEvaluationSummary().then(setSummary).catch(() => setFailed(true));
  }, []);
  const quotes = useQuotes(saved);
  const priced = (saved ?? []).filter((r) => quotes[r.ticker]);
  const by = (f) => [...priced].sort((a, b) => f(quotes[b.ticker]) - f(quotes[a.ticker]));
  const news = results.news?.artifacts?.items ?? [];

  const list = (title, rows, empty) => (
    <Card>
      <CardHeader title={title} />
      {rows.length === 0 ? <Note>{empty}</Note> : (
        <ul className="divide-y divide-line">
          {rows.slice(0, 5).map((r) => (
            <li key={r.ticker}>
              <button type="button" onClick={() => selectStock({ symbol: r.ticker, name: r.name || r.ticker, market: r.market })}
                      className="flex w-full items-center justify-between px-5 py-2 text-left hover:bg-canvas">
                <b className="num text-sm">{r.ticker}</b><Quote q={quotes[r.ticker]} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
  const none = "Add stocks to your watchlist to fill this panel.";

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted">Movers are ranked within your watchlist (up to 12 stocks), not the whole market. Prices are daily and may be delayed.</p>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {list("Watchlist", saved ?? [], none)}
        {list("Top gainers", by((q) => q.chg).filter((r) => quotes[r.ticker].chg > 0), "No gainers to show.")}
        {list("Top losers", by((q) => -q.chg).filter((r) => quotes[r.ticker].chg < 0), "No losers to show.")}
        {list("Most active", by((q) => q.volume), "No volume data to show.")}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="News for the selected stock" />
          {news.length === 0 ? <Note>Run research on a stock to see its news. Market-wide news is unavailable.</Note> : (
            <ul className="divide-y divide-line">
              {news.slice(0, 5).map((n) => (
                <li key={n.url} className="px-5 py-2.5 text-sm">
                  <a href={n.url} target="_blank" rel="noopener noreferrer" className="hover:text-accent">{n.title}</a>
                  <span className="block text-xs text-muted">{n.source} {formatDate(n.published_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title="Evaluation summary" action={<a href="#/evaluation" className="text-sm text-accent">Details</a>} />
          {!summary ? <Note>{failed ? "Evaluation is unavailable." : "Loading…"}</Note> : (
            <dl className="space-y-2 p-5 text-sm">
              {[["Agent completion", summary.agent_completion.overall_completion_rate], ["Report completeness", summary.report_quality.avg_completeness_score],
                ["News citations", summary.report_quality.avg_news_citation_coverage]].map(([k, v]) => (
                <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd className="num font-semibold">{pct(v)}</dd></div>
              ))}
            </dl>
          )}
        </Card>
      </div>
    </div>
  );
}
