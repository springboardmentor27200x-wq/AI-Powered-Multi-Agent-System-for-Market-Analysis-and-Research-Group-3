import { useState, useEffect, useCallback } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import "./App.css";

const API_BASE = "http://localhost:8000";

async function fetchAPI(endpoint, options = {}) {
  const token = sessionStorage.getItem("access_token");
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });

  const result = await response.json().catch(() => ({}));

  if (response.status === 401) {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user_email");
    window.location.reload();
    throw new Error("Your session has expired. Please log in again.");
  }

  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Unable to retrieve data."
    );
  }

  return result;
}

async function downloadReport(taskId, ticker) {
  const token = sessionStorage.getItem("access_token");

  if (!token) {
    throw new Error("Please log in again to download the report.");
  }

  const response = await fetch(
    `${API_BASE}/api/research/${taskId}/export`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    const result = await response.json().catch(() => ({}));

    if (response.status === 401) {
      sessionStorage.removeItem("access_token");
      sessionStorage.removeItem("user_email");
      window.location.reload();
      throw new Error("Your session has expired. Please log in again.");
    }

    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Unable to download the report."
    );
  }

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const safeTicker =
    String(ticker).replace(/[^a-zA-Z0-9._-]/g, "") || "stock";

  link.href = url;
  link.download = `${safeTicker}_${taskId}_report.md`;

  document.body.appendChild(link);
  link.click();
  link.remove();

  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function formatValue(value) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  if (typeof value === "number") {
    return value.toLocaleString("en-IN", {
      maximumFractionDigits: 2,
    });
  }

  return String(value);
}

function formatLabel(value = "") {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function MetricCard({ label, value, suffix = "" }) {
  return (
    <div className="metric-card">
      <p>{label}</p>
      <h3>
        {value === null || value === undefined
          ? "N/A"
          : `${formatValue(value)}${suffix}`}
      </h3>
    </div>
  );
}

function SectionError({ message }) {
  return message
    ? <p className="section-error">{message}</p>
    : null;
}

function ObservationList({ items }) {
  if (!items?.length) {
    return (
      <p className="empty-message">
        No observations available.
      </p>
    );
  }

  return (
    <ul className="observation-list">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

function NewsList({ articles }) {
  if (!articles?.length) {
    return (
      <p className="empty-message">
        No articles available.
      </p>
    );
  }

  return (
    <div className="news-list">
      {articles.slice(0, 6).map((article, index) => (
        <article
          className="news-item"
          key={`${article.url || article.headline}-${index}`}
        >
          <div className="news-heading">
            <h3>
              {article.headline || "Untitled article"}
            </h3>

            <span
              className={`sentiment ${
                article.sentiment || "neutral"
              }`}
            >
              {article.sentiment || "neutral"}
            </span>
          </div>

          <p>
            {article.summary || "No summary available."}
          </p>

          <div className="news-meta">
            <span>
              {article.source || "Unknown source"}
            </span>

            <span>
              {article.published_at
                ? new Date(
                    article.published_at
                  ).toLocaleDateString("en-IN")
                : "Date unavailable"}
            </span>

            {article.url && (
              <a
                href={article.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                Read article
              </a>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}

function StockCharts({ stockData }) {
  if (!stockData?.length) return null;

  return (
    <>
      <section className="results-card">
        <h2>Stock Price Analysis</h2>

        <p className="section-description">
          Historical closing prices and moving averages.
        </p>

        <div className="chart-container">
          <ResponsiveContainer width="100%" height={350}>
            <LineChart data={stockData}>
              <CartesianGrid strokeDasharray="3 3" />

              <XAxis
                dataKey="date"
                tickFormatter={(value) =>
                  String(value).slice(0, 10)
                }
                minTickGap={35}
              />

              <YAxis domain={["auto", "auto"]} />
              <Tooltip />
              <Legend />

              <Line
                type="monotone"
                dataKey="close"
                name="Closing Price"
                stroke="#2563eb"
                dot={false}
              />

              <Line
                type="monotone"
                dataKey="sma_20"
                name="SMA 20"
                stroke="#f59e0b"
                dot={false}
              />

              <Line
                type="monotone"
                dataKey="sma_50"
                name="SMA 50"
                stroke="#16a34a"
                dot={false}
              />

              <Line
                type="monotone"
                dataKey="ema_12"
                name="EMA 12"
                stroke="#9333ea"
                dot={false}
              />

              <Line
                type="monotone"
                dataKey="ema_26"
                name="EMA 26"
                stroke="#dc2626"
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <p className="note">
          Source: Yahoo Finance. Indicators are calculated
          using historical closing prices.
        </p>
      </section>

      <section className="results-card">
        <h2>Historical Stock Data</h2>

        <p className="record-count">
          Retrieved {stockData.length} records
        </p>

        <div className="table-container">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Open</th>
                <th>High</th>
                <th>Low</th>
                <th>Close</th>
                <th>Volume</th>
              </tr>
            </thead>

            <tbody>
              {stockData
                .slice(-20)
                .reverse()
                .map((item, index) => (
                  <tr key={`${item.date}-${index}`}>
                    <td>{item.date}</td>
                    <td>{formatValue(item.open)}</td>
                    <td>{formatValue(item.high)}</td>
                    <td>{formatValue(item.low)}</td>
                    <td>{formatValue(item.close)}</td>
                    <td>{formatValue(item.volume)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        <p className="note">
          Showing the latest 20 records.
          Charts use the complete dataset.
        </p>
      </section>
    </>
  );
}

function TechnicalAnalysis({ data, stockData, error }) {
  const indicators = data?.indicators || {};

  return (
    <section className="results-card">
      <h2>Technical Analysis Agent</h2>

      <SectionError message={error} />

      {data && (
        <>
          <div className="metric-grid">
            <MetricCard
              label="Latest Close"
              value={data.latest_close}
            />
            <MetricCard
              label="SMA 20"
              value={indicators.sma_20}
            />
            <MetricCard
              label="SMA 50"
              value={indicators.sma_50}
            />
            <MetricCard
              label="EMA 12"
              value={indicators.ema_12}
            />
            <MetricCard
              label="EMA 26"
              value={indicators.ema_26}
            />
            <MetricCard
              label="RSI 14"
              value={indicators.rsi_14}
            />
            <MetricCard
              label="MACD"
              value={indicators.macd}
            />
            <MetricCard
              label="MACD Signal"
              value={indicators.macd_signal}
            />
          </div>

          {stockData.length > 0 && (
            <>
              <h3 className="subheading">
                RSI Indicator
              </h3>

              <div className="chart-container small-chart">
                <ResponsiveContainer
                  width="100%"
                  height={240}
                >
                  <LineChart data={stockData}>
                    <CartesianGrid strokeDasharray="3 3" />

                    <XAxis
                      dataKey="date"
                      tickFormatter={(value) =>
                        String(value).slice(0, 10)
                      }
                      minTickGap={35}
                    />

                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Legend />

                    <Line
                      type="monotone"
                      dataKey="rsi_14"
                      name="RSI 14"
                      stroke="#9333ea"
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <h3 className="subheading">
                MACD Indicator
              </h3>

              <div className="chart-container small-chart">
                <ResponsiveContainer
                  width="100%"
                  height={240}
                >
                  <LineChart data={stockData}>
                    <CartesianGrid strokeDasharray="3 3" />

                    <XAxis
                      dataKey="date"
                      tickFormatter={(value) =>
                        String(value).slice(0, 10)
                      }
                      minTickGap={35}
                    />

                    <YAxis domain={["auto", "auto"]} />
                    <Tooltip />
                    <Legend />

                    <Line
                      type="monotone"
                      dataKey="macd"
                      name="MACD"
                      stroke="#2563eb"
                      dot={false}
                    />

                    <Line
                      type="monotone"
                      dataKey="macd_signal"
                      name="Signal"
                      stroke="#f59e0b"
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </>
          )}

          <h3 className="subheading">
            Technical Observations
          </h3>

          <ObservationList items={data.observations} />
        </>
      )}
    </section>
  );
}

function FundamentalAnalysis({
  data,
  ticker,
  error,
}) {
  const ratios = data?.ratios || {};

  return (
    <section className="results-card">
      <h2>Fundamental Analysis Agent</h2>

      <SectionError message={error} />

      {data && (
        <>
          <div className="company-info">
            <h3>{data.company_name || ticker}</h3>
            <p>
              Currency: {data.currency || "N/A"}
            </p>
          </div>

          <h3 className="subheading">
            Financial Ratios
          </h3>

          <div className="metric-grid">
            <MetricCard
              label="P/E Ratio"
              value={ratios.pe_ratio}
            />

            <MetricCard
              label="P/B Ratio"
              value={ratios.pb_ratio}
            />

            <MetricCard
              label="ROE"
              value={ratios.roe_percent}
              suffix="%"
            />

            <MetricCard
              label="Debt to Equity"
              value={ratios.debt_to_equity_percent}
              suffix="%"
            />

            <MetricCard
              label="Net Profit Margin"
              value={ratios.net_profit_margin_percent}
              suffix="%"
            />

            <MetricCard
              label="Gross Profit Margin"
              value={ratios.gross_profit_margin_percent}
              suffix="%"
            />

            <MetricCard
              label="Operating Profit Margin"
              value={
                ratios.operating_profit_margin_percent
              }
              suffix="%"
            />
          </div>

          <h3 className="subheading">
            Financial Data
          </h3>

          <div className="data-grid">
            {Object.entries(data.financial_data || {})
              .filter(
                ([, value]) =>
                  value === null ||
                  ["string", "number", "boolean"].includes(
                    typeof value
                  )
              )
              .map(([key, value]) => (
                <div className="data-item" key={key}>
                  <span>{formatLabel(key)}</span>
                  <strong>{formatValue(value)}</strong>
                </div>
              ))}
          </div>

          <h3 className="subheading">
            Fundamental Observations
          </h3>

          <ObservationList items={data.observations} />

          {data.limitations?.length > 0 && (
            <div className="limitations">
              <h3>Data Limitations</h3>
              <ObservationList
                items={data.limitations}
              />
            </div>
          )}
        </>
      )}
    </section>
  );
}

function RiskAnalysis({ data, error }) {
  return (
    <section className="results-card">
      <h2>Risk Analysis Agent</h2>

      <SectionError message={error} />

      {data && (
        <>
          <div className="risk-heading">
            <span>Overall Risk Level</span>

            <strong
              className={`risk-badge ${
                data.risk_level?.toLowerCase() || ""
              }`}
            >
              {data.risk_level || "N/A"}
            </strong>
          </div>

          <div className="metric-grid">
            <MetricCard
              label="Annualized Return"
              value={data.annualized_return_percent}
              suffix="%"
            />

            <MetricCard
              label="Annualized Volatility"
              value={data.annualized_volatility_percent}
              suffix="%"
            />

            <MetricCard
              label="Maximum Drawdown"
              value={data.maximum_drawdown_percent}
              suffix="%"
            />

            <MetricCard
              label="Sharpe Ratio"
              value={data.sharpe_ratio}
            />

            <MetricCard
              label="Records Analyzed"
              value={data.records_analyzed}
            />

            <MetricCard
              label="Daily Returns"
              value={data.daily_returns_count}
            />
          </div>

          <h3 className="subheading">
            Risk Observations
          </h3>

          <ObservationList items={data.observations} />
        </>
      )}
    </section>
  );
}

function NewsAnalysis({ data, error }) {
  const companyNews = data?.company_news || [];
  const marketNews = data?.market_news || [];

  const countSentiments = (articles) => ({
    positive: articles.filter(
      (item) => item.sentiment === "positive"
    ).length,

    negative: articles.filter(
      (item) => item.sentiment === "negative"
    ).length,

    neutral: articles.filter(
      (item) => item.sentiment === "neutral"
    ).length,
  });

  const companySentiment =
    countSentiments(companyNews);

  const marketSentiment =
    countSentiments(marketNews);

  return (
    <section className="results-card">
      <h2>News and Sentiment Agent</h2>

      <SectionError message={error} />

      {data && (
        <>
          <div className="metric-grid">
            <MetricCard
              label="Company News"
              value={companyNews.length}
            />

            <MetricCard
              label="Market News"
              value={marketNews.length}
            />
          </div>

          <h3 className="subheading">
            Company-Specific Sentiment
          </h3>

          <div className="metric-grid">
            <MetricCard
              label="Positive"
              value={companySentiment.positive}
            />

            <MetricCard
              label="Negative"
              value={companySentiment.negative}
            />

            <MetricCard
              label="Neutral"
              value={companySentiment.neutral}
            />
          </div>

          <h3 className="subheading">
            General Market Sentiment
          </h3>

          <div className="metric-grid">
            <MetricCard
              label="Positive"
              value={marketSentiment.positive}
            />

            <MetricCard
              label="Negative"
              value={marketSentiment.negative}
            />

            <MetricCard
              label="Neutral"
              value={marketSentiment.neutral}
            />
          </div>

          <p className="note">
            Sentiment method:{" "}
            {data.sentiment_method || "N/A"}
          </p>

          <h3 className="subheading">
            Company-Specific News
          </h3>

          <NewsList articles={companyNews} />

          <h3 className="subheading">
            General Market News
          </h3>

          <NewsList articles={marketNews} />
        </>
      )}
    </section>
  );
}

function ConflictWarnings({ conflicts = [] }) {
  if (!conflicts?.length) return null;

  return (
    <section className="results-card">
      <h2>Agent Signal Conflicts</h2>

      <p className="note">
        The following analysis signals disagree.
        These are informational warnings,
        not investment recommendations.
      </p>

      {conflicts.map((conflict, index) => (
        <div className="conflict-warning" key={index}>
          <strong>
            {conflict.agents
              ?.map(formatLabel)
              .join(" vs ")}
          </strong>

          <p>{conflict.description}</p>
        </div>
      ))}
    </section>
  );
}

function ResearchDashboard({
  ticker,
  period,
  report,
  stockData,
  historyError,
  taskId,
  saved,
  onClose,
}) {
  const [downloading, setDownloading] =
    useState(false);

  const [downloadError, setDownloadError] =
    useState("");

  const errors = report.errors || {};

  const handleDownload = async () => {
    if (!taskId || downloading) return;

    setDownloading(true);
    setDownloadError("");

    try {
      await downloadReport(taskId, ticker);
    } catch (err) {
      setDownloadError(
        err.message || "Unable to download the report."
      );
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="dashboard-content">
      <section className="welcome-row">
        <div>
          <h2>{ticker}</h2>

          <p>
            {report.fundamental_analysis?.company_name ||
              "Stock Analysis"}{" "}
            · {period} analysis
          </p>

          {taskId && (
            <p>Research Task ID: {taskId}</p>
          )}
        </div>

        <span className="status-badge">
          {report.status || "Research Results"}
        </span>
      </section>

      <section className="results-card">
        <h2>Export Research Report</h2>

        <p className="note">
          Download the stored analysis as a
          Markdown (.md) file.
        </p>

        <button
          type="button"
          onClick={handleDownload}
          disabled={!taskId || downloading}
        >
          {downloading
            ? "Downloading..."
            : "Download Markdown Report"}
        </button>

        <SectionError message={downloadError} />
      </section>

      {saved && (
        <section className="results-card">
          <h2>Saved Research Report</h2>

          <p className="note">
            Showing the original saved analysis.
            Historical price charts are not included
            in the stored report.
          </p>

          <button
            type="button"
            onClick={onClose}
          >
            Close Report
          </button>
        </section>
      )}

      <section className="results-card">
        <h2>Research Summary</h2>

        <ObservationList
          items={report.key_observations}
        />

        <div className="metric-grid">
          <MetricCard
            label="Fundamental Agent"
            value={
              report.fundamental_analysis
                ? "Completed"
                : "Failed"
            }
          />

          <MetricCard
            label="Technical Agent"
            value={
              report.technical_analysis
                ? "Completed"
                : "Failed"
            }
          />

          <MetricCard
            label="News Agent"
            value={
              report.news_analysis
                ? "Completed"
                : "Failed"
            }
          />

          <MetricCard
            label="Risk Agent"
            value={
              report.risk_analysis
                ? "Completed"
                : "Failed"
            }
          />
        </div>
      </section>

      <ConflictWarnings
        conflicts={report.conflicts}
      />

      <SectionError message={historyError} />

      {stockData.length > 0 && (
        <StockCharts stockData={stockData} />
      )}

      <TechnicalAnalysis
        data={report.technical_analysis}
        stockData={stockData}
        error={errors.technical}
      />

      <FundamentalAnalysis
        data={report.fundamental_analysis}
        ticker={ticker}
        error={errors.fundamental}
      />

      <RiskAnalysis
        data={report.risk_analysis}
        error={errors.risk}
      />

      <NewsAnalysis
        data={report.news_analysis}
        error={errors.news}
      />

      {report.limitations?.length > 0 && (
        <section className="results-card">
          <h2>Report Limitations</h2>

          <ObservationList
            items={report.limitations}
          />
        </section>
      )}
    </div>
  );
}

function AuthScreen({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const handleSubmit = async (event) => {
    event.preventDefault();

    setLoading(true);
    setError("");
    setMessage("");

    try {
      const endpoint =
        mode === "login"
          ? "/api/auth/login"
          : "/api/auth/signup";

      const response = await fetch(
        `${API_BASE}${endpoint}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            email: email.trim().toLowerCase(),
            password,
          }),
        }
      );

      const data =
        await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Authentication failed."
        );
      }

      if (mode === "signup") {
        setMode("login");
        setPassword("");

        setMessage(
          "Account created successfully. Please log in."
        );

        return;
      }

      sessionStorage.setItem(
        "access_token",
        data.access_token
      );

      sessionStorage.setItem(
        "user_email",
        data.email
      );

      onLogin(data);
    } catch (err) {
      setError(
        err.message || "Unable to connect to the server."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-container">
      <section className="auth-card">
        <h1>Multi-Agent Stock Research Analyst</h1>

        <p className="section-description">
          Sign in or create an account to access
          your stock research dashboard.
        </p>

        <div className="auth-tabs">
          <button
            type="button"
            className={mode === "login" ? "active" : ""}
            onClick={() => {
              setMode("login");
              setError("");
              setMessage("");
            }}
          >
            Login
          </button>

          <button
            type="button"
            className={mode === "signup" ? "active" : ""}
            onClick={() => {
              setMode("signup");
              setError("");
              setMessage("");
            }}
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <label htmlFor="auth-email">
            Email Address
          </label>

          <input
            id="auth-email"
            type="email"
            value={email}
            onChange={(event) =>
              setEmail(event.target.value)
            }
            placeholder="Enter your email"
            autoComplete="email"
            required
          />

          <label htmlFor="auth-password">
            Password
          </label>

          <input
            id="auth-password"
            type="password"
            value={password}
            onChange={(event) =>
              setPassword(event.target.value)
            }
            placeholder="Enter your password"
            minLength={8}
            maxLength={128}
            autoComplete={
              mode === "login"
                ? "current-password"
                : "new-password"
            }
            required
          />

          {error && (
            <p className="error">{error}</p>
          )}

          {message && (
            <p className="success-message">
              {message}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
          >
            {loading
              ? "Please wait..."
              : mode === "login"
                ? "Login"
                : "Create Account"}
          </button>
        </form>

        <p className="auth-footer">
          Academic Stock Research Platform
        </p>
      </section>
    </main>
  );
}

function App() {
  const [isAuthenticated, setIsAuthenticated] =
    useState(
      Boolean(
        sessionStorage.getItem("access_token")
      )
    );

  const [userEmail, setUserEmail] = useState(
    sessionStorage.getItem("user_email") || ""
  );

  const [ticker, setTicker] = useState("");
  const [period, setPeriod] = useState("1y");

  const [researchHistory, setResearchHistory] =
    useState([]);

  const [historyError, setHistoryError] =
    useState("");

  const [historyLoading, setHistoryLoading] =
    useState(false);

  const [activeReport, setActiveReport] =
    useState(null);

  const [stockData, setStockData] =
    useState([]);

  const [stockHistoryError, setStockHistoryError] =
    useState("");

  const [loading, setLoading] =
    useState(false);

  const [error, setError] = useState("");

  const handleLogin = (data) => {
    setUserEmail(data.email);
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user_email");

    setIsAuthenticated(false);
    setUserEmail("");
    setResearchHistory([]);
    setActiveReport(null);
    setStockData([]);
  };

  const loadResearchHistory =
    useCallback(async () => {
      if (!isAuthenticated) return;

      try {
        const data = await fetchAPI(
          "/api/research?limit=20"
        );

        setResearchHistory(data);
        setHistoryError("");
      } catch (err) {
        setHistoryError(
          err.message ||
            "Unable to load research history."
        );
      }
    }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated) return;

    let cancelled = false;

    const loadHistory = async () => {
      await Promise.resolve();

      if (!cancelled) {
        await loadResearchHistory();
      }
    };

    loadHistory();

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated, loadResearchHistory]);

  const openSavedReport = async (item) => {
    setHistoryLoading(true);
    setHistoryError("");

    try {
      const data = await fetchAPI(
        `/api/research/${item.task_id}`
      );

      setStockData([]);
      setStockHistoryError("");

      setActiveReport({
        taskId: data.task_id,
        ticker: item.ticker,
        period: item.period,
        report: data.report,
        saved: true,
      });
    } catch (err) {
      setHistoryError(
        err.message ||
          "Unable to open the saved report."
      );
    } finally {
      setHistoryLoading(false);
    }
  };

  const searchStock = async (event) => {
    event.preventDefault();

    const symbol =
      ticker.trim().toUpperCase();

    if (!symbol) {
      setError("Please enter a stock ticker.");
      return;
    }

    setLoading(true);
    setError("");
    setActiveReport(null);
    setStockData([]);
    setStockHistoryError("");

    try {
      const [historyResult, researchResult] =
        await Promise.allSettled([
          fetchAPI(
            `/api/stocks/${encodeURIComponent(
              symbol
            )}/history?period=${period}`
          ),

          fetchAPI("/api/research", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
            },
            body: JSON.stringify({
              ticker: symbol,
              period,
            }),
          }),
        ]);

      if (researchResult.status === "rejected") {
        throw new Error(
          researchResult.reason.message ||
            "Research generation failed."
        );
      }

      const research = researchResult.value;

      if (historyResult.status === "fulfilled") {
        setStockData(
          historyResult.value.data || []
        );
      } else {
        setStockHistoryError(
          historyResult.reason.message ||
            "Unable to load historical stock data."
        );
      }

      setActiveReport({
        taskId: research.task_id,
        ticker: symbol,
        period,
        report: research.report,
        saved: false,
      });
    } catch (err) {
      setError(
        err.message ||
          "Unable to connect to the backend."
      );
    } finally {
      await loadResearchHistory();
      setLoading(false);
    }
  };

  if (!isAuthenticated) {
    return <AuthScreen onLogin={handleLogin} />;
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-content">
          <div>
            <h1>
              Multi-Agent Stock Research Analyst
            </h1>

            <p>
              Intelligent stock research, technical
              analysis and market insights in one
              platform.
            </p>
          </div>

          <div className="header-actions">
            <span className="header-label">
              AI RESEARCH PLATFORM
            </span>

            <div className="user-controls">
              <span className="user-email">
                {userEmail}
              </span>

              <button
                type="button"
                onClick={handleLogout}
              >
                Logout
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="container">
        <section className="search-card">
          <h2>Stock Research</h2>

          <p className="section-description">
            Enter an NSE stock ticker to generate a
            complete research report.
          </p>

          <form onSubmit={searchStock}>
            <input
              type="text"
              placeholder="Enter ticker (e.g. RELIANCE.NS)"
              value={ticker}
              onChange={(event) =>
                setTicker(event.target.value)
              }
              required
            />

            <select
              value={period}
              onChange={(event) =>
                setPeriod(event.target.value)
              }
            >
              <option value="1mo">1 Month</option>
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="2y">2 Years</option>
              <option value="5y">5 Years</option>
            </select>

            <button
              type="submit"
              disabled={loading || historyLoading}
            >
              {loading
                ? "Analyzing..."
                : "Analyze Stock"}
            </button>
          </form>

          {error && (
            <p className="error">{error}</p>
          )}

          {loading && (
            <p className="loading-message">
              Fetching stock data and running the
              research agents...
            </p>
          )}
        </section>

        <section className="results-card">
          <h2>Research History</h2>

          <p className="section-description">
            View previously generated research
            reports.
          </p>

          <SectionError message={historyError} />

          {historyLoading && (
            <p className="loading-message">
              Loading saved report...
            </p>
          )}

          {researchHistory.length === 0 ? (
            <p className="empty-message">
              No research history available.
            </p>
          ) : (
            <div className="table-container">
              <table>
                <thead>
                  <tr>
                    <th>Task ID</th>
                    <th>Ticker</th>
                    <th>Period</th>
                    <th>Status</th>
                    <th>Created Date</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>
                  {researchHistory.map((item) => (
                    <tr key={item.task_id}>
                      <td>{item.task_id}</td>
                      <td>{item.ticker}</td>
                      <td>{item.period}</td>
                      <td>{item.status}</td>

                      <td>
                        {item.created_at
                          ? new Date(
                              item.created_at
                            ).toLocaleString("en-IN")
                          : "N/A"}
                      </td>

                      <td>
                        <button
                          type="button"
                          disabled={
                            loading ||
                            historyLoading ||
                            ![
                              "completed",
                              "partial",
                            ].includes(item.status)
                          }
                          onClick={() =>
                            openSavedReport(item)
                          }
                        >
                          View Report
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {activeReport && !loading && (
          <ResearchDashboard
            key={activeReport.taskId}
            ticker={activeReport.ticker}
            period={activeReport.period}
            report={activeReport.report}
            taskId={activeReport.taskId}
            saved={activeReport.saved}
            stockData={stockData}
            historyError={stockHistoryError}
            onClose={() => {
              setActiveReport(null);
              setStockData([]);
            }}
          />
        )}
      </main>

      <footer className="footer">
        Multi-Agent Stock Research Analyst ·
        Academic Project
      </footer>
    </div>
  );
}

export default App;