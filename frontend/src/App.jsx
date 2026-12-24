
import { useEffect, useState } from "react";
import { Search, TrendingUp, RefreshCw } from "lucide-react";

import { lazy, Suspense } from "react";
const StockChart = lazy(() => import("./components/StockChart"));
import {
  API_BASE_URL,
  searchStocks,
  getHistoricalData,
} from "./services/marketApi";
import ResearchPanel from "./components/ResearchPanel";
import "./App.css";

async function fetchHistoricalData(stock, startDate, endDate, interval) {
  return getHistoricalData({
    symbol: stock.symbol,
    start: startDate,
    end: endDate,
    interval,
  });
}

function App() {
  if (import.meta.env.VITE_PREVIEW === "true") return <Preview />;
  return <Dashboard />;
}

function Preview() {
  const [sample, setSample] = useState(null);
  const [days, setDays] = useState(262);
  useEffect(() => {
    fetch("./sample.json").then(r => r.json()).then(setSample).catch(() => setSample(false));
  }, []);
  if (!sample) return <main className="dashboard">{sample === false ? "Reload to try again." : "Loading sample report..."}</main>;
  const {prices, report} = sample;
  const rows = prices.slice(-days);
  const change = 100 * (rows.at(-1).close / rows[0].close - 1);
  return <div className="app">
    <header className="topbar"><div className="brand"><TrendingUp/><h1>Stock Analyst</h1></div>
    <a style={{color:"#79d8ff"}} href="https://github.com/PrinceRajak911/multi-agent-stock-analyst">View source</a></header>
    <main className="dashboard">
      <section className="welcome-section"><p className="eyebrow">INTERACTIVE PREVIEW / 2024</p>
      <h2>Demo Labs · DEMO</h2><p className="welcome-description">Synthetic daily prices in USD. Explore the chart and download the sample report. Live search and Gemini are available in the full server version.</p></section>
      <section className="metrics-grid">
        <div className="metric-card"><p>Last close</p><h3>${rows.at(-1).close.toFixed(2)}</h3></div>
        <div className="metric-card"><p>Selected period change</p><h3>{change.toFixed(2)}%</h3></div>
        <div className="metric-card"><p>Annualized volatility</p><h3>{report.risk_assessment.annualized_volatility}%</h3></div>
      </section>
      <section className="chart-section">
      <label>Trading days <select style={{padding:8,margin:12}} value={days} onChange={e=>setDays(Number(e.target.value))}>{[30,90,180,262].map(n=><option key={n} value={n}>{n}</option>)}</select></label>
      <Suspense fallback="Loading chart..."><StockChart data={rows}/></Suspense></section>
      <section className="research-panel"><h2>Full-year research report</h2>
        {["fundamental","technical","news","risk"].map(key=><div className="report-section" key={key}><h4 style={{textTransform:"capitalize"}}>{key}</h4><p>{report.ai_analysis[key+"_interpretation"]}</p></div>)}
        <a className="research-button" style={{display:"inline-block"}} href="./Demo-Report.pdf" download>Download PDF</a>
      </section>
    </main></div>;
}

function Dashboard() {
  const [online, setOnline] = useState(null);
  useEffect(() => {
    async function check() {
      try {
        const response = await fetch(API_BASE_URL + "/health", { signal: AbortSignal.timeout(5000) });
        setOnline(response.ok && (await response.json()).status === "healthy");
      } catch {
        setOnline(false);
      }
    }
    check();
    const timer = window.setInterval(check, 30000);
    return () => window.clearInterval(timer);
  }, []);

  const [query, setQuery] = useState("Apple");
  const [stocks, setStocks] = useState([]);
  const [selectedStock, setSelectedStock] = useState(null);

  const [startDate, setStartDate] = useState(() => new Date(Date.now() - 365 * 86400000).toISOString().slice(0, 10));
  // The API excludes the end date. Include today's news by default.
  const [endDate, setEndDate] = useState(() => new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  const [interval, setInterval] = useState("1d");

  const [historicalData, setHistoricalData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSearch(event) {
    event.preventDefault();

    if (!query.trim()) {
      setError("Please enter a company name or stock symbol.");
      return;
    }

    setError("");
    setStocks([]);
    setSelectedStock(null);
    setHistoricalData([]);

    try {
      const results = await searchStocks(query.trim());
      setStocks(results);

      if (results.length === 0) {
        setError("No matching stocks found.");
      }
    } catch (err) {
      setError(err.message || "Stock search failed.");
    }
  }

  async function loadHistoricalData(stock) {
    if (!stock) return;

    setLoading(true);
    setError("");
    setHistoricalData([]);

    try {
      const result = await fetchHistoricalData(
        stock,
        startDate,
        endDate,
        interval
      );

      setHistoricalData(result.data || []);
    } catch (err) {
      setError(err.message || "Unable to load historical data.");
    } finally {
      setLoading(false);
    }
  }

  function selectStock(stock) {
    setSelectedStock(stock);
    setStocks([]);
  }

  useEffect(() => {
    if (!selectedStock) return;

    let cancelled = false;

    async function fetchSelectedStockData() {
      setLoading(true);
      setError("");
      setHistoricalData([]);

      try {
        const result = await fetchHistoricalData(
          selectedStock,
          startDate,
          endDate,
          interval
        );

        if (!cancelled) {
          setHistoricalData(result.data || []);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Unable to load historical data.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    fetchSelectedStockData();

    return () => {
      cancelled = true;
    };
  }, [selectedStock, startDate, endDate, interval]);

  const latestPrice =
    historicalData.length > 0
      ? historicalData[historicalData.length - 1].close
      : null;

  const firstPrice =
    historicalData.length > 0
      ? historicalData[0].close
      : null;

  const priceChange =
    latestPrice !== null && firstPrice !== null
      ? latestPrice - firstPrice
      : null;

  const percentageChange =
    firstPrice && priceChange !== null
      ? (priceChange / firstPrice) * 100
      : null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <TrendingUp size={24} />
          </div>

          <div>
            <h1>Stock Analyst</h1>
            <p>AI-Powered Market Research Platform</p>
          </div>
        </div>

        <div className="status">
          <span className="status-dot" style={{ background: online ? "#34d399" : "#f59e0b" }}></span>
          {online === null ? "Checking backend" : online ? "Backend connected" : "Backend offline"}
        </div>
      </header>

      <main className="dashboard">
        <section className="welcome-section">
          <p className="eyebrow">MARKET RESEARCH WORKSPACE</p>

          <h2>Explore the stock market</h2>

          <p className="welcome-description">
            Search a company and analyze its historical stock performance.
          </p>
        </section>

        <section className="search-section">
          <form className="search-form" onSubmit={handleSearch}>
            <Search size={20} />

            <input
              type="text"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search company or ticker symbol..."
            />

            <button type="submit">
              Search
            </button>
          </form>

          {stocks.length > 0 && (
            <div className="search-results">
              {stocks.map((stock) => (
                <button
                  key={`${stock.symbol}-${stock.exchange}`}
                  className="stock-result"
                  onClick={() => selectStock(stock)}
                >
                  <div>
                    <strong>{stock.symbol}</strong>
                    <span>{stock.company_name}</span>
                  </div>

                  <small>{stock.exchange}</small>
                </button>
              ))}
            </div>
          )}
        </section>

        {error && (
          <div className="error-message">
            {error}
          </div>
        )}

        {selectedStock && (
          <>
            <section className="stock-heading">
              <div>
                <p className="eyebrow">SELECTED COMPANY</p>

                <h2>{selectedStock.company_name}</h2>

                <p className="stock-symbol">
                  {selectedStock.symbol} · {selectedStock.exchange}
                </p>
              </div>

              <button
                className="refresh-button"
                onClick={() => loadHistoricalData(selectedStock)}
                disabled={loading}
              >
                <RefreshCw size={16} />
                Refresh
              </button>
            </section>

            <section className="metrics-grid">
              <div className="metric-card">
                <p>Latest close (quote currency)</p>

                <h3>
                  {latestPrice !== null
                    ? `${latestPrice.toFixed(2)}`
                    : "--"}
                </h3>
              </div>

              <div className="metric-card">
                <p>Price Change</p>

                <h3
                  className={
                    priceChange >= 0 ? "positive" : "negative"
                  }
                >
                  {priceChange !== null
                    ? `${priceChange >= 0 ? "+" : ""}${priceChange.toFixed(2)}`
                    : "--"}
                </h3>
              </div>

              <div className="metric-card">
                <p>Percentage Change</p>

                <h3
                  className={
                    percentageChange >= 0 ? "positive" : "negative"
                  }
                >
                  {percentageChange !== null
                    ? `${percentageChange >= 0 ? "+" : ""}${percentageChange.toFixed(2)}%`
                    : "--"}
                </h3>
              </div>

              <div className="metric-card">
                <p>Data Points</p>

                <h3>{historicalData.length}</h3>
              </div>
            </section>

            <section className="chart-card">
              <div className="chart-header">
                <div>
                  <h3>Historical Price Analysis</h3>
                  <p>Closing price over the selected period</p>
                </div>

                <select
                  value={interval}
                  onChange={(event) =>
                    setInterval(event.target.value)
                  }
                >
                  <option value="1d">Daily</option>
                  <option value="1wk">Weekly</option>
                  <option value="1mo">Monthly</option>
                </select>
              </div>

              <div className="date-filters">
                <label>
                  Start Date

                  <input
                    type="date"
                    value={startDate}
                    onChange={(event) =>
                      setStartDate(event.target.value)
                    }
                  />
                </label>

                <label>
                  End Date (exclusive)

                  <input
                    type="date"
                    value={endDate}
                    onChange={(event) =>
                      setEndDate(event.target.value)
                    }
                  />
                </label>
              </div>

              {loading ? (
                <div className="loading">
                  Loading historical stock data...
                </div>
              ) : (
                <Suspense fallback={<p>Loading chart...</p>}><StockChart data={historicalData} /></Suspense>
              )}
            </section>
            <ResearchPanel
              key={[selectedStock.symbol, startDate, endDate, interval].join(":")}
              initialSymbol={selectedStock.symbol}
              initialStart={startDate}
              initialEnd={endDate}
              initialInterval={interval}
            />
          </>
        )}

        {!selectedStock && !error && (
          <section className="empty-state">
            <TrendingUp size={42} />

            <h3>Start your stock research</h3>
            <button className="research-button" onClick={() => {
              setQuery("DEMO");
              selectStock({ symbol: "DEMO", company_name: "Demo Labs (synthetic)", exchange: "Simulation" });
            }}>Explore synthetic demo</button>

            <p>
              Search for Apple, Microsoft, Google, or another
              publicly traded company.
            </p>
          </section>
        )}

        <footer>
          <p>
            Multi-Agent Stock Analyst · Historical market data
          </p>

          <p>
            Market data is for research and educational purposes.
          </p>
        </footer>
      </main>
    </div>
  );
}

export default App;
