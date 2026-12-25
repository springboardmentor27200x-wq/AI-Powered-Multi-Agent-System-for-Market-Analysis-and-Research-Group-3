import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { INTELLIGENCE_PAGES } from "./intelligencePages.js";
import { apiRequest } from "./api.js";

const LazyPlotPanel = lazy(() => import("./PlotPanel.jsx"));

const titles = Object.fromEntries(INTELLIGENCE_PAGES.map(({ id, label }) => [id, label]));

function PlotPanel({ data, title, theme, height = 320 }) {
  return (
    <Suspense fallback={<div className="intelligence-state">Loading interactive chart…</div>}>
      <LazyPlotPanel data={data} title={title} theme={theme} height={height} />
    </Suspense>
  );
}

export function IntelligenceCenter({
  activePage,
  symbol,
  report,
  theme,
  user,
  onNavigate,
  onOpenReport,
  onLogout,
  onToggleTheme,
}) {
  const [data, setData] = useState(null);
  const [dataPage, setDataPage] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [scenarioInputs, setScenarioInputs] = useState({
    name: "Revenue and cost stress",
    revenue_change: 0,
    interest_rate_change: 0,
    operating_cost_change: 0,
    market_drawdown: 0,
    debt_change: 0,
  });
  const [scenarioOutput, setScenarioOutput] = useState(null);
  const [scenarioBusy, setScenarioBusy] = useState(false);
  const [preferences, setPreferences] = useState(null);
  const [preferencesBusy, setPreferencesBusy] = useState(false);
  const [preferencesSaved, setPreferencesSaved] = useState(false);

  useEffect(() => {
    const paths = {
      anomalies: `/api/anomalies?symbol=${encodeURIComponent(symbol)}`,
      relationships: `/api/relationships/${encodeURIComponent(symbol)}`,
      evidence: report?.task_id ? `/api/research/evidence/${report.task_id}` : null,
      performance: "/api/predictions",
      timeline: `/api/timeline/${encodeURIComponent(symbol)}`,
      preferences: "/api/preferences",
      history: "/api/research/history?limit=50",
      scenario: `/api/scenarios?symbol=${encodeURIComponent(symbol)}`,
    };
    const path = paths[activePage];
    setError("");
    setData(null);
    setDataPage(null);
    if (!path) {
      setLoading(false);
      return undefined;
    }
    let active = true;
    setLoading(true);
    apiRequest(path)
      .then((result) => {
        if (!active) return;
        setData(result);
        setDataPage(activePage);
        if (activePage === "preferences") setPreferences(result);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [activePage, reloadKey, report?.task_id, symbol]);

  async function runScenario(event) {
    event.preventDefault();
    setScenarioBusy(true);
    setError("");
    try {
      const result = await apiRequest(`/api/scenarios/${encodeURIComponent(symbol)}`, {
        method: "POST",
        body: JSON.stringify({
          ...scenarioInputs,
          revenue_change: Number(scenarioInputs.revenue_change) / 100,
          interest_rate_change: Number(scenarioInputs.interest_rate_change) / 100,
          operating_cost_change: Number(scenarioInputs.operating_cost_change) / 100,
          market_drawdown: Number(scenarioInputs.market_drawdown) / 100,
          debt_change: Number(scenarioInputs.debt_change) / 100,
        }),
      });
      setScenarioOutput(result);
      setData((current) => [
        {
          scenario_id: result.scenario_id,
          name: result.name,
          output: result,
          created_at: result.generated_at,
        },
        ...(Array.isArray(current) ? current : []),
      ]);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setScenarioBusy(false);
    }
  }

  async function savePreferences(event) {
    event.preventDefault();
    setPreferencesBusy(true);
    setPreferencesSaved(false);
    setError("");
    try {
      const result = await apiRequest("/api/preferences", {
        method: "PUT",
        body: JSON.stringify(preferences),
      });
      setPreferences(result);
      setPreferencesSaved(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPreferencesBusy(false);
    }
  }

  async function evaluateSignals() {
    setLoading(true);
    setError("");
    try {
      const result = await apiRequest("/api/predictions/evaluate", {
        method: "POST",
        body: JSON.stringify({ symbol }),
      });
      setData((current) => {
        const others = (Array.isArray(current) ? current : []).filter((item) => item.symbol !== symbol);
        return [...result, ...others];
      });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  const pageData = dataPage === activePage ? data : null;
  const anomalies = activePage === "anomalies" && Array.isArray(pageData) ? pageData : [];
  const relationships = activePage === "relationships" && Array.isArray(pageData) ? pageData : [];
  const timeline = activePage === "timeline" && Array.isArray(pageData) ? pageData : [];
  const evidence = activePage === "evidence" && Array.isArray(pageData) ? pageData : [];
  const predictions = activePage === "performance" && Array.isArray(pageData) ? pageData : [];
  const evaluated = predictions.filter((item) => item.evaluation_status === "evaluated");
  const hitRate = evaluated.length
    ? evaluated.filter((item) => item.direction_correct).length / evaluated.length
    : null;

  const anomalyPlot = useMemo(() => [{
    x: anomalies.map((item) => item.event_date),
    y: anomalies.map((item) => item.z_score),
    text: anomalies.map((item) => `${item.anomaly_type.replaceAll("_", " ")} · ${item.severity}`),
    customdata: anomalies.map((item) => item.explanation),
    type: "scatter",
    mode: "markers",
    name: "Anomaly z-score",
    marker: {
      size: anomalies.map((item) => item.severity === "high" ? 16 : item.severity === "moderate" ? 12 : 9),
      color: anomalies.map((item) => item.severity === "high" ? "#d9505c" : item.severity === "moderate" ? "#e8a13c" : "#4c83d5"),
    },
    hovertemplate: "%{x}<br>%{text}<br>z-score %{y:.2f}<br>%{customdata}<extra></extra>",
  }], [anomalies]);

  const relationshipPlot = useMemo(() => {
    const targets = Array.from(new Set(relationships.map((edge) => edge.target)));
    const nodes = [{ x: 0, y: 0, label: symbol, type: "Company" }, ...targets.map((target, index) => ({
      x: 1,
      y: targets.length <= 1 ? 0 : 1 - (index / (targets.length - 1)) * 2,
      label: target,
      type: relationships.find((edge) => edge.target === target)?.relationship_type?.replaceAll("_", " ") ?? "Classification",
    }))];
    const traces = relationships.map((edge) => {
      const target = nodes.find((node) => node.label === edge.target);
      return {
        x: [0, target?.x],
        y: [0, target?.y],
        mode: "lines",
        type: "scatter",
        line: { width: 1 + edge.confidence * 4, color: "#8a72c6" },
        hoverinfo: "skip",
        showlegend: false,
      };
    });
    traces.push({
      x: nodes.map((node) => node.x),
      y: nodes.map((node) => node.y),
      text: nodes.map((node) => node.label),
      customdata: nodes.map((node) => node.type),
      mode: "markers+text",
      type: "scatter",
      textposition: "middle right",
      marker: { size: nodes.map((node) => node.x === 0 ? 24 : 17), color: nodes.map((node) => node.x === 0 ? "#7354bd" : "#39a87a") },
      hovertemplate: "%{text}<br>%{customdata}<extra></extra>",
      showlegend: false,
    });
    return traces;
  }, [relationships, symbol]);

  const timelinePlot = useMemo(() => [{
    x: timeline.map((event) => event.event_date),
    y: timeline.map((event) => event.event_type),
    text: timeline.map((event) => event.title),
    customdata: timeline.map((event) => event.summary),
    mode: "markers",
    type: "scatter",
    marker: { size: 10, color: timeline.map((event) => event.event_type === "anomaly" ? "#d9505c" : event.event_type === "news" ? "#4c83d5" : "#39a87a") },
    hovertemplate: "%{x}<br>%{y}<br>%{text}<br>%{customdata}<extra></extra>",
    showlegend: false,
  }], [timeline]);

  const comparisonMetrics = (scenarioOutput?.metrics || [])
    .filter((metric) => metric.status === "calculated" && [
      "Annual revenue", "Annual operating income", "Annual net income", "Total debt",
    ].includes(metric.name));
  const scenarioPlot = [
    { x: comparisonMetrics.map((item) => item.name), y: comparisonMetrics.map((item) => item.baseline), name: "Current baseline", type: "bar", marker: { color: "#91a0b6" } },
    { x: comparisonMetrics.map((item) => item.name), y: comparisonMetrics.map((item) => item.scenario), name: "Hypothetical scenario", type: "bar", marker: { color: "#7758bd" } },
  ];

  const accuracyByCondition = ["bullish", "bearish", "neutral"].map((condition) => {
    const rows = evaluated.filter((item) => item.market_condition === condition);
    return {
      condition,
      count: rows.length,
      hitRate: rows.length ? rows.filter((item) => item.direction_correct).length / rows.length : null,
    };
  });
  const pricePlot = useMemo(() => {
    const points = report?.technical?.indicators || [];
    return ["close", "sma_20", "sma_50"].map((key) => ({
      x: points.map((point) => point.date),
      y: points.map((point) => point[key]),
      type: "scatter",
      mode: "lines",
      name: key === "close" ? "Adjusted close" : key.toUpperCase().replace("_", " "),
      connectgaps: false,
      line: { width: key === "close" ? 2.5 : 1.2 },
    }));
  }, [report]);
  const technicalHeatmap = useMemo(() => {
    const points = report?.technical?.indicators || [];
    const windowPoints = points.slice(-30);
    const rows = [
      {
        name: "Daily return",
        values: windowPoints.map((point, index) => {
          const previous = windowPoints[index - 1];
          return previous?.close ? point.close / previous.close - 1 : null;
        }),
      },
      { name: "RSI 14", values: windowPoints.map((point) => point.rsi_14) },
      { name: "20-session volatility", values: windowPoints.map((point) => point.historical_volatility) },
    ];
    const z = rows.map(({ values }) => {
      const valid = values.filter((value) => value != null && Number.isFinite(value));
      const center = valid.length ? valid.reduce((total, value) => total + value, 0) / valid.length : 0;
      const deviation = valid.length > 1
        ? Math.sqrt(valid.reduce((total, value) => total + (value - center) ** 2, 0) / valid.length)
        : 0;
      return values.map((value) => value == null ? null : deviation ? (value - center) / deviation : 0);
    });
    return [{
      x: windowPoints.map((point) => point.date),
      y: rows.map((row) => row.name),
      z,
      type: "heatmap",
      colorscale: "RdBu",
      zmid: 0,
      colorbar: { title: "Relative z-score" },
      hovertemplate: "%{y}<br>%{x}<br>Relative z-score %{z:.2f}<extra></extra>",
    }];
  }, [report]);

  function renderPage() {
    if (activePage === "research") {
      return report ? (
        <>
          <div className="intelligence-grid">
            <InfoCard label="Research state" value={report.symbol} detail={`Generated ${new Date(report.generated_at).toLocaleString()}`} />
            <InfoCard label="Historical trend" value={report.technical.trend} detail="A descriptive technical signal, not a future-price forecast." />
            <InfoCard label="Source records" value={report.evidence?.length || 0} detail="Facts, calculations and interpretations are distinguished." />
          </div>
          <section className="intelligence-card"><h2>Research summary</h2><p>{report.executive_summary}</p><ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul></section>
          <PlotPanel title={`${report.symbol} · adjusted daily close`} data={pricePlot} theme={theme} height={360} />
          <PlotPanel title="Recent indicator context · standardized within each series" data={technicalHeatmap} theme={theme} height={250} />
          <div className="intelligence-banner">Heatmap values are relative z-scores within each displayed indicator series. They show historical deviation, not valuation quality or future direction.</div>
          <button className="intelligence-primary" onClick={() => onNavigate("evidence")}>Review evidence</button>
        </>
      ) : <EmptyState title="No completed research report" detail="Run research for a ticker from Market Overview before opening the workspace." />;
    }
    if (activePage === "agents") {
      const outputList = report ? [
        report.fundamental, report.technical, report.news, report.risk,
        report.anomalies, report.relationships, report.evidence_verification,
        report.signal_accountability,
      ].filter(Boolean) : [];
      return outputList.length ? (
        <div className="intelligence-grid">
          {outputList.map((agent) => (
            <article className="intelligence-card" key={agent.agent}>
              <div className="intelligence-card-heading"><span className={`status-dot status-${agent.status}`} /><h2>{agent.agent.replaceAll("_", " ")}</h2><strong>{agent.status}</strong></div>
              <p>{agent.summary || agent.warnings?.join(" ") || "Structured output validated by the supervisor."}</p>
              <small>Generated {new Date(agent.generated_at).toLocaleString()}</small>
            </article>
          ))}
          <div className="intelligence-note">Supervisor-validated outputs are stored with each report. This activity view records outcomes, not internal model reasoning or unobserved provider steps.</div>
        </div>
      ) : <EmptyState title="Run a research workflow first" detail="Validated agent results and timestamps appear here after a report is created." />;
    }
    if (activePage === "anomalies") {
      return (
        <>
          <div className="intelligence-banner">Historical anomaly screening · events are statistical outliers, not explanations of causation.</div>
          {anomalies.length ? <PlotPanel title="Detected deviations from trailing price / volume patterns" data={anomalyPlot} theme={theme} /> : <EmptyState title="No stored anomaly events" detail="Run a supervised research request with sufficient historical price data. No anomaly is not proof that markets were normal." />}
          {anomalies.length > 0 && <div className="intelligence-table-wrap"><table><thead><tr><th>Date</th><th>Type</th><th>Severity</th><th>Z-score</th><th>Evidence context</th></tr></thead><tbody>{anomalies.map((item, index) => <tr key={`${item.event_date}-${item.anomaly_type}-${index}`}><td>{item.event_date}</td><td>{item.anomaly_type.replaceAll("_", " ")}</td><td><Severity value={item.severity} /></td><td>{Number(item.z_score).toFixed(2)}</td><td>{item.explanation}{item.related_news?.map((source) => <a key={source.url} href={source.url} target="_blank" rel="noreferrer">Source ↗</a>)}</td></tr>)}</tbody></table></div>}
        </>
      );
    }
    if (activePage === "scenario") {
      return (
        <>
          <div className="intelligence-banner">Hypothetical arithmetic only — not an actual prediction, valuation opinion, or investment advice.</div>
          <section className="intelligence-card">
            <h2>Define a scenario</h2>
            <form className="scenario-form" onSubmit={runScenario}>
              <label>Scenario name<input required value={scenarioInputs.name} maxLength={100} onChange={(event) => setScenarioInputs({ ...scenarioInputs, name: event.target.value })} /></label>
              <ScenarioField label="Revenue change (%)" value={scenarioInputs.revenue_change} min={-100} max={500} onChange={(value) => setScenarioInputs({ ...scenarioInputs, revenue_change: value })} />
              <ScenarioField label="Interest-rate change (percentage points)" value={scenarioInputs.interest_rate_change} min={-20} max={20} onChange={(value) => setScenarioInputs({ ...scenarioInputs, interest_rate_change: value })} />
              <ScenarioField label="Operating-cost change (%)" value={scenarioInputs.operating_cost_change} min={-100} max={500} onChange={(value) => setScenarioInputs({ ...scenarioInputs, operating_cost_change: value })} />
              <ScenarioField label="Market-wide decline (%)" value={scenarioInputs.market_drawdown} min={0} max={100} onChange={(value) => setScenarioInputs({ ...scenarioInputs, market_drawdown: value })} />
              <ScenarioField label="Debt change (%)" value={scenarioInputs.debt_change} min={-100} max={500} onChange={(value) => setScenarioInputs({ ...scenarioInputs, debt_change: value })} />
              <button className="intelligence-primary" type="submit" disabled={scenarioBusy}>{scenarioBusy ? "Calculating…" : "Calculate scenario"}</button>
            </form>
          </section>
          {scenarioOutput && <>
            <PlotPanel title="Reported baseline vs hypothetical scenario" data={scenarioPlot} theme={theme} height={360} />
            <MetricTable metrics={scenarioOutput.metrics} currency={report?.fundamental?.currency || "USD"} />
            <section className="intelligence-card"><h2>Method and limitations</h2><ul>{scenarioOutput.assumptions.map((item) => <li key={item}>{item}</li>)}{scenarioOutput.limitations.map((item) => <li key={item}>{item}</li>)}</ul></section>
          </>}
          {Array.isArray(pageData) && pageData.length > 0 && <section className="intelligence-card"><h2>Saved scenarios</h2><ul>{pageData.map((item) => <li key={item.scenario_id}>{item.name || item.output?.name} · {new Date(item.created_at || item.output?.generated_at).toLocaleString()}</li>)}</ul></section>}
        </>
      );
    }
    if (activePage === "relationships") {
      return (
        <>
          <div className="intelligence-banner">Only sourced classifications are displayed. Sector similarity does not prove a commercial, competitive, or causal relationship.</div>
          {relationships.length ? <PlotPanel title={`${symbol} · sourced classification links`} data={relationshipPlot} theme={theme} /> : <EmptyState title="No sourced relationship edges" detail="Provider-reported sector or industry classifications will appear after research. Unsupported supplier/customer links are omitted." />}
          {relationships.map((edge, index) => <article className="intelligence-card relationship-card" key={`${edge.target}-${index}`}><strong>{symbol} → {edge.target}</strong><span>{edge.relationship_type.replaceAll("_", " ")}</span><span>Heuristic confidence {Math.round(edge.confidence * 100)}% · uncalibrated</span><p>{edge.explanation}</p>{edge.evidence.map((source) => <a key={`${source.url}-${source.source_type}`} href={source.url} target="_blank" rel="noreferrer">{source.source} · {source.published_at || "Date unavailable"} ↗</a>)}</article>)}
        </>
      );
    }
    if (activePage === "evidence") {
      return evidence.length ? (
        <>
          <div className="intelligence-banner">Source-linked means a provider supplied a source link; it does not mean the linked page was independently audited. Calculation, interpretation, and hypothetical results are labeled separately.</div>
          <div className="intelligence-table-wrap"><table><thead><tr><th>Type / status</th><th>Conclusion</th><th>Source &amp; dates</th><th>Confidence</th><th>Evidence and conflicts</th></tr></thead><tbody>{evidence.map((item) => <tr key={`${item.subject_type}-${item.subject}`}><td>{item.subject_type}<small>{item.verification_status} · {item.freshness}</small></td><td>{item.statement}</td><td>{item.source?.url ? <a href={item.source.url} target="_blank" rel="noreferrer">{item.source.source} ↗</a> : "No source link"}<small>Published: {item.source?.published_at || "unknown"}<br />Retrieved: {new Date(item.retrieved_at).toLocaleString()}</small></td><td>{Math.round(item.confidence * 100)}%</td><td>{[...item.supporting_evidence, ...item.contradictory_evidence].map((line, index) => <small key={index}>{line}</small>)}</td></tr>)}</tbody></table></div>
        </>
      ) : <EmptyState title="No evidence records available" detail={report?.task_id ? "This report has no evidence records." : "Run research first to create source-linked records."} />;
    }
    if (activePage === "performance") {
      return (
        <>
          <div className="intelligence-banner">This center evaluates historical directional research signals over 20 trading sessions. It is not a price forecast; incomplete future windows remain pending and are never rewritten.</div>
          <div className="intelligence-grid">
            <InfoCard label="Evaluated signals" value={evaluated.length} detail={`${predictions.filter((item) => item.evaluation_status === "pending").length} still waiting for a complete outcome window`} />
            <InfoCard label="Directional agreement" value={hitRate == null ? "—" : `${(hitRate * 100).toFixed(1)}%`} detail="Historical sample rate; not a guarantee of future accuracy." />
            <InfoCard label="Market condition" value="SPY 20-session direction" detail="Condition is stored with each original signal when aligned benchmark history is available." />
          </div>
          <div className="intelligence-card"><button className="intelligence-primary" onClick={evaluateSignals} disabled={loading}>{loading ? "Checking available outcomes…" : `Evaluate ${symbol} signals`}</button><p>Evaluation uses subsequent provider-returned daily closes only after the full 20-session horizon is present.</p></div>
          {evaluated.length > 0 && <div className="intelligence-table-wrap"><table><thead><tr><th>Signal date</th><th>Signal</th><th>Market condition</th><th>Risk</th><th>20-session return</th><th>Agreement</th></tr></thead><tbody>{evaluated.map((item) => <tr key={item.prediction_id}><td>{item.signal_date}</td><td>{item.signal}</td><td>{item.market_condition}</td><td>{item.risk_level || "Unavailable"}</td><td>{(item.actual_return * 100).toFixed(2)}%</td><td>{item.direction_correct ? "Aligned" : "Not aligned"}</td></tr>)}</tbody></table></div>}
          <div className="intelligence-grid">{accuracyByCondition.map((item) => <InfoCard key={item.condition} label={`${item.condition} market`} value={item.hitRate == null ? "No sample" : `${(item.hitRate * 100).toFixed(1)}%`} detail={`${item.count} evaluated signals`} />)}</div>
        </>
      );
    }
    if (activePage === "timeline") {
      return timeline.length ? (
        <>
          <PlotPanel title={`${symbol} · sourced company events and daily closes`} data={timelinePlot} theme={theme} height={360} />
          <div className="timeline-list">{timeline.slice().reverse().map((event, index) => <article className="timeline-event" key={`${event.event_type}-${event.event_date}-${index}`}><time>{event.event_date}</time><div><strong>{event.title}</strong><span>{event.event_type.replaceAll("_", " ")}</span><p>{event.summary}</p>{event.evidence.map((url) => url.startsWith("http") ? <a key={url} href={url} target="_blank" rel="noreferrer">Associated evidence ↗</a> : <small key={url}>Evidence category: {url}</small>)}</div></article>)}</div>
        </>
      ) : <EmptyState title="No timeline events saved" detail="Run a research report to combine available daily prices, financial periods, sourced news, and detected anomalies." />;
    }
    if (activePage === "preferences") {
      return preferences ? (
        <section className="intelligence-card">
          <h2>Research preferences</h2>
          <p>Preferences organize research only. They do not execute trades or guarantee suitability or outcomes.</p>
          <form className="preferences-form" onSubmit={savePreferences}>
            <label>Investment horizon<select value={preferences.investment_horizon} onChange={(event) => setPreferences({ ...preferences, investment_horizon: event.target.value })}><option value="short">Short term</option><option value="medium">Medium term</option><option value="long">Long term</option></select></label>
            <label>Risk tolerance<select value={preferences.risk_tolerance} onChange={(event) => setPreferences({ ...preferences, risk_tolerance: event.target.value })}><option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High</option></select></label>
            <label>Preferred sectors (comma-separated)<input value={preferences.preferred_sectors.join(", ")} onChange={(event) => setPreferences({ ...preferences, preferred_sectors: event.target.value.split(",").map((item) => item.trim()).filter(Boolean) })} /></label>
            <label>Saved tickers (comma-separated)<input value={preferences.saved_stocks.join(", ")} onChange={(event) => setPreferences({ ...preferences, saved_stocks: event.target.value.split(",").map((item) => item.trim()).filter(Boolean) })} /></label>
            <button className="intelligence-primary" type="submit" disabled={preferencesBusy}>{preferencesBusy ? "Saving…" : preferencesSaved ? "Saved ✓" : "Save preferences"}</button>
          </form>
        </section>
      ) : <EmptyState title="Preferences unavailable" detail="Sign in again or retry when the API is available." />;
    }
    if (activePage === "history") {
      return Array.isArray(pageData) && pageData.length ? (
        <div className="history-report-list">{pageData.map((item) => <article className="intelligence-card" key={item.task_id}><div className="intelligence-card-heading"><h2>{item.symbol}</h2><span>{item.status}</span></div><p>{item.summary || "Research report"}</p><small>{new Date(item.generated_at).toLocaleString()}</small><button type="button" className="intelligence-secondary" disabled={item.status !== "completed"} onClick={() => onOpenReport(item)}>Open report</button></article>)}</div>
      ) : <EmptyState title="No saved reports yet" detail="Completed research reports will appear here." />;
    }
    return <EmptyState title="Page unavailable" detail="Choose another research area." />;
  }

  return (
    <main className={`intelligence-center theme-${theme}`}>
      <header className="intelligence-header">
        <div>
          <button type="button" className="intelligence-back" onClick={() => onNavigate("overview")}>← Market overview</button>
          <p className="eyebrow">MARKET INTELLIGENCE · {symbol}</p>
          <h1>{titles[activePage]}</h1>
          <p>Research outputs remain source-labeled, historical, and non-advisory.</p>
        </div>
        <div className="intelligence-user-actions"><span>{user.email}</span><button type="button" onClick={onToggleTheme}>{theme === "dark" ? "Light theme" : "Dark theme"}</button><button type="button" onClick={onLogout}>Sign out</button></div>
      </header>
      <nav className="intelligence-nav" aria-label="Market intelligence pages">
        {INTELLIGENCE_PAGES.map((page) => <button key={page.id} className={activePage === page.id ? "active" : ""} onClick={() => onNavigate(page.id)} aria-current={activePage === page.id ? "page" : undefined}>{page.label}</button>)}
      </nav>
      <section className="intelligence-content">
        {loading && <div className="intelligence-state" role="status"><span className="loading-spinner" />Loading {titles[activePage].toLowerCase()}…</div>}
        {error && <div className="intelligence-error" role="alert">{error}<button type="button" onClick={() => setReloadKey((key) => key + 1)}>Retry</button></div>}
        {!loading && !error && renderPage()}
      </section>
      <footer className="intelligence-footer">Historical research · Source links do not represent independent source audits · No trade execution</footer>
    </main>
  );
}

function ScenarioField({ label, value, min, max, onChange }) {
  return <label>{label}<input required type="number" min={min} max={max} step="0.1" value={value} onChange={(event) => onChange(event.target.value)} /></label>;
}

function MetricTable({ metrics, currency }) {
  return <div className="intelligence-table-wrap"><table><thead><tr><th>Metric</th><th>Baseline</th><th>Scenario</th><th>Unit / state</th></tr></thead><tbody>{metrics.map((metric) => <tr key={metric.name}><td>{metric.name}</td><td>{metric.baseline == null ? "Unavailable" : formatMetric(metric.baseline, metric.unit, currency)}</td><td>{metric.scenario == null ? "Unavailable" : formatMetric(metric.scenario, metric.unit, currency)}</td><td>{metric.status}</td></tr>)}</tbody></table></div>;
}

function formatMetric(value, unit, currency) {
  if (unit === "ratio") return Number(value).toFixed(3);
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(value);
  } catch {
    return `${Number(value).toLocaleString()} ${unit}`;
  }
}

function InfoCard({ label, value, detail }) {
  return <article className="intelligence-card intelligence-stat"><small>{label}</small><strong>{value}</strong><p>{detail}</p></article>;
}

function Severity({ value }) {
  return <span className={`severity-pill severity-${value}`}>{value}</span>;
}

function EmptyState({ title, detail }) {
  return <section className="intelligence-empty"><span aria-hidden="true">—</span><h2>{title}</h2><p>{detail}</p></section>;
}
