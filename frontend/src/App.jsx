
import { useState, useEffect } from "react";
import "./App.css";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from "recharts";

const API_BASE = "http://127.0.0.1:8000";

// Agent Result Card
function AgentCard({ title, data }) {
  return (
    <div className="agent-card">
      <h3>{title}</h3>
      <pre>{JSON.stringify(data ?? "No data available", null, 2)}</pre>
    </div>
  );
}

// Overview Card
function OverviewCard({ title, value }) {
  return (
    <div className="overview-card">
      <h3>{title}</h3>
      <h2>{value ?? "N/A"}</h2>
    </div>
  );
}

function App() {
  // Authentication states
  const [token, setToken] = useState(
    localStorage.getItem("access_token")
  );
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState("login");
  const [authChecking, setAuthChecking] = useState(true);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  // Dashboard states
  const [ticker, setTicker] = useState("RELIANCE.NS");
  const [stockData, setStockData] = useState(null);
  const [savedData, setSavedData] = useState(null);
  const [analysisData, setAnalysisData] = useState(null);

  const [loading, setLoading] = useState(false);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [error, setError] = useState("");
  const [analysisError, setAnalysisError] = useState("");

  // Verify existing login session when app opens
  useEffect(() => {
    let active = true;

    const verifySession = async () => {
      if (!token) {
        if (active) setAuthChecking(false);
        return;
      }

      try {
        const response = await fetch(`${API_BASE}/auth/me`, {
          headers: {
            Authorization: `Bearer ${token}`
          }
        });

        if (!response.ok) {
          throw new Error("Login session expired");
        }

        const result = await response.json();

        if (active) {
          setUser(result.user ?? result);
          setAuthChecking(false);
        }
      } catch (err) {
        localStorage.removeItem("access_token");

        if (active) {
          setToken(null);
          setUser(null);
          setAuthError("Please login to continue.");
          setAuthChecking(false);
        }
      }
    };

    verifySession();

    return () => {
      active = false;
    };
  }, []);

  // Logout
  const logout = () => {
    localStorage.removeItem("access_token");

    setToken(null);
    setUser(null);

    setStockData(null);
    setSavedData(null);
    setAnalysisData(null);

    setError("");
    setAnalysisError("");
    setAuthError("");
    setPassword("");
    setAuthMode("login");
  };

  // Login / Signup
  const handleAuthSubmit = async (e) => {
    e.preventDefault();

    setAuthLoading(true);
    setAuthError("");

    try {
      const isSignup = authMode === "signup";

      const endpoint = isSignup
        ? "/auth/signup"
        : "/auth/login";

      const body = isSignup
        ? { username, email, password }
        : { email, password };

      const response = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(body)
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(
          result.detail || result.message || "Authentication failed"
        );
      }

      const receivedToken = result.access_token || result.token;

      if (!receivedToken) {
        throw new Error("Token was not received from backend.");
      }

      localStorage.setItem("access_token", receivedToken);

      setToken(receivedToken);
      setUser(result.user ?? {
        username: username,
        email: email
      });

      setPassword("");
      setAuthError("");
    } catch (err) {
      setAuthError(err.message || "Unable to connect to backend.");
    } finally {
      setAuthLoading(false);
    }
  };

  // Authenticated API request
  const authorizedFetch = async (url, options = {}) => {
    const response = await fetch(url, {
      ...options,
      headers: {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`
      }
    });

    if (response.status === 401) {
      logout();
      throw new Error("Your session has expired. Please login again.");
    }

    return response;
  };

  // Search Stock
  const searchStock = async () => {
    if (!ticker.trim()) {
      setError("Please enter a stock symbol");
      return;
    }

    setLoading(true);
    setError("");
    setStockData(null);
    setSavedData(null);
    setAnalysisData(null);
    setAnalysisError("");

    try {
      const response = await authorizedFetch(
        `${API_BASE}/stock/${encodeURIComponent(
          ticker.trim().toUpperCase()
        )}`
      );

      const result = await response.json();

      if (!response.ok || result.error) {
        throw new Error(
          result.detail || result.error || "Stock data not found"
        );
      }

      setStockData(result);
    } catch (err) {
      setError(err.message || "Unable to connect to backend");
    } finally {
      setLoading(false);
    }
  };

  // Run Multi-Agent Workflow
  const analyzeStock = async () => {
    if (!ticker.trim()) {
      setAnalysisError("Please enter a stock symbol");
      return;
    }

    setAnalysisLoading(true);
    setAnalysisError("");
    setAnalysisData(null);

    try {
      const response = await authorizedFetch(
        `${API_BASE}/analyze/workflow/${encodeURIComponent(
          ticker.trim().toUpperCase()
        )}`
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Multi-agent analysis failed");
      }

      setAnalysisData(result);
    } catch (err) {
      setAnalysisError(err.message || "Unable to run analysis");
    } finally {
      setAnalysisLoading(false);
    }
  };

  // Save Stock Data
  const saveStock = async () => {
    try {
      const response = await authorizedFetch(
        `${API_BASE}/save-stock/${encodeURIComponent(
          ticker.trim().toUpperCase()
        )}`,
        { method: "POST" }
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Save failed");
      }

      alert(result.message || "Stock data saved successfully!");
    } catch (err) {
      alert(err.message);
    }
  };

  // View Saved Stock Data
  const viewSavedStock = async () => {
    try {
      const response = await authorizedFetch(
        `${API_BASE}/saved-stock/${encodeURIComponent(
          ticker.trim().toUpperCase()
        )}`
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Unable to fetch saved data");
      }

      setSavedData(result);
    } catch (err) {
      alert(err.message);
    }
  };

  // Show loading screen while checking login
  if (authChecking) {
    return (
      <div style={styles.authPage}>
        <div style={styles.authCard}>
          <h2>Checking Login...</h2>
          <p>Please wait.</p>
        </div>
      </div>
    );
  }

  // Login / Signup Page
  if (!token) {
    return (
      <div style={styles.authPage}>
        <div style={styles.authCard}>
          <div style={styles.logo}>📈</div>

          <h1 style={styles.authTitle}>Stock Research Analyst</h1>

          <p style={styles.authSubtitle}>
            Multi-Agent Stock Research Platform
          </p>

          <div style={styles.authTabs}>
            <button
              type="button"
              onClick={() => {
                setAuthMode("login");
                setAuthError("");
              }}
              style={{
                ...styles.tabButton,
                ...(authMode === "login" ? styles.activeTab : {})
              }}
            >
              Login
            </button>

            <button
              type="button"
              onClick={() => {
                setAuthMode("signup");
                setAuthError("");
              }}
              style={{
                ...styles.tabButton,
                ...(authMode === "signup" ? styles.activeTab : {})
              }}
            >
              Sign Up
            </button>
          </div>

          <form onSubmit={handleAuthSubmit}>
            {authMode === "signup" && (
              <div style={styles.formGroup}>
                <label style={styles.label}>Username</label>
                <input
                  style={styles.authInput}
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter your username"
                  required
                />
              </div>
            )}

            <div style={styles.formGroup}>
              <label style={styles.label}>Email Address</label>
              <input
                style={styles.authInput}
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter your email"
                required
              />
            </div>

            <div style={styles.formGroup}>
              <label style={styles.label}>Password</label>
              <input
                style={styles.authInput}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                minLength={8}
                required
              />
            </div>

            {authError && (
              <p style={styles.authError}>{authError}</p>
            )}

            <button
              type="submit"
              disabled={authLoading}
              style={styles.submitButton}
            >
              {authLoading
                ? "Please wait..."
                : authMode === "login"
                ? "Login to Dashboard"
                : "Create Account"}
            </button>
          </form>

          <p style={styles.authFooter}>
            Secure access to your stock research dashboard.
          </p>
        </div>
      </div>
    );
  }

  // Latest stock price
  const latestData = stockData?.data?.length
    ? stockData.data[stockData.data.length - 1]
    : null;

  const latestClose =
    latestData?.Close != null
      ? `₹${Number(latestData.Close).toFixed(2)}`
      : "N/A";

  const totalRecords = stockData?.total_records ?? "N/A";

  // Agent data
  const agents = analysisData
    ? analysisData.agents ?? {
        fundamental: analysisData.fundamental,
        technical: analysisData.technical,
        news: analysisData.news,
        risk: analysisData.risk
      }
    : {};

  // Risk level
  const riskLevel =
    agents?.risk?.analysis?.risk_level ??
    agents?.risk?.metrics?.risk_level ??
    agents?.risk?.risk_level ??
    "N/A";

  // News count
  const newsCount =
    agents?.news?.total_news ??
    agents?.news?.news?.length ??
    "N/A";

  // Recommendation
  const finalRecommendation =
    analysisData?.final_recommendation ??
    analysisData?.recommendation ??
    null;

  const recommendationText =
    typeof finalRecommendation === "string"
      ? finalRecommendation
      : finalRecommendation?.recommendation ??
        finalRecommendation?.decision ??
        finalRecommendation?.action ??
        finalRecommendation?.message ??
        "Recommendation Not Available";

  const recommendationScore =
    finalRecommendation?.score ?? "N/A";

  const recommendationDetails =
    finalRecommendation?.details ?? null;

  const recommendationColor =
    recommendationText.toUpperCase() === "BUY"
      ? "#16834a"
      : recommendationText.toUpperCase() === "SELL"
      ? "#c0392b"
      : "#b7791f";

  // Main Dashboard
  return (
    <div className="app">

      {/* Header */}
      <header className="header">
        <h1>📈 Stock Research Analyst</h1>
        <p>Multi-Agent Stock Research Platform</p>

        <div style={styles.userBar}>
          <span>
            Logged in as:{" "}
            <strong>
              {user?.username || user?.email || "User"}
            </strong>
          </span>

          <button
            onClick={logout}
            style={styles.logoutButton}
          >
            Logout
          </button>
        </div>
      </header>

      <main className="container">
        <h2>Stock Market Dashboard</h2>
        <p>Search and analyze historical stock market data.</p>

        {/* Search Section */}
        <div className="search-box">
          <input
            type="text"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            placeholder="Enter stock symbol e.g. RELIANCE.NS"
          />

          <button onClick={searchStock} disabled={loading}>
            {loading ? "Loading..." : "Search Stock"}
          </button>

          <button onClick={analyzeStock} disabled={analysisLoading}>
            {analysisLoading
              ? "Analyzing..."
              : "Run Multi-Agent Analysis"}
          </button>
        </div>

        {error && <p className="error">{error}</p>}
        {analysisError && <p className="error">{analysisError}</p>}

        {/* Stock Overview */}
        {(stockData || analysisData) && (
          <>
            <h2>📊 Stock Overview</h2>

            <div className="stock-overview">
              <OverviewCard
                title="Latest Closing Price"
                value={latestClose}
              />

              <OverviewCard
                title="Total Records"
                value={totalRecords}
              />

              <OverviewCard
                title="Risk Level"
                value={riskLevel}
              />

              <OverviewCard
                title="News Articles"
                value={newsCount}
              />
            </div>
          </>
        )}

        {/* Multi-Agent Results */}
        {analysisData && (
          <div className="results">
            <h2>🤖 Multi-Agent Analysis Results</h2>

            <p>
              Stock:{" "}
              <strong>
                {analysisData.symbol || analysisData.ticker || ticker}
              </strong>
            </p>

            <p>
              Task ID: <strong>{analysisData.task_id ?? "N/A"}</strong>
            </p>

            <p>
              Status:{" "}
              <strong>{analysisData.message || "Analysis completed"}</strong>
            </p>

            {/* Final Recommendation */}
            <div className="recommendation-card">
              <h2>⭐ Final Stock Recommendation</h2>

              <h1 style={{ color: recommendationColor }}>
                {recommendationText}
              </h1>

              <h3>Score: {recommendationScore}</h3>

              {recommendationDetails && (
                <AgentCard
                  title="Recommendation Details"
                  data={recommendationDetails}
                />
              )}

              {finalRecommendation &&
                typeof finalRecommendation === "object" &&
                !recommendationDetails && (
                  <pre>
                    {JSON.stringify(finalRecommendation, null, 2)}
                  </pre>
                )}

              {!finalRecommendation && (
                <p>
                  Final recommendation was not returned by the backend.
                </p>
              )}
            </div>

            {/* Individual Agents */}
            <h2>Individual Agent Results</h2>

            <div className="agent-grid">
              <AgentCard
                title="📊 Fundamental Agent"
                data={agents?.fundamental}
              />

              <AgentCard
                title="📈 Technical Agent"
                data={agents?.technical}
              />

              <AgentCard
                title="⚠️ Risk Agent"
                data={agents?.risk}
              />

              <AgentCard
                title="📰 News Agent"
                data={agents?.news}
              />
            </div>

            {/* Financial Ratios */}
            {agents?.fundamental?.ratios && (
              <AgentCard
                title="Financial Ratios"
                data={agents.fundamental.ratios}
              />
            )}

            {/* Workflow Errors */}
            {analysisData.errors?.length > 0 && (
              <div className="results">
                <h3>Analysis Warnings</h3>
                <pre>
                  {JSON.stringify(analysisData.errors, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}

        {/* Stock Historical Data */}
        {stockData && (
          <div className="results">
            <h2>{stockData.ticker}</h2>

            <p>Total Records: {stockData.total_records}</p>

            <button onClick={saveStock}>
              Save to Database
            </button>

            <button onClick={viewSavedStock}>
              View Saved Data
            </button>

            {/* Data Validation */}
            <h3>Data Validation Report</h3>

            <div className="validation">
              <div>
                <h4>Missing Values</h4>
                <p>
                  {stockData.validation?.missing_values ?? "N/A"}
                </p>
              </div>

              <div>
                <h4>Duplicate Dates</h4>
                <p>
                  {stockData.validation?.duplicate_dates ?? "N/A"}
                </p>
              </div>

              <div>
                <h4>Invalid Prices</h4>
                <p>
                  {stockData.validation?.invalid_prices ?? "N/A"}
                </p>
              </div>
            </div>

            {/* Stock Graph */}
            <h3>Stock Price Trend</h3>

            <div className="chart-container">
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={stockData.data}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="Date" />
                  <YAxis />
                  <Tooltip />

                  <Line
                    type="monotone"
                    dataKey="Close"
                    stroke="#087e65"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* Historical Stock Prices */}
            <h3>Historical Stock Prices</h3>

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
                  {stockData.data?.slice(-10).reverse().map((item, index) => (
                    <tr key={index}>
                      <td>{item.Date}</td>
                      <td>
                        {item.Open == null
                          ? "N/A"
                          : Number(item.Open).toFixed(2)}
                      </td>
                      <td>
                        {item.High == null
                          ? "N/A"
                          : Number(item.High).toFixed(2)}
                      </td>
                      <td>
                        {item.Low == null
                          ? "N/A"
                          : Number(item.Low).toFixed(2)}
                      </td>
                      <td>
                        {item.Close == null
                          ? "N/A"
                          : Number(item.Close).toFixed(2)}
                      </td>
                      <td>{item.Volume ?? "N/A"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Saved Stock Data */}
        {savedData && (
          <div className="results">
            <h2>Saved Stock Data: {savedData.ticker}</h2>

            <p>Total Saved Records: {savedData.total_records}</p>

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
                  {savedData.data?.slice(-10).reverse().map((item, index) => (
                    <tr key={index}>
                      <td>{item.date}</td>
                      <td>{item.open ?? "N/A"}</td>
                      <td>{item.high ?? "N/A"}</td>
                      <td>{item.low ?? "N/A"}</td>
                      <td>{item.close ?? "N/A"}</td>
                      <td>{item.volume ?? "N/A"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

// Login page styles
const styles = {
  authPage: {
    minHeight: "100vh",
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    background: "linear-gradient(135deg, #e8f5f1, #edf2ff)",
    padding: "20px",
    boxSizing: "border-box"
  },

  authCard: {
    width: "100%",
    maxWidth: "430px",
    background: "#ffffff",
    padding: "35px",
    borderRadius: "16px",
    boxShadow: "0 10px 35px rgba(0,0,0,0.10)",
    boxSizing: "border-box"
  },

  logo: {
    fontSize: "42px",
    textAlign: "center",
    marginBottom: "10px"
  },

  authTitle: {
    textAlign: "center",
    color: "#183b35",
    fontSize: "25px",
    margin: "0 0 8px"
  },

  authSubtitle: {
    textAlign: "center",
    color: "#718096",
    fontSize: "14px",
    marginBottom: "25px"
  },

  authTabs: {
    display: "flex",
    gap: "10px",
    marginBottom: "25px"
  },

  tabButton: {
    flex: 1,
    padding: "11px",
    border: "1px solid #d7e3df",
    borderRadius: "8px",
    background: "#f7faf9",
    color: "#35534b",
    cursor: "pointer",
    fontWeight: "600"
  },

  activeTab: {
    background: "#087e65",
    color: "#ffffff",
    border: "1px solid #087e65"
  },

  formGroup: {
    marginBottom: "18px"
  },

  label: {
    display: "block",
    marginBottom: "7px",
    color: "#344b45",
    fontWeight: "600",
    fontSize: "14px"
  },

  authInput: {
    width: "100%",
    padding: "12px",
    border: "1px solid #ccd9d4",
    borderRadius: "8px",
    fontSize: "15px",
    boxSizing: "border-box",
    outlineColor: "#087e65"
  },

  submitButton: {
    width: "100%",
    padding: "13px",
    marginTop: "8px",
    border: "none",
    borderRadius: "8px",
    background: "#087e65",
    color: "#ffffff",
    fontSize: "16px",
    fontWeight: "600",
    cursor: "pointer"
  },

  authError: {
    color: "#c0392b",
    background: "#fff0f0",
    padding: "10px",
    borderRadius: "7px",
    fontSize: "14px"
  },

  authFooter: {
    textAlign: "center",
    color: "#84918d",
    fontSize: "12px",
    marginTop: "22px"
  },

  userBar: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "15px",
    flexWrap: "wrap",
    marginTop: "12px"
  },

  logoutButton: {
    padding: "8px 18px",
    border: "none",
    borderRadius: "6px",
    background: "#c0392b",
    color: "#ffffff",
    cursor: "pointer",
    fontWeight: "600"
  }
};

export default App;
