
import { useState, useEffect } from "react";
import {
  analyzeStock,
  downloadResearchPdf,
} from "../services/researchApi";

function ResearchPanel({
  initialSymbol = "AAPL",
  initialStart = "2025-01-01",
  initialEnd = "2025-06-01",
  initialInterval = "1d",
}) {
  const [symbol, setSymbol] = useState(initialSymbol);
const [start, setStart] = useState(initialStart);
const [end, setEnd] = useState(initialEnd);

  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const [history, setHistory] = useState(() => {
  try {
    return JSON.parse(localStorage.getItem("stockResearchHistory")) || [];
  } catch {
    return [];
  }
});

useEffect(() => {
  try { localStorage.setItem(
    "stockResearchHistory",
    JSON.stringify(history)
  ); } catch { /* Session-only history when storage is blocked or full. */ }
}, [history]);

  async function handleResearch() {
    if (!symbol.trim()) {
      setError("Please enter a stock symbol.");
      return;
    }

    if (start && end && start >= end) {
      setError("Start date must be earlier than end date.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {

      const data = await analyzeStock({
        symbol: symbol.trim().toUpperCase(),
        start,
        end,
        interval: initialInterval,
      });
      setResult(data);

setHistory((previousHistory) => [
  {
    id: Date.now(),
    symbol: data.symbol || symbol.trim().toUpperCase(),
    savedAt: new Date().toLocaleString(),
    result: data,
  },
  ...previousHistory,
].slice(0, 20));
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to complete stock research."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleDownloadPdf() {
    if (!result) {
      setError("Please run stock research before downloading the PDF.");
      return;
    }

    setPdfLoading(true);
    setError("");

    try {
      await downloadResearchPdf(result);
    } catch (downloadError) {
      setError(
        downloadError instanceof Error
          ? downloadError.message
          : "Unable to download the PDF report."
      );
    } finally {
      setPdfLoading(false);
    }
  }

  const report = result?.report || {};
  const ai = report.ai_analysis || {};

  const conflicts = report.conflicting_findings || {};

  function formatSection(data) {
    if (data === undefined || data === null) {
      return "No data available.";
    }

    return typeof data === "string"
      ? data
      : JSON.stringify(data, null, 2);
  }

  return (
    <section className="research-panel">
      <div className="research-header">
        <h2>AI-Powered Stock Research</h2>
        <p>
          Analyze stocks using four specialized AI agents
          and Gemini-powered research.
        </p>
      </div>

      <div className="research-form">
        <div className="research-field">
          <label>Stock Symbol</label>
          <input
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            placeholder="Enter symbol, e.g. AAPL"
          />
        </div>

        <div className="research-field">
          <label>Start Date</label>
          <input
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
          />
        </div>

        <div className="research-field">
          <label>End Date (exclusive)</label>
          <input
            type="date"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
          />
        </div>

        <button
          className="research-button"
          onClick={handleResearch}
          disabled={loading}
        >
          {loading ? "Analyzing..." : "Run AI Research"}
        </button>
      </div>

      {loading && (
        <p className="research-loading">
          Your research agents are analyzing the stock.
          Please wait...
        </p>
      )}

      {error && (
        <div className="research-error">
          {error}
        </div>
      )}
      <div className="research-history">
  <div className="history-header">
    <h3>Research History</h3>

    {history.length > 0 && (
      <button
        className="clear-history-button"
        onClick={() => {
          if (window.confirm("Delete all research history?")) {
            setHistory([]);
          }
        }}
      >
        Clear All
      </button>
    )}
  </div>

  {history.length === 0 ? (
    <p>No previous research reports found.</p>
  ) : (
    history.map((item) => (
      <div className="history-item" key={item.id}>
        <div>
          <strong>{item.symbol}</strong>
          <p>{item.savedAt}</p>
        </div>

        <div className="history-actions">
          <button
            onClick={() => {
              setResult(item.result);
              setSymbol(item.symbol);
              setStart(item.result.report.period.start);
              setEnd(item.result.report.period.end);
              setError("");
            }}
          >
            View Report
          </button>

          <button
            onClick={() => {
              setHistory((previous) =>
                previous.filter((entry) => entry.id !== item.id)
              );
            }}
          >
            Delete
          </button>
        </div>
      </div>
    ))
  )}
</div>

      {result && (
        <div className="research-results">
          <h3>
            Research Report: {result.symbol}
          </h3>

<div className="pdf-download-section">
  <button
    className="research-button pdf-download-button"
    onClick={handleDownloadPdf}
    disabled={pdfLoading}
  >
    {pdfLoading ? "Generating PDF..." : "Download Research PDF"}
  </button>
</div>


          <p>
            {report.period?.start} to {report.period?.end} (exclusive) | {report.period?.interval} | Daily risk
            <br />{ai.status === "completed" ? "Gemini analysis" : "Calculated summary"} | Workflow Status: <strong>{result.status}</strong>
          </p>

          <div className="agent-status">
            <h4>Agent Execution Results</h4>

            <p>
              Completed: {result.completed_agents?.join(", ") || "None"}
            </p>

            <p>
              Failed: {result.failed_agents?.join(", ") || "None"}
            </p>
          </div>

          {result.errors?.length > 0 && (
            <div className="research-error">
              <h4>Agent Errors</h4>
              {result.errors.map((item, index) => (
                <p key={index}>{item}</p>
              ))}
            </div>
          )}

          <div className="report-section">
            <h4>Gemini Executive Summary</h4>
            <p>
              {ai.executive_summary || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>Fundamental Interpretation</h4>
            <p>
              {ai.fundamental_interpretation || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>Technical Interpretation</h4>
            <p>
              {ai.technical_interpretation || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>News Interpretation</h4>
            <p>
              {ai.news_interpretation || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>Risk Interpretation</h4>
            <p>
              {ai.risk_interpretation || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>Conflicting Findings</h4>
            <p>
              Status: {conflicts.status || "Not available"}
            </p>
            {conflicts.observations?.length > 0 ? (
  <div className="conflict-list">
    {conflicts.observations.map((item, index) => (
      <div className="conflict-item" key={index}>
        <div className="conflict-title-row">
          <strong>{item.type || "Finding"}</strong>
          <span className={`severity ${item.severity || "low"}`}>
            {item.severity || "Low"}
          </span>
        </div>
        <p>{item.explanation || "No explanation available."}</p>
      </div>
    ))}
  </div>
) : (
  <p>No conflicting findings detected.</p>
)}
          </div>

          <div className="report-section">
            <h4>Overall Assessment</h4>
            <p>
              {ai.overall_assessment || "Not available"}
            </p>
          </div>

          <div className="report-section">
            <h4>Fundamental Data</h4>
            <pre>{formatSection(report.fundamental_analysis)}</pre>
          </div>

          <div className="report-section">
            <h4>Technical Data</h4>
            <pre>{formatSection(report.technical_analysis)}</pre>
          </div>

          <div className="report-section">
            <h4>News coverage</h4>
            <p>{report.news_and_sentiment?.overall_sentiment || "Unavailable"}</p>
            <p>{report.news_and_sentiment?.coverage_note}</p>
            <h4>Risk Data</h4>
            <pre>{formatSection(report.risk_assessment)}</pre>
          </div>

          <div className="report-section">
            <h4>Research Sources</h4>
            {report.sources?.length ? (
              <ul>
                {report.sources.map((source, index) => (
                  <li key={index}>
                    <a
                      href={source}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {source}
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No sources available.</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

export default ResearchPanel;
