import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { INTELLIGENCE_PAGES } from "./intelligencePages.js";
import { apiRequest } from "./api.js";

const IntelligenceCenter = lazy(() => import("./IntelligenceCenter.jsx").then(
  (module) => ({ default: module.IntelligenceCenter }),
));

function BrandMark() {
  return (
    <svg className="brand-mark brand-mark-chart" viewBox="0 0 36 36" aria-hidden="true">
      <path d="M9 25h3v4H9zm7-7h3v11h-3zm7-5h3v16h-3z" fill="#63d6a1" />
      <path d="m8 20 7-6 5 3 8-8" fill="none" stroke="#fff" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" />
      <path d="M23 9h5v5" fill="none" stroke="#fff" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" />
    </svg>
  );
}

function App() {
  const [mode, setMode] = useState("register");
  const [user, setUser] = useState(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isRegister = mode === "register";

  useEffect(() => {
    apiRequest("/api/auth/me")
      .then((data) => setUser(data.user))
      .catch((requestError) => {
        if (requestError.status !== 401) {
          setError("Unable to connect to the server. Please try again.");
        }
      });
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    if (isRegister && password !== confirmPassword) {
      setError("Your passwords do not match.");
      return;
    }

    setBusy(true);
    try {
      const data = await apiRequest(
        isRegister ? "/api/auth/register" : "/api/auth/login",
        {
          method: "POST",
          body: JSON.stringify({ email, password }),
        },
      );
      setUser(data.user);
      setPassword("");
      setConfirmPassword("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setError("");
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
      setUser(null);
      setMode("login");
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  if (user) {
    return <ResearchWorkspace user={user} onLogout={handleLogout} error={error} />;
  }

  return (
    <main className="page-shell auth-page">
      <section className="story-panel">
        <div className="brand">
          <BrandMark />
          <span>stockResearch</span>
        </div>
        <div className="story-content">
          <p className="eyebrow">THINK CLEARER. INVEST SMARTER.</p>
          <h1>Make your next move a <em>well-informed</em> one.</h1>
          <p className="story-copy">
            A calm, focused home for the research behind your investing
            decisions.
          </p>
          <div className="market-card" aria-label="Market data illustration">
            <div className="market-card-head">
              <span>MARKET PULSE</span>
              <span className="live-dot">● &nbsp;RESEARCH</span>
            </div>
            <div className="chart-label">
              <div><strong>Research with perspective</strong><small>Every decision starts with a question.</small></div>
              <span className="chart-arrow">↗</span>
            </div>
            <svg className="chart" viewBox="0 0 480 116" role="img" aria-label="Decorative rising market chart">
              <defs>
                <linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0%" stopColor="#b6e4cc" stopOpacity=".42" />
                  <stop offset="100%" stopColor="#b6e4cc" stopOpacity="0" />
                </linearGradient>
              </defs>
              <path d="M0 94 C25 88 33 97 55 78 S87 85 105 65 S137 77 156 56 S186 68 206 48 S239 60 258 39 S289 53 310 33 S345 42 365 25 S399 37 419 18 S451 24 480 8 V116 H0Z" fill="url(#chartFill)" />
              <path d="M0 94 C25 88 33 97 55 78 S87 85 105 65 S137 77 156 56 S186 68 206 48 S239 60 258 39 S289 53 310 33 S345 42 365 25 S399 37 419 18 S451 24 480 8" fill="none" stroke="#52b788" strokeWidth="2.5" />
              <circle cx="419" cy="18" r="4" fill="#52b788" />
            </svg>
            <div className="chart-period"><span>Clarity over noise</span><span>Long-term mindset&nbsp; ↗</span></div>
          </div>
        </div>
        <div className="story-footer"><span>BUILT FOR THE CURIOUS INVESTOR</span><span>01 — 02</span></div>
      </section>

      <section className="form-panel">
        <div className="mobile-brand"><BrandMark /><span>stockResearch</span></div>
        <div className="auth-card">
          <div className="auth-heading">
            <p className="eyebrow">{isRegister ? "GET STARTED" : "WELCOME BACK"}</p>
            <h2>{isRegister ? "Create your account" : "Sign in to your account"}</h2>
            <p>{isRegister ? "A more thoughtful way to follow the market starts here." : "Pick up right where your research left off."}</p>
          </div>

          <div className="mode-switch" role="tablist" aria-label="Account action">
            <button type="button" role="tab" aria-selected={isRegister} className={isRegister ? "active" : ""} onClick={() => { setMode("register"); setError(""); }}>Create account</button>
            <button type="button" role="tab" aria-selected={!isRegister} className={!isRegister ? "active" : ""} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
          </div>

          <form onSubmit={handleSubmit}>
            <label htmlFor="email">Email address</label>
            <input id="email" type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(event) => setEmail(event.target.value)} required maxLength={254} />

            <div className="password-label">
              <label htmlFor="password">Password</label>
              {!isRegister && <span>At least 8 characters</span>}
            </div>
            <input id="password" type="password" autoComplete={isRegister ? "new-password" : "current-password"} placeholder="Enter your password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} maxLength={128} />

            {isRegister && (
              <>
                <label htmlFor="confirm-password">Confirm password</label>
                <input id="confirm-password" type="password" autoComplete="new-password" placeholder="Re-enter your password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required minLength={8} maxLength={128} />
              </>
            )}

            {error && <div className="error-message" role="alert">{error}</div>}
            <button className="primary-button" type="submit" disabled={busy}>
              {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
              {!busy && <span aria-hidden="true">→</span>}
            </button>
          </form>

          <div className="auth-security-note">
            <span aria-hidden="true">✓</span>
            <p>Your account and research stay private. Passwords are securely protected.</p>
          </div>

          <p className="switch-prompt">
            {isRegister ? "Already have an account?" : "New to stockResearch?"}{" "}
            <button type="button" onClick={() => { setMode(isRegister ? "login" : "register"); setError(""); }}>
              {isRegister ? "Sign in" : "Create an account"}
            </button>
          </p>
        </div>
        <p className="form-footer">Your research journey, thoughtfully organized.</p>
      </section>
    </main>
  );
}

function ResearchWorkspace({ user, onLogout, error: accountError }) {
  const [activePage, setActivePage] = useState("overview");
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem("stock-research-theme") || "light";
    } catch {
      return "light";
    }
  });
  const [symbolInput, setSymbolInput] = useState("AAPL");
  const [symbol, setSymbol] = useState("AAPL");
  const [stockMatches, setStockMatches] = useState([]);
  const [searchingStocks, setSearchingStocks] = useState(false);
  const [stockSearchError, setStockSearchError] = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const [agentResults, setAgentResults] = useState(null);
  const [researchHistory, setResearchHistory] = useState([]);
  const [historyError, setHistoryError] = useState("");
  const [savedStocks, setSavedStocks] = useState([]);
  const [savedStocksError, setSavedStocksError] = useState("");
  const [savingStock, setSavingStock] = useState(false);
  const [loading, setLoading] = useState(true);
  const [researchError, setResearchError] = useState("");
  const [showSma20, setShowSma20] = useState(true);
  const [showSma50, setShowSma50] = useState(true);
  const [showEma12, setShowEma12] = useState(false);
  const [showEma26, setShowEma26] = useState(false);
  const [priceChartType, setPriceChartType] = useState("line");
  const [refreshKey, setRefreshKey] = useState(0);
  const [researchNotes, setResearchNotes] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("stock-research-notes") || "{}");
    } catch {
      return {};
    }
  });
  const skipResearchFetch = useRef(false);

  useEffect(() => {
    if (skipResearchFetch.current) {
      skipResearchFetch.current = false;
      return undefined;
    }
    let active = true;
    apiRequest("/api/research/history?limit=5")
      .then((history) => {
        if (active) {
          setResearchHistory(history);
          setHistoryError("");
        }
      })
      .catch((historyRequestError) => {
        if (active) setHistoryError(historyRequestError.message);
      });
    apiRequest("/api/stocks/saved")
      .then((stocks) => {
        if (active) {
          setSavedStocks(stocks);
          setSavedStocksError("");
        }
      })
      .catch((savedRequestError) => {
        if (active) setSavedStocksError(savedRequestError.message);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const query = symbolInput.trim();
    if (!searchActive || !query) {
      setStockMatches([]);
      setStockSearchError("");
      setSearchingStocks(false);
      return undefined;
    }

    let active = true;
    const timer = window.setTimeout(() => {
      setSearchingStocks(true);
      apiRequest(`/api/stocks/search?q=${encodeURIComponent(query)}`)
        .then((response) => {
          if (active) {
            setStockMatches(response.results);
            setStockSearchError("");
          }
        })
        .catch((searchError) => {
          if (active) {
            setStockMatches([]);
            setStockSearchError(searchError.message);
          }
        })
        .finally(() => {
          if (active) setSearchingStocks(false);
        });
    }, 300);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [symbolInput, searchActive]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setResearchError("");
    const body = JSON.stringify({ symbol });
    apiRequest("/api/research", { method: "POST", body })
      .then((report) => {
        if (active) {
          setAgentResults({
            fundamental: report.fundamental,
            technical: report.technical,
            news: report.news,
            risk: report.risk,
            report,
          });
          apiRequest("/api/research/history?limit=5")
            .then((history) => {
              if (active) {
                setResearchHistory(history);
                setHistoryError("");
              }
            })
            .catch((historyRequestError) => {
              if (active) setHistoryError(historyRequestError.message);
            });
        }
      })
      .catch((requestError) => {
        if (active) {
          setResearchError(
            requestError.status === 401
              ? "Your session has expired. Sign in again to continue."
              : requestError.message,
          );
          setAgentResults(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [symbol, refreshKey]);

  useEffect(() => {
    try {
      localStorage.setItem("stock-research-notes", JSON.stringify(researchNotes));
    } catch {
      // Browser storage can be unavailable in private or restricted contexts.
    }
  }, [researchNotes]);

  useEffect(() => {
    try {
      localStorage.setItem("stock-research-theme", theme);
    } catch {
      // Browser storage can be unavailable in private or restricted contexts.
    }
  }, [theme]);

  useEffect(() => {
    function focusTickerSearch(event) {
      if (
        event.key === "/" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)
      ) {
        event.preventDefault();
        document.getElementById("ticker")?.focus();
      }
    }
    window.addEventListener("keydown", focusTickerSearch);
    return () => window.removeEventListener("keydown", focusTickerSearch);
  }, []);

  function chooseStock(stock) {
    setActivePage("overview");
    setSymbolInput(stock.symbol);
    setSymbol(stock.symbol);
    setStockMatches([]);
    setStockSearchError("");
    setSearchActive(false);
    setResearchError("");
  }

  async function handleSearch(event) {
    event.preventDefault();
    const query = symbolInput.trim();
    if (!query) {
      setResearchError("Enter a company name or ticker to search.");
      return;
    }

    setSearchActive(true);
    setSearchingStocks(true);
    setStockSearchError("");
    try {
      const response = await apiRequest(`/api/stocks/search?q=${encodeURIComponent(query)}`);
      setStockMatches(response.results);
      const exactTicker = response.results.find(
        (stock) => stock.symbol.toUpperCase() === query.toUpperCase(),
      );
      if (exactTicker) {
        chooseStock(exactTicker);
      } else if (response.results.length === 1) {
        chooseStock(response.results[0]);
      } else if (response.results.length === 0) {
        if (/^[A-Za-z0-9.^=-]{1,15}$/.test(query)) {
          chooseStock({ symbol: query.toUpperCase() });
        } else {
          setStockSearchError(`No matching listed companies found for “${query}”. Try another name or ticker.`);
        }
      }
    } catch (searchError) {
      setStockSearchError(searchError.message);
    } finally {
      setSearchingStocks(false);
    }
  }

  async function toggleSavedStock() {
    const alreadySaved = savedStocks.some((stock) => stock.symbol === symbol);
    setSavingStock(true);
    setSavedStocksError("");
    try {
      if (alreadySaved) {
        await apiRequest(`/api/stocks/saved/${encodeURIComponent(symbol)}`, { method: "DELETE" });
        setSavedStocks((stocks) => stocks.filter((stock) => stock.symbol !== symbol));
      } else {
        const saved = await apiRequest("/api/stocks/saved", {
          method: "POST",
          body: JSON.stringify({ symbol }),
        });
        setSavedStocks((stocks) => [saved, ...stocks.filter((stock) => stock.symbol !== symbol)]);
      }
    } catch (saveError) {
      setSavedStocksError(saveError.message);
    } finally {
      setSavingStock(false);
    }
  }

  async function openPreviousReport(item) {
    if (item.status !== "completed") return;
    setActivePage("overview");
    setLoading(true);
    setResearchError("");
    try {
      const report = await apiRequest(`/api/research/reports/${item.task_id}`);
      setAgentResults({
        fundamental: report.fundamental,
        technical: report.technical,
        news: report.news,
        risk: report.risk,
        report,
      });
      if (report.symbol !== symbol) skipResearchFetch.current = true;
      setSymbol(report.symbol);
      setSymbolInput(report.symbol);
      window.location.hash = "report";
      window.setTimeout(() => document.getElementById("report")?.scrollIntoView({ behavior: "smooth" }), 0);
    } catch (reportError) {
      setResearchError(reportError.message);
    } finally {
      setLoading(false);
    }
  }

  const fundamental = agentResults?.fundamental;
  const technical = agentResults?.technical;
  const news = agentResults?.news;
  const risk = agentResults?.risk;
  const latest = technical?.indicators.at(-1);
  const previous = technical?.indicators.at(-2);
  const priceChangePercent = fundamental && previous?.close
    ? ((fundamental.price - previous.close) / previous.close) * 100
    : 0;
  const changeIsPositive = priceChangePercent >= 0;
  const isSaved = savedStocks.some((stock) => stock.symbol === symbol);
  const hasCandles = Boolean(technical?.indicators.some(
    (point) => point.open != null && point.high != null && point.low != null,
  ));
  const watchSymbols = Array.from(new Set([
    ...savedStocks.map((stock) => stock.symbol),
    "AAPL",
    "MSFT",
    "NVDA",
    "TSLA",
  ]));
  const researchPulse = useMemo(() => {
    if (!fundamental || !technical || !news || !risk) return null;
    const trend = technical.trend.toLowerCase();
    const trendScore = trend.includes("bullish") ? 100 : trend.includes("bearish") ? 25 : 50;
    const ratios = fundamental.ratios;
    const fundamentalChecks = [
      [ratios.profit_margin, ratios.profit_margin != null && ratios.profit_margin > 0],
      [ratios.revenue_growth, ratios.revenue_growth != null && ratios.revenue_growth > 0],
      [ratios.earnings_growth, ratios.earnings_growth != null && ratios.earnings_growth > 0],
      [ratios.debt_to_equity, ratios.debt_to_equity != null && ratios.debt_to_equity < 1],
      [ratios.current_ratio, ratios.current_ratio != null && ratios.current_ratio >= 1],
    ];
    const availableFundamentalChecks = fundamentalChecks.filter(([value]) => value != null);
    const fundamentalScore = availableFundamentalChecks.length
      ? (availableFundamentalChecks.filter(([, favorable]) => favorable).length / availableFundamentalChecks.length) * 100
      : 50;
    const sentiment = news.sentiment.toLowerCase();
    const newsScore = sentiment.includes("positive") ? 100 : sentiment.includes("negative") ? 35 : 60;
    const riskLevel = risk.risk_level.toLowerCase();
    const riskScore = riskLevel.includes("low") ? 100 : riskLevel.includes("moderate") ? 65 : riskLevel.includes("high") ? 35 : 50;
    const score = Math.round(
      trendScore * 0.3
      + fundamentalScore * 0.3
      + newsScore * 0.2
      + riskScore * 0.2,
    );
    return {
      score,
      label: score >= 75 ? "Constructive" : score >= 55 ? "Mixed" : "Cautious",
      trend,
      fundamentalScore: Math.round(fundamentalScore),
      newsScore,
      riskScore,
    };
  }, [fundamental, news, risk, technical]);
  const currentNote = researchNotes[symbol] || "";

  if (activePage !== "overview") {
    return (
      <Suspense fallback={<main className="intelligence-state">Loading research workspace…</main>}>
        <IntelligenceCenter
          activePage={activePage}
          symbol={symbol}
          report={agentResults?.report}
          theme={theme}
          user={user}
          onNavigate={setActivePage}
          onOpenReport={openPreviousReport}
          onLogout={onLogout}
          onToggleTheme={() => setTheme((currentTheme) => currentTheme === "light" ? "dark" : "light")}
        />
      </Suspense>
    );
  }

  return (
    <main className={`research-shell market-terminal theme-${theme}`}>
      <aside className="sidebar">
        <a className="workspace-brand" href="#overview" aria-label="stockResearch home">
          <BrandMark />
        </a>
        <nav className="sidebar-nav" aria-label="Workspace navigation">
          <a className="active" href="#overview" aria-label="Overview" title="Overview"><span>▦</span><small>Home</small></a>
          <a href="#analysis" aria-label="Analysis" title="Analysis"><span>◫</span><small>Analysis</small></a>
          <a href="#technical" aria-label="Charts" title="Charts"><span>⌁</span><small>Charts</small></a>
          <a href="#news" aria-label="News" title="News"><span>◷</span><small>News</small></a>
          <a href="#report" aria-label="Research report" title="Research report"><span>▤</span><small>Report</small></a>
        </nav>
        <div className="sidebar-user">
          <button
            type="button"
            className="theme-toggle"
            onClick={() => setTheme((currentTheme) => currentTheme === "light" ? "dark" : "light")}
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
          >
            <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span>
            <small>{theme === "light" ? "Dark" : "Light"}</small>
          </button>
          <div className="user-avatar">{user.email.slice(0, 1).toUpperCase()}</div>
          <button type="button" className="logout-button" onClick={onLogout} aria-label="Sign out" title="Sign out">↗</button>
        </div>
      </aside>

      <section className="workspace-main" id="overview">
        <header className="workspace-header">
          <div className="terminal-company-title">
            <p className="eyebrow"><span className="market-status"><i /> MARKET DASHBOARD</span></p>
            <h1>{fundamental?.company_name || "Markets"}<span className="heading-period">.</span></h1>
            <p className="workspace-subtitle">
              {fundamental
                ? `${fundamental.exchange || "Listed company"} · ${fundamental.symbol}${fundamental.sector ? ` · ${fundamental.sector}` : ""}`
                : "Stocks · Market data · Company research"}
            </p>
          </div>
          <div className="header-actions">
            <form className="ticker-search" onSubmit={handleSearch}>
              <label htmlFor="ticker">Search any company or ticker</label>
              <div className="ticker-search-wrap">
                <div className="ticker-control">
                  <span>⌕</span>
                  <input
                    id="ticker"
                    value={symbolInput}
                    onFocus={() => setSearchActive(true)}
                    onChange={(event) => {
                      setSearchActive(true);
                      setSymbolInput(event.target.value);
                      setStockMatches([]);
                      setStockSearchError("");
                    }}
                    aria-label="Company name or ticker"
                    aria-autocomplete="list"
                    aria-controls="stock-search-results"
                    aria-expanded={stockMatches.length > 0}
                    maxLength={80}
                    placeholder="Company name or ticker (e.g. Apple)"
                    autoComplete="off"
                  />
                  <button type="submit" disabled={loading || searchingStocks}>
                    {searchingStocks ? "Searching" : "Analyze"} <span>→</span>
                  </button>
                </div>
                {stockMatches.length > 0 && (
                  <div className="stock-search-results" id="stock-search-results" role="listbox" aria-label="Company search results">
                    {stockMatches.map((stock) => (
                      <button
                        type="button"
                        role="option"
                        aria-selected="false"
                        className="stock-search-option"
                        key={`${stock.symbol}-${stock.exchange || ""}`}
                        onClick={() => chooseStock(stock)}
                      >
                        <span className="stock-search-symbol">{stock.symbol}</span>
                        <span className="stock-search-description">
                          <strong>{stock.name}</strong>
                          <small>{[stock.exchange, stock.quote_type].filter(Boolean).join(" · ")}</small>
                        </span>
                        <span className="stock-search-arrow">↗</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </form>
            <button className="refresh-button" type="button" disabled={loading} onClick={() => setRefreshKey((key) => key + 1)} aria-label="Refresh market data">
              <span className={loading ? "refresh-icon spinning" : "refresh-icon"}>↻</span>
              <span>{loading ? "Loading" : "Refresh"}</span>
            </button>
          </div>
        </header>
        {fundamental && (
          <div className="terminal-quote-strip">
            <span className="terminal-quote-symbol">{fundamental.symbol}</span>
            <strong>{formatCurrency(fundamental.price, fundamental.currency)}</strong>
            <span className={`terminal-quote-change ${changeIsPositive ? "positive" : "negative"}`}>
              {changeIsPositive ? "▲" : "▼"} {formatPercent(priceChangePercent)}
            </span>
            <span className="terminal-quote-source">Daily close · {technical.sources[0]?.published_at ? formatDate(technical.sources[0].published_at) : "Market data"}</span>
            <button
              type="button"
              className={`save-stock-button${isSaved ? " saved" : ""}`}
              onClick={toggleSavedStock}
              disabled={savingStock}
              aria-pressed={isSaved}
              aria-label={isSaved ? `Remove ${symbol} from saved stocks` : `Save ${symbol}`}
            >
              <span aria-hidden="true">{isSaved ? "★" : "☆"}</span>
              {savingStock ? "Saving…" : isSaved ? "Saved" : "Save stock"}
            </button>
          </div>
        )}
        <nav className="terminal-tabs" aria-label="Company research sections">
          <a className="active" href="#overview">Overview</a>
          <a href="#fundamental">Fundamentals</a>
          <a href="#analysis">Charts &amp; analysis</a>
          <a href="#news">News</a>
          <a href="#report">Research report</a>
        </nav>
        <nav className="intelligence-nav intelligence-nav--overview" aria-label="Market intelligence pages">
          {INTELLIGENCE_PAGES.filter((page) => page.id !== "overview").map((page) => (
            <button type="button" key={page.id} onClick={() => setActivePage(page.id)}>
              {page.label}
            </button>
          ))}
        </nav>
        {stockSearchError && <p className="stock-search-error" role="status">{stockSearchError}</p>}
        <section className="market-watchlist" aria-label="Quick ticker watchlist">
          <div className="watchlist-heading">
            <div><span className="watchlist-mark">☆</span><strong>Market watch</strong><small>Quick access</small></div>
            <span className="watchlist-data-note">
              {savedStocks.length ? `${savedStocks.length} saved · ` : ""}Daily market data · not live
            </span>
          </div>
          <div className="watchlist-tickers">
            {watchSymbols.map((ticker) => (
              <button
                type="button"
                key={ticker}
                className={`watchlist-ticker${symbol === ticker ? " selected" : ""}`}
                aria-pressed={symbol === ticker}
                onClick={() => chooseStock({ symbol: ticker })}
              >
                <span className="watchlist-ticker-symbol">{ticker}</span>
                <span className="watchlist-ticker-action">
                  {savedStocks.some((stock) => stock.symbol === ticker) ? "Saved" : symbol === ticker ? "Selected" : "View quote"}
                  <i>↗</i>
                </span>
              </button>
            ))}
          </div>
          {savedStocksError && <p className="watchlist-error" role="status">Saved stocks unavailable: {savedStocksError}</p>}
        </section>

        {accountError && <div className="error-message" role="alert">{accountError}</div>}
        {researchError && (
          <section className="market-data-empty" role="alert" aria-labelledby="market-data-error-title">
            <div className="empty-chart-icon" aria-hidden="true">
              <span>↗</span><i /><i /><i /><i /><i />
            </div>
            <div className="market-data-empty-copy">
              <p className="eyebrow">QUOTE UNAVAILABLE</p>
              <h2 id="market-data-error-title">We couldn’t load {symbol} market data</h2>
              <p>{researchError}</p>
              <small>No prices or chart values are shown until verified market data is available.</small>
            </div>
            <button type="button" className="empty-retry-button" onClick={() => setRefreshKey((key) => key + 1)} disabled={loading}>
              <span aria-hidden="true">↻</span> Retry quote
            </button>
          </section>
        )}
        {loading && (
          <div className="loading-panel" role="status">
            <span className="loading-spinner" />
            <div><strong>Researching {symbol}</strong><p>Gathering market data and running the analysis agents…</p></div>
          </div>
        )}
        {agentResults && !loading && (
          <>
            <section className="market-overview">
              <article className="company-summary terminal-company-overview">
                <div className="overview-title-row">
                  <div className="company-avatar">{fundamental.symbol.slice(0, 1)}</div>
                  <div>
                    <p className="eyebrow">COMPANY OVERVIEW</p>
                    <div className="company-name-row"><h2>{fundamental.company_name}</h2><span className="ticker-pill">{fundamental.symbol}</span></div>
                  </div>
                </div>
                <p className="company-description">
                  {fundamental.description || `${fundamental.company_name} is listed on ${fundamental.exchange || "the market"}${fundamental.sector ? ` in the ${fundamental.sector} sector` : ""}. Review company fundamentals, price history and reported news below.`}
                </p>
                <div className="overview-facts">
                  <Metric label="Sector" value={fundamental.sector || "Not reported"} />
                  <Metric label="Industry" value={fundamental.industry || "Not reported"} />
                  <Metric label="Market cap" value={formatLarge(fundamental.market_cap, fundamental.currency)} />
                  <Metric label="Trailing P/E" value={formatNumber(fundamental.ratios.trailing_pe)} />
                  <Metric label="Forward P/E" value={formatNumber(fundamental.ratios.forward_pe)} />
                  <Metric label="Return on equity" value={fundamental.ratios.return_on_equity == null ? "—" : `${(fundamental.ratios.return_on_equity * 100).toFixed(1)}%`} />
                </div>
                <div className="data-timestamp">
                  <span><i /> Provider snapshot · {formatDate(fundamental.generated_at)}</span>
                  {technical.sources[0]?.published_at && <span>Latest trading day · {formatDate(technical.sources[0].published_at)}</span>}
                </div>
              </article>

              <section className="panel chart-panel terminal-price-panel" aria-labelledby="price-chart-title">
                <div className="panel-heading">
                  <div>
                    <p className="eyebrow">PRICE PERFORMANCE</p>
                    <h2 id="price-chart-title">One-year price history</h2>
                    <div className="terminal-chart-quote">
                      <strong>{formatCurrency(fundamental.price, fundamental.currency)}</strong>
                      <span className={changeIsPositive ? "positive" : "negative"}>
                        {changeIsPositive ? "▲" : "▼"} {formatPercent(priceChangePercent)} latest session
                      </span>
                    </div>
                  </div>
                  <div className="terminal-chart-controls">
                    <div className="chart-type-switch" role="group" aria-label="Price chart type">
                      <button type="button" className={priceChartType === "line" ? "active" : ""} aria-pressed={priceChartType === "line"} onClick={() => setPriceChartType("line")}>Line</button>
                      <button type="button" className={priceChartType === "candles" ? "active" : ""} aria-pressed={priceChartType === "candles"} disabled={!hasCandles} onClick={() => setPriceChartType("candles")}>Candles</button>
                    </div>
                    <span className="terminal-chart-period">1Y · DAILY</span>
                  </div>
                </div>
                <div className="terminal-chart-legend chart-legend">
                  <span><i className="legend-price" /> Price</span>
                  <label><input type="checkbox" checked={showSma20} onChange={(event) => setShowSma20(event.target.checked)} /><i className="legend-sma20" /> SMA 20</label>
                  <label><input type="checkbox" checked={showSma50} onChange={(event) => setShowSma50(event.target.checked)} /><i className="legend-sma50" /> SMA 50</label>
                  <label><input type="checkbox" checked={showEma12} onChange={(event) => setShowEma12(event.target.checked)} /><i className="legend-ema12" /> EMA 12</label>
                  <label><input type="checkbox" checked={showEma26} onChange={(event) => setShowEma26(event.target.checked)} /><i className="legend-ema26" /> EMA 26</label>
                </div>
                <PriceChart
                  points={technical.indicators}
                  currency={fundamental.currency}
                  showSma20={showSma20}
                  showSma50={showSma50}
                  showEma12={showEma12}
                  showEma26={showEma26}
                  chartType={priceChartType}
                />
                <div className="chart-footnote">{priceChartType === "candles" ? "Daily adjusted OHLC · Historical data, not a live quote" : "Adjusted daily close · Historical data, not a live quote"}</div>
              </section>
            </section>

            {researchPulse && (
              <section className="research-pulse" aria-labelledby="research-pulse-title">
                <div className="pulse-score">
                  <div className="pulse-score-ring" style={{ "--pulse-score": `${researchPulse.score * 3.6}deg` }}>
                    <span>{researchPulse.score}</span>
                    <small>/100</small>
                  </div>
                  <div>
                    <p className="eyebrow">RESEARCH PULSE</p>
                    <h2 id="research-pulse-title">{researchPulse.label} signal balance</h2>
                    <p>A transparent snapshot of available technical, fundamental, news and risk data.</p>
                  </div>
                </div>
                <div className="pulse-breakdown">
                  <span><small>Technical</small><strong>{researchPulse.trend}</strong></span>
                  <span><small>Fundamentals</small><strong>{researchPulse.fundamentalScore}% favorable</strong></span>
                  <span><small>News</small><strong>{researchPulse.newsScore}% positive balance</strong></span>
                  <span><small>Risk</small><strong>{researchPulse.riskScore}% resilience</strong></span>
                </div>
                <p className="pulse-disclaimer">A data-summary tool, not an investment recommendation.</p>
              </section>
            )}

            <section className="analysis-section" id="analysis">
              <div className="section-heading">
                <div><p className="eyebrow">RESEARCH &amp; INDICATORS</p><h2>Company analysis</h2></div>
                <span className="agent-status"><i /> Updated {formatDate(fundamental.generated_at)}</span>
              </div>
              <section className="annual-indicators" aria-labelledby="annual-indicators-title">
                <div className="annual-indicators-heading">
                  <div>
                    <p className="eyebrow">ONE-YEAR INDICATORS</p>
                    <h2 id="annual-indicators-title">Momentum &amp; trend</h2>
                    <p>Daily RSI and MACD calculated across available price history.</p>
                  </div>
                  <span>{technical.indicators.length} trading sessions</span>
                </div>
                <div className="indicator-charts">
                  <IndicatorChart points={technical.indicators} type="rsi" />
                  <IndicatorChart points={technical.indicators} type="macd" />
                </div>
                <p className="chart-footnote">
                  RSI reference levels and MACD are historical indicators, not predictions or trading instructions.
                </p>
              </section>

              <div className="agent-grid">
                <FundamentalCard analysis={fundamental} />
                <TechnicalCard analysis={technical} latest={latest} />
                <RiskCard analysis={risk} />
                <NewsCard analysis={news} />
              </div>
            </section>

            <ResearchReportPanel report={agentResults.report} />
            <ResearchNotebook
              symbol={symbol}
              value={currentNote}
              onChange={(value) => setResearchNotes((notes) => ({ ...notes, [symbol]: value }))}
            />
            <ResearchHistory history={researchHistory} error={historyError} onSelect={openPreviousReport} />

            <footer className="workspace-footer">
              <span>Data: Yahoo Finance · Calculations are historical and informational only.</span>
              <span>Updated {formatDate(fundamental.generated_at)}</span>
            </footer>
          </>
        )}
      </section>
    </main>
  );
}

function WorkflowStatus({ report }) {
  const steps = [
    ["01", "Fundamentals", "Ratios & financials"],
    ["02", "Technical", "Price indicators"],
    ["03", "News & sentiment", `${report.news.articles.length} linked articles`],
    ["04", "Risk", `${report.risk.risk_level} historical risk`],
  ];
  return (
    <section className="workflow-panel" aria-label="Research workflow status">
      <div className="workflow-heading">
        <div><p className="eyebrow">YOUR RESEARCH, STEP BY STEP</p><h2>Analysis overview</h2></div>
        <span className="workflow-complete"><i /> Ready</span>
      </div>
      <div className="workflow-steps">
        {steps.map(([number, title, detail]) => (
          <div className="workflow-step" key={title}>
            <span className="workflow-check" aria-hidden="true">✓</span>
            <div><span className="workflow-step-number">{number}</span><strong>{title}</strong><small>{detail}</small></div>
          </div>
        ))}
        <div className="workflow-connector" aria-hidden="true">→</div>
        <div className="workflow-step workflow-supervisor">
          <span className="workflow-check" aria-hidden="true">✓</span>
          <div><span className="workflow-step-number">05</span><strong>Supervisor</strong><small>Conflicts &amp; report</small></div>
        </div>
      </div>
    </section>
  );
}

function downloadResearchReport(report) {
  const { fundamental, technical, news, risk } = report;
  const latest = technical.indicators.at(-1);
  const asPercent = (value) => value == null ? "Not reported" : `${(value * 100).toFixed(1)}%`;
  const asNumber = (value, decimals = 2) => value == null ? "Not reported" : Number(value).toFixed(decimals);
  const list = (items, fallback) => (items.length ? items : [fallback]).map((item) => `- ${item}`).join("\n");
  const sources = report.sources
    .filter((source) => source.url)
    .map((source) => `- [${source.source}](${source.url})${source.published_at ? ` · ${formatDate(source.published_at)}` : ""}`)
    .join("\n");
  const content = [
    `# ${fundamental.company_name} (${report.symbol}) — Research report`,
    "",
    `Generated: ${formatDate(report.generated_at)}`,
    "",
    `> **${report.overall_assessment}**`,
    "",
    report.executive_summary,
    "",
    "## Market snapshot",
    `- Latest close: ${formatCurrency(fundamental.price, fundamental.currency)}`,
    `- Exchange: ${fundamental.exchange || "Not reported"}`,
    `- Sector: ${fundamental.sector || "Not reported"}`,
    `- Market capitalization: ${formatLarge(fundamental.market_cap, fundamental.currency)}`,
    "",
    "## Fundamental analysis",
    fundamental.conclusion || fundamental.summary,
    "",
    `- Trailing P/E: ${asNumber(fundamental.ratios.trailing_pe)}`,
    `- Forward P/E: ${asNumber(fundamental.ratios.forward_pe)}`,
    `- Return on equity: ${asPercent(fundamental.ratios.return_on_equity)}`,
    `- Profit margin: ${asPercent(fundamental.ratios.profit_margin)}`,
    `- Revenue growth: ${asPercent(fundamental.ratios.revenue_growth)}`,
    "",
    "### Strengths",
    list(fundamental.strengths, "No clear strengths in available data."),
    "",
    "### Areas to review",
    list(fundamental.weaknesses, "No flagged weaknesses in available data."),
    "",
    "## Technical analysis",
    technical.conclusion || technical.summary,
    "",
    `- Trend: ${technical.trend}`,
    `- Latest RSI (14): ${asNumber(latest?.rsi_14, 1)}`,
    `- Latest MACD: ${asNumber(latest?.macd, 3)}`,
    "",
    list(technical.conditions, "No additional technical conditions reported."),
    "",
    "## Risk assessment",
    risk.summary,
    "",
    `- Risk level: ${risk.risk_level}`,
    `- Annualized volatility: ${asPercent(risk.metrics.annualized_volatility)}`,
    `- Maximum drawdown: ${asPercent(risk.metrics.max_drawdown)}`,
    `- Daily VaR (95%): ${asPercent(risk.metrics.daily_var_95)}`,
    `- Beta vs SPY: ${asNumber(risk.metrics.beta)}`,
    "",
    "## News and sentiment",
    news.summary,
    "",
    `Sentiment: **${news.sentiment}** · score ${asNumber(news.sentiment_score)}`,
    "",
    news.articles.length
      ? news.articles.map((article) => `- [${article.title}](${article.url}) · ${article.source} · ${formatDate(article.published_at)} · ${article.sentiment}`).join("\n")
      : "No linked news articles were available.",
    "",
    ...(report.conflicting_findings.length ? ["## Signals to reconcile", list(report.conflicting_findings, "") , ""] : []),
    "## Sources",
    sources || "No linked sources were available.",
    "",
    "## Data limitations",
    list(report.limitations, "No additional data limitations were reported."),
    "",
    "---",
    "Historical market information is for research purposes only and is not investment advice.",
  ].join("\n");
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const safeSymbol = report.symbol.replace(/[^A-Za-z0-9._-]/g, "_");
  link.href = url;
  link.download = `${safeSymbol}-research-report.md`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ResearchReportPanel({ report }) {
  const ratios = report.fundamental.ratios;
  const latest = report.technical.indicators.at(-1);
  const formatRatioPercent = (value) => value == null ? "—" : `${(value * 100).toFixed(1)}%`;
  const newsSources = report.sources
    .filter((source) => source.url)
    .slice(0, 5);
  const [copyStatus, setCopyStatus] = useState("");
  async function copyExecutiveSummary() {
    const summary = `${report.symbol}: ${report.overall_assessment}\n\n${report.executive_summary}`;
    try {
      await navigator.clipboard.writeText(summary);
      setCopyStatus("Copied");
      window.setTimeout(() => setCopyStatus(""), 1800);
    } catch {
      setCopyStatus("Copy failed");
    }
  }
  return (
    <section className="research-report" id="report" aria-labelledby="report-title">
      <div className="report-header">
        <div>
          <p className="eyebrow">THE BIG PICTURE</p>
          <h2 id="report-title">Your research summary</h2>
          <p>Company overview for {report.symbol}</p>
        </div>
        <div className="report-actions">
          <button className="report-copy" type="button" onClick={copyExecutiveSummary}>
            <span aria-hidden="true">{copyStatus === "Copied" ? "✓" : "⌁"}</span>
            {copyStatus || "Copy summary"}
          </button>
          <button className="report-download" type="button" onClick={() => downloadResearchReport(report)}>
            <span aria-hidden="true">↓</span> Download report
          </button>
          <button className="report-print" type="button" onClick={() => window.print()}>
            <span aria-hidden="true">↗</span> Save as PDF
          </button>
        </div>
      </div>
      <div className="report-assessment">
        <span>IN SHORT</span>
        <strong>{report.overall_assessment}</strong>
        <p>{report.executive_summary}</p>
      </div>
      {report.conflicting_findings.length > 0 && (
        <div className="report-conflicts">
          <strong><span aria-hidden="true">!</span> Signals to reconcile</strong>
          <ul>{report.conflicting_findings.map((finding) => <li key={finding}>{finding}</li>)}</ul>
        </div>
      )}
      <div className="report-agent-details">
        <section>
          <h3>Fundamental snapshot</h3>
          <p>{report.fundamental.conclusion || report.fundamental.summary}</p>
          <div className="report-data-grid">
            <span>Latest close<strong>{formatCurrency(report.fundamental.price, report.fundamental.currency)}</strong></span>
            <span>Price date<strong>{formatDate(report.technical.sources[0]?.published_at || report.generated_at)}</strong></span>
            <span>Trailing P/E<strong>{formatNumber(ratios.trailing_pe, 2)}</strong></span>
            <span>Forward P/E<strong>{formatNumber(ratios.forward_pe, 2)}</strong></span>
            <span>Price / book<strong>{formatNumber(ratios.price_to_book, 2)}</strong></span>
            <span>Debt / equity<strong>{formatNumber(ratios.debt_to_equity, 2)}</strong></span>
            <span>Current ratio<strong>{formatNumber(ratios.current_ratio, 2)}</strong></span>
            <span>Return on equity<strong>{formatRatioPercent(ratios.return_on_equity)}</strong></span>
            <span>Profit margin<strong>{formatRatioPercent(ratios.profit_margin)}</strong></span>
            <span>Revenue growth<strong>{formatRatioPercent(ratios.revenue_growth)}</strong></span>
            <span>Earnings growth<strong>{formatRatioPercent(ratios.earnings_growth)}</strong></span>
          </div>
          <div className="report-evidence-columns">
            <div><strong>Strengths</strong><ul>{report.fundamental.strengths.length ? report.fundamental.strengths.map((item) => <li key={item}>{item}</li>) : <li>No clear strengths in available data.</li>}</ul></div>
            <div><strong>Areas to review</strong><ul>{report.fundamental.weaknesses.length ? report.fundamental.weaknesses.map((item) => <li key={item}>{item}</li>) : <li>No flagged weaknesses in available data.</li>}</ul></div>
          </div>
        </section>
        <section className="report-print-chart">
          <h3>One-year daily price history</h3>
          <PriceChart
            points={report.technical.indicators}
            currency={report.fundamental.currency}
            showSma20={false}
            showSma50={false}
            showEma12={false}
            showEma26={false}
            chartType="line"
          />
        </section>
        <section>
          <h3>Technical signals</h3>
          <p>{report.technical.conclusion || report.technical.summary}</p>
          <div className="report-data-grid">
            <span>Trend<strong>{report.technical.trend}</strong></span>
            <span>EMA 12<strong>{formatCurrency(latest?.ema_12, report.fundamental.currency)}</strong></span>
            <span>EMA 26<strong>{formatCurrency(latest?.ema_26, report.fundamental.currency)}</strong></span>
            <span>RSI 14<strong>{formatNumber(latest?.rsi_14, 1)}</strong></span>
            <span>MACD<strong>{formatNumber(latest?.macd, 3)}</strong></span>
            <span>MACD signal<strong>{formatNumber(latest?.macd_signal, 3)}</strong></span>
          </div>
          <ul>{report.technical.conditions.map((item) => <li key={item}>{item}</li>)}</ul>
        </section>
        <section>
          <h3>Risk assessment</h3>
          <p>{report.risk.summary}</p>
          <div className="report-data-grid">
            <span>Classification<strong>{report.risk.risk_level}</strong></span>
            <span>Annualized volatility<strong>{formatRatioPercent(report.risk.metrics.annualized_volatility)}</strong></span>
            <span>Maximum drawdown<strong>{formatRatioPercent(report.risk.metrics.max_drawdown)}</strong></span>
            <span>Daily VaR · 95%<strong>{formatRatioPercent(report.risk.metrics.daily_var_95)}</strong></span>
            <span>Beta vs SPY<strong>{formatNumber(report.risk.metrics.beta, 2)}</strong></span>
          </div>
        </section>
        <section>
          <h3>News &amp; sentiment</h3>
          <p>{report.news.summary} Overall sentiment: <strong>{report.news.sentiment}</strong> · score {formatNumber(report.news.sentiment_score, 2)}.</p>
          {report.news.articles.length ? (
            <ul className="report-news-list">{report.news.articles.map((article) => (
              <li key={article.url}>
                <a href={article.url} target="_blank" rel="noopener noreferrer">{article.title}</a>
                <span>{article.source} · {formatDate(article.published_at)} · {article.sentiment}</span>
              </li>
            ))}</ul>
          ) : <p>No linked news articles were available.</p>}
        </section>
      </div>
      <div className="report-lower-grid">
        <div className="report-sources">
          <h3>Recent sources</h3>
          {newsSources.length > 0 ? (
            <ul>{newsSources.map((source, index) => (
              <li key={`${source.source}-${source.url}-${index}`}>
                <a href={source.url} target="_blank" rel="noopener noreferrer">{source.source} <span aria-hidden="true">↗</span></a>
                <small>{source.source_type.replaceAll("_", " ")}{source.published_at ? ` · ${formatDate(source.published_at)}` : ""}</small>
              </li>
            ))}</ul>
          ) : <p>No linked news articles were available for this run.</p>}
        </div>
        <div className="report-limitations">
          <h3>Data limitations</h3>
          <ul>{report.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
        </div>
      </div>
      <div className="report-footer"><span>Saved to research history</span><span>Generated {formatDate(report.generated_at)}</span></div>
    </section>
  );
}

function ResearchNotebook({ symbol, value, onChange }) {
  const [saved, setSaved] = useState(false);
  function saveNote() {
    onChange(value.trim());
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1800);
  }
  return (
    <section className="research-notebook" aria-labelledby="research-notebook-title">
      <div className="notebook-heading">
        <div>
          <p className="eyebrow">PRIVATE WORKSPACE</p>
          <h2 id="research-notebook-title">Analyst notebook · {symbol}</h2>
          <p>Capture questions, theses and follow-up items for this ticker.</p>
        </div>
        <span>Saved on this device</span>
      </div>
      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={`What do you want to remember about ${symbol}?`}
        aria-label={`Private notes for ${symbol}`}
        maxLength={2000}
      />
      <div className="notebook-footer">
        <small>{value.length}/2000 characters</small>
        <button type="button" onClick={saveNote}>{saved ? "Saved ✓" : "Save note"}</button>
      </div>
    </section>
  );
}

function ResearchHistory({ history, error, onSelect }) {
  if (error && !history.length) {
    return <p className="history-error" role="status">Research history is unavailable: {error}</p>;
  }
  if (!history.length) return null;
  return (
    <section className="history-panel" aria-labelledby="history-title">
      <div className="history-heading">
        <div><p className="eyebrow">YOUR WORKSPACE</p><h2 id="history-title">Recent research</h2></div>
        <span>Last {history.length} runs</span>
      </div>
      <div className="history-list">
        {history.map((item) => (
          <article className="history-item" key={item.task_id}>
            <span className="history-symbol">{item.symbol}</span>
            <p>{item.summary}</p>
            <time dateTime={item.generated_at}>{formatDate(item.generated_at)}</time>
            <button
              type="button"
              className="history-open-button"
              disabled={item.status !== "completed"}
              onClick={() => onSelect(item)}
              aria-label={item.status === "completed" ? `Open ${item.symbol} research report` : `${item.symbol} research ${item.status}`}
            >
              {item.status === "completed" ? "Open report ↗" : item.status}
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}

function Metric({ label, value, detail, tone = "" }) {
  return (
    <article className="metric-card">
      <span>{label}</span>
      <strong className={tone}>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}

function PriceChart({ points, currency, showSma20, showSma50, showEma12, showEma26, chartType }) {
  const plotted = useMemo(() => {
    const width = 900;
    const height = 260;
    const left = 4;
    const right = 10;
    const top = 14;
    const bottom = 10;
    const values = points.flatMap((point) => [
      point.close,
      chartType === "candles" ? point.high : null,
      chartType === "candles" ? point.low : null,
      showSma20 ? point.sma_20 : null,
      showSma50 ? point.sma_50 : null,
      showEma12 ? point.ema_12 : null,
      showEma26 ? point.ema_26 : null,
    ]).filter((value) => value != null);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;
    const x = (index) => left + (index / Math.max(points.length - 1, 1)) * (width - left - right);
    const y = (value) => top + ((max - value) / range) * (height - top - bottom);
    const pathFor = (key) => points.reduce((path, point, index) => {
      const value = key === "close" ? point.close : point[key];
      if (value == null) return path;
      return `${path}${path ? "L" : "M"}${x(index).toFixed(2)},${y(value).toFixed(2)} `;
    }, "").trim();
    const line = pathFor("close");
    const first = points[0];
    const last = points.at(-1);
    return {
      line,
      fill: `${line} L${x(points.length - 1)},${height} L${x(0)},${height} Z`,
      x,
      y,
      step: (width - left - right) / Math.max(points.length - 1, 1),
      sma20: showSma20 ? pathFor("sma_20") : "",
      sma50: showSma50 ? pathFor("sma_50") : "",
      ema12: showEma12 ? pathFor("ema_12") : "",
      ema26: showEma26 ? pathFor("ema_26") : "",
      min: formatCurrency(min, currency, 0),
      max: formatCurrency(max, currency, 0),
      latestPrice: formatCurrency(last?.close, currency),
      latestX: last ? x(points.length - 1) : 0,
      latestY: last ? y(last.close) : 0,
      start: first?.date ? new Date(`${first.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "2-digit" }) : "",
      end: last?.date ? new Date(`${last.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "2-digit" }) : "",
    };
  }, [points, currency, showSma20, showSma50, showEma12, showEma26, chartType]);

  return (
    <div className="price-chart">
      <div className="chart-y-labels"><span>{plotted.max}</span><span>{plotted.min}</span></div>
      <svg viewBox="0 0 900 260" role="img" aria-label={`One-year adjusted stock price ${chartType === "candles" ? "candlestick" : "line"} chart with moving averages`} preserveAspectRatio="none">
        <defs>
          <linearGradient id="price-area-gradient" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#12d493" stopOpacity=".34" />
            <stop offset="100%" stopColor="#12d493" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3].map((line) => <line key={line} x1="0" x2="900" y1={14 + line * 78} y2={14 + line * 78} className="chart-grid-line" />)}
        {chartType === "line" && <path d={plotted.fill} className="price-chart-fill" />}
        {chartType === "candles" && points.map((point, index) => {
          if (point.open == null || point.high == null || point.low == null) return null;
          const x = plotted.x(index);
          const openY = plotted.y(point.open);
          const closeY = plotted.y(point.close);
          return (
            <g key={`candle-${point.date}`} className={point.close >= point.open ? "candle-up" : "candle-down"}>
              <line x1={x} x2={x} y1={plotted.y(point.high)} y2={plotted.y(point.low)} />
              <rect
                x={x - Math.max(2, Math.min(7, plotted.step * .58)) / 2}
                y={Math.min(openY, closeY)}
                width={Math.max(2, Math.min(7, plotted.step * .58))}
                height={Math.max(1, Math.abs(closeY - openY))}
              />
            </g>
          );
        })}
        {plotted.sma50 && <path d={plotted.sma50} className="price-line sma50-line" />}
        {plotted.sma20 && <path d={plotted.sma20} className="price-line sma20-line" />}
        {plotted.ema12 && <path d={plotted.ema12} className="price-line ema12-line" />}
        {plotted.ema26 && <path d={plotted.ema26} className="price-line ema26-line" />}
        {chartType === "line" && <path d={plotted.line} className="price-line close-line" />}
        <line x1={plotted.latestX} x2="900" y1={plotted.latestY} y2={plotted.latestY} className="chart-latest-guide" />
        <circle cx={plotted.latestX} cy={plotted.latestY} r="7" className="chart-latest-halo" />
        <circle cx={plotted.latestX} cy={plotted.latestY} r="3.5" className="chart-latest-point" />
      </svg>
      <div className="chart-x-labels"><span>{plotted.start}</span><span>{plotted.end}</span></div>
      <span className="chart-latest-label">Latest close <strong>{plotted.latestPrice}</strong></span>
    </div>
  );
}

function IndicatorChart({ points, type }) {
  const isRsi = type === "rsi";
  const chart = useMemo(() => {
    const width = 900;
    const height = 220;
    const left = 4;
    const right = 12;
    const top = 14;
    const bottom = 12;
    const x = (index) => left + (index / Math.max(points.length - 1, 1)) * (width - left - right);
    const entries = isRsi
      ? [{ key: "rsi_14", className: "rsi-series", label: "RSI 14" }]
      : [
          { key: "macd", className: "macd-series", label: "MACD" },
          { key: "macd_signal", className: "macd-signal-series", label: "Signal" },
        ];
    const values = points.flatMap((point) => [
      ...entries.map(({ key }) => point[key]),
      ...(isRsi ? [] : [point.macd_histogram]),
    ]).filter((value) => value != null && Number.isFinite(value));
    const min = isRsi ? 0 : Math.min(0, ...values);
    const max = isRsi ? 100 : Math.max(0, ...values);
    const range = max - min || 1;
    const y = (value) => top + ((max - value) / range) * (height - top - bottom);
    const pathFor = (key) => points.reduce((path, point, index) => {
      const value = point[key];
      if (value == null || !Number.isFinite(value)) return path;
      return `${path}${path ? "L" : "M"}${x(index).toFixed(2)},${y(value).toFixed(2)} `;
    }, "").trim();
    const first = points[0];
    const last = points.at(-1);
    const monthLabel = (date) => date
      ? new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "2-digit" })
      : "—";
    return {
      width,
      height,
      x,
      y,
      min,
      max,
      baseline: y(0),
      paths: entries.map((entry) => ({ ...entry, path: pathFor(entry.key) })),
      histogram: isRsi ? [] : points.flatMap((point, index) => {
        const value = point.macd_histogram;
        if (value == null || !Number.isFinite(value)) return [];
        const barWidth = Math.max(1, (width - left - right) / Math.max(points.length - 1, 1) * 0.62);
        const valueY = y(value);
        return [{
          key: point.date,
          x: x(index) - barWidth / 2,
          y: Math.min(valueY, y(0)),
          width: barWidth,
          height: Math.max(Math.abs(valueY - y(0)), 0.5),
          positive: value >= 0,
        }];
      }),
      firstDate: monthLabel(first?.date),
      lastDate: monthLabel(last?.date),
      latest: isRsi ? points.at(-1)?.rsi_14 : points.at(-1)?.macd,
    };
  }, [points, isRsi]);

  return (
    <article className="indicator-chart-card">
      <div className="indicator-chart-heading">
        <div>
          <h3>{isRsi ? "Relative strength index" : "Moving average convergence divergence"}</h3>
          <p>{isRsi ? "14-day RSI · range 0–100" : "MACD 12/26 with 9-day signal"}</p>
        </div>
        <span className="indicator-current">
          Latest <strong>{chart.latest == null ? "—" : chart.latest.toFixed(isRsi ? 1 : 3)}</strong>
        </span>
      </div>
      <div className="indicator-plot">
        <div className="indicator-axis-labels">
          {isRsi
            ? <><span>100</span><span>70</span><span>30</span><span>0</span></>
            : <><span>{chart.max.toFixed(2)}</span><span>0</span><span>{chart.min.toFixed(2)}</span></>}
        </div>
        <svg
          viewBox={`0 0 ${chart.width} ${chart.height}`}
          role="img"
          aria-label={`${isRsi ? "14-day RSI" : "MACD and signal"} over the full available one-year daily trading history`}
          preserveAspectRatio="none"
        >
          {[0, 1, 2, 3].map((line) => {
            const value = isRsi ? line * 100 / 3 : chart.max - (chart.max - chart.min) * line / 3;
            return <line key={line} x1="0" x2={chart.width} y1={chart.y(value)} y2={chart.y(value)} className="indicator-grid-line" />;
          })}
          {isRsi ? (
            <>
              <rect x="0" y={chart.y(70)} width={chart.width} height={chart.y(30) - chart.y(70)} className="rsi-neutral-band" />
              <line x1="0" x2={chart.width} y1={chart.y(70)} y2={chart.y(70)} className="rsi-threshold-line" />
              <line x1="0" x2={chart.width} y1={chart.y(30)} y2={chart.y(30)} className="rsi-threshold-line" />
            </>
          ) : (
            <>
              {chart.histogram.map((bar) => (
                <rect
                  key={bar.key}
                  x={bar.x}
                  y={bar.y}
                  width={bar.width}
                  height={bar.height}
                  className={bar.positive ? "macd-histogram-positive" : "macd-histogram-negative"}
                />
              ))}
              <line x1="0" x2={chart.width} y1={chart.baseline} y2={chart.baseline} className="macd-zero-line" />
            </>
          )}
          {chart.paths.map((series) => (
            <path key={series.key} d={series.path} className={`indicator-series ${series.className}`} />
          ))}
        </svg>
      </div>
      <div className="indicator-chart-axis"><span>{chart.firstDate}</span><span>{chart.lastDate}</span></div>
      <div className="indicator-series-legend">
        {isRsi ? (
          <span><i className="legend-rsi" /> RSI 14 <small>— 30 / 70 reference levels</small></span>
        ) : (
          <>
            <span><i className="legend-macd" /> MACD</span>
            <span><i className="legend-macd-signal" /> Signal</span>
            <span><i className="legend-macd-histogram" /> Histogram</span>
          </>
        )}
      </div>
    </article>
  );
}

function FundamentalCard({ analysis }) {
  const ratios = [
    ["Forward P/E", analysis.ratios.forward_pe, 2],
    ["Price / book", analysis.ratios.price_to_book, 2],
    ["Debt / equity", analysis.ratios.debt_to_equity, 2],
    ["Current ratio", analysis.ratios.current_ratio, 2],
    ["Return on equity", analysis.ratios.return_on_equity == null ? null : analysis.ratios.return_on_equity * 100, 1, "%"],
    ["Profit margin", analysis.ratios.profit_margin == null ? null : analysis.ratios.profit_margin * 100, 1, "%"],
    ["Revenue growth", analysis.ratios.revenue_growth == null ? null : analysis.ratios.revenue_growth * 100, 1, "%"],
    ["Earnings growth", analysis.ratios.earnings_growth == null ? null : analysis.ratios.earnings_growth * 100, 1, "%"],
  ];
  return (
    <article className="agent-card fundamental-detail" id="fundamental">
      <AgentTitle icon="◈" name="Fundamental" badge="VALUATION" />
      <p className="agent-summary">{analysis.summary}</p>
      <p className="agent-conclusion">{analysis.conclusion || analysis.summary}</p>
      <div className="ratio-grid">
        {ratios.map(([label, value, decimals, suffix = ""]) => <div key={label}><span>{label}</span><strong>{value == null ? "—" : `${value.toFixed(decimals)}${suffix}`}</strong></div>)}
      </div>
      <p className="agent-summary">{analysis.profitability_analysis} {analysis.financial_stability_analysis}</p>
      <div className="fundamental-findings">
        <div>
          <strong>Strengths</strong>
          {analysis.strengths.length
            ? <ul>{analysis.strengths.map((item) => <li key={item}>{item}</li>)}</ul>
            : <p>No clear strengths in the available data.</p>}
        </div>
        <div>
          <strong>Areas to review</strong>
          {analysis.weaknesses.length
            ? <ul>{analysis.weaknesses.map((item) => <li key={item}>{item}</li>)}</ul>
            : <p>No flagged weaknesses in the available data.</p>}
        </div>
      </div>
      {analysis.financial_history.length > 0 && (
        <div className="financial-history">
          <strong>Annual financial history</strong>
          {analysis.financial_history.slice(0, 3).map((period) => (
            <span key={period.period_ended}>
              {period.period_ended}: Revenue {formatLarge(period.revenue, analysis.currency)} · Net income {formatLarge(period.net_income, analysis.currency)}
            </span>
          ))}
        </div>
      )}
      <ul className="insight-list">{analysis.insights.map((insight) => <li key={insight}>{insight}</li>)}</ul>
      <AgentWarnings warnings={analysis.warnings} />
    </article>
  );
}

function TechnicalCard({ analysis, latest }) {
  return (
    <article className="agent-card technical-detail" id="technical">
      <AgentTitle icon="⌁" name="Technical" badge={analysis.trend.toUpperCase()} tone={analysis.trend.toLowerCase()} />
      <p className="agent-summary">{analysis.summary}</p>
      <p className="agent-conclusion">{analysis.conclusion || analysis.summary}</p>
      <div className="indicator-grid">
        <div><span>EMA 12</span><strong>{formatNumber(latest?.ema_12, 2)}</strong></div>
        <div><span>EMA 26</span><strong>{formatNumber(latest?.ema_26, 2)}</strong></div>
        <div><span>MACD</span><strong>{formatNumber(latest?.macd, 3)}</strong></div>
        <div><span>Signal</span><strong>{formatNumber(latest?.macd_signal, 3)}</strong></div>
        <div><span>RSI · 14</span><strong>{formatNumber(latest?.rsi_14, 1)}</strong></div>
        <div><span>Historical volatility</span><strong>{analysis.historical_volatility == null ? "—" : `${(analysis.historical_volatility * 100).toFixed(1)}%`}</strong></div>
      </div>
      <ul className="insight-list">{analysis.insights.map((insight) => <li key={insight}>{insight}</li>)}</ul>
      <AgentWarnings warnings={analysis.warnings} />
    </article>
  );
}

function RiskCard({ analysis }) {
  const metrics = [
    ["Annualized volatility", analysis.metrics.annualized_volatility, "%"],
    ["Maximum drawdown", analysis.metrics.max_drawdown, "%"],
    ["Daily VaR · 95%", analysis.metrics.daily_var_95, "%"],
    ["Beta vs SPY", analysis.metrics.beta, "x"],
  ];
  return (
    <article className="agent-card risk-detail" id="risk">
      <AgentTitle icon="⌑" name="Risk" badge={analysis.risk_level.toUpperCase()} tone={riskTone(analysis.risk_level)} />
      <p className="agent-summary">{analysis.summary}</p>
      <div className="risk-metrics">
        {metrics.map(([label, value, suffix]) => <div key={label}><span>{label}</span><strong>{value == null ? "—" : `${(suffix === "%" ? value * 100 : value).toFixed(2)}${suffix}`}</strong></div>)}
      </div>
      <ul className="insight-list">{analysis.insights.map((insight) => <li key={insight}>{insight}</li>)}</ul>
      {analysis.conflicting_findings.map((finding) => <p className="agent-warning" key={finding}>{finding}</p>)}
      <AgentWarnings warnings={analysis.warnings} />
    </article>
  );
}

function NewsCard({ analysis }) {
  const visibleArticles = analysis.articles.slice(0, 5);
  return (
    <article className="agent-card news-card news-detail" id="news">
      <AgentTitle icon="◷" name="News & sentiment" badge={analysis.sentiment.toUpperCase()} tone={analysis.sentiment.toLowerCase()} />
      <p className="agent-summary">{analysis.summary}</p>
      <div className="news-overview">
        <span><strong>{visibleArticles.length}</strong> recent {visibleArticles.length === 1 ? "story" : "stories"}</span>
        <span>Keyword sentiment score <strong>{analysis.sentiment_score > 0 ? "+" : ""}{analysis.sentiment_score.toFixed(2)}</strong></span>
      </div>
      <div className="news-list">
        {visibleArticles.length ? visibleArticles.map((article) => (
          <article className="news-item" key={`${article.url}-${article.published_at}`}>
            <div className="news-item-topline">
              <span className="news-meta">
                <i className={`sentiment-dot ${article.sentiment.toLowerCase()}`} />
                <strong className={`news-sentiment ${article.sentiment.toLowerCase()}`}>{article.sentiment} tone</strong>
                {article.event_type !== "General" && <span className="news-event">{article.event_type}</span>}
              </span>
              <time dateTime={article.published_at}>{formatPublicationDate(article.published_at)}</time>
            </div>
            <a className="news-title-link" href={article.url} target="_blank" rel="noopener noreferrer">
              <strong>{article.title}</strong><span aria-hidden="true">↗</span>
            </a>
            <div className="news-source">Reported by <strong>{article.source}</strong></div>
            <p className="news-article-summary">
              {article.summary?.trim()
                ? article.summary
                : "The publisher did not provide an article summary. Open the source for the full story."}
            </p>
          </article>
        )) : <p className="empty-news">No recent articles were returned for this ticker.</p>}
      </div>
      <p className="news-disclaimer">
        Sentiment is a simple keyword signal from available headlines and summaries, not a full-text editorial assessment.
        Read the linked reporting for context. {analysis.insights[0]}
      </p>
      {analysis.uncertainties.map((item) => <p className="agent-warning" key={item}>{item}</p>)}
      <AgentWarnings warnings={analysis.warnings} />
    </article>
  );
}

function AgentTitle({ icon, name, badge, tone = "" }) {
  return (
    <div className="agent-title">
      <span className="agent-icon">{icon}</span><h3>{name}</h3>
      <span className={`agent-badge ${tone}`}>{badge}</span>
    </div>
  );
}

function AgentWarnings({ warnings = [] }) {
  if (!warnings.length) return null;
  return (
    <details className="agent-warnings">
      <summary>Data limitations ({warnings.length})</summary>
      <ul>{warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
    </details>
  );
}

function formatCurrency(value, currency = "USD", maximumFractionDigits = 2) {
  if (value == null || !Number.isFinite(value)) return "—";
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits,
    }).format(value);
  } catch {
    return `${currency} ${value.toFixed(maximumFractionDigits)}`;
  }
}

function formatLarge(value, currency) {
  if (value == null || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatNumber(value, decimals = 2) {
  return value == null || !Number.isFinite(value) ? "—" : value.toFixed(decimals);
}

function formatPercent(value) {
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}

function formatDate(value) {
  return new Date(value).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function formatPublicationDate(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "Publication date unavailable";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function rsiDescription(value) {
  if (value == null) return "Not enough history";
  return value >= 70 ? "Potentially overbought" : value <= 30 ? "Potentially oversold" : "Momentum in neutral range";
}

function riskTone(level) {
  return level === "High" ? "negative" : level === "Lower" ? "positive" : "";
}

export default App;
