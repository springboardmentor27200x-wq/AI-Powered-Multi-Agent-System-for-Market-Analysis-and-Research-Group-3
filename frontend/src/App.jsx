import { Component, lazy, Suspense, useEffect, useRef, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import './App.css';
import { formatChangePercent } from './utils/formatters.js';

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? 'http://localhost:8010' : '')
).replace(/\/$/, '');
const PriceChart = lazy(() => import('./components/PriceChart.jsx'));
const AnalysisCharts = lazy(() => import('./components/AnalysisCharts.jsx'));
const AdminPanel = lazy(() => import('./components/AdminPanel.jsx'));
const FIRST_HISTORY_YEAR = 2010;
const CURRENT_YEAR = new Date().getFullYear();
const AVAILABLE_YEARS = Array.from(
  { length: CURRENT_YEAR - FIRST_HISTORY_YEAR + 1 },
  (_, index) => FIRST_HISTORY_YEAR + index,
);
const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const BSE_COMPANIES = [
  { name: 'Reliance Industries', symbol: 'RELIANCE.BO' },
  { name: 'Tata Consultancy Services', symbol: 'TCS.BO' },
  { name: 'Infosys', symbol: 'INFY.BO' },
  { name: 'HDFC Bank', symbol: 'HDFCBANK.BO' },
  { name: 'ICICI Bank', symbol: 'ICICIBANK.BO' },
  { name: 'State Bank of India', symbol: 'SBIN.BO' },
  { name: 'ITC', symbol: 'ITC.BO' },
  { name: 'Tata Motors', symbol: 'TATAMOTORS.BO' },
  { name: 'Larsen & Toubro', symbol: 'LT.BO' },
  { name: 'Wipro', symbol: 'WIPRO.BO' },
  { name: 'Bharti Airtel', symbol: 'BHARTIARTL.BO' },
  { name: 'Bajaj Finance', symbol: 'BAJFINANCE.BO' },
  { name: 'Maruti Suzuki India', symbol: 'MARUTI.BO' },
  { name: 'Sun Pharmaceutical', symbol: 'SUNPHARMA.BO' },
  { name: 'Axis Bank', symbol: 'AXISBANK.BO' },
  { name: 'Adani Enterprises', symbol: 'ADANIENT.BO' },
  { name: 'Adani Ports', symbol: 'ADANIPORTS.BO' },
  { name: 'Adani Green Energy', symbol: 'ADANIGREEN.BO' },
  { name: 'Adani Power', symbol: 'ADANIPOWER.BO' },
  { name: 'Adani Energy Solutions', symbol: 'ADANIENSOL.BO' },
  { name: 'Apollo Hospitals', symbol: 'APOLLOHOSP.BO' },
  { name: 'Asian Paints', symbol: 'ASIANPAINT.BO' },
  { name: 'Aurobindo Pharma', symbol: 'AUROPHARMA.BO' },
  { name: 'Bajaj Finserv', symbol: 'BAJAJFINSV.BO' },
  { name: 'Bajaj Auto', symbol: 'BAJAJ-AUTO.BO' },
  { name: 'Bajaj Holdings', symbol: 'BAJAJHLDNG.BO' },
  { name: 'Bank of Baroda', symbol: 'BANKBARODA.BO' },
  { name: 'Bharat Electronics', symbol: 'BEL.BO' },
  { name: 'Bharat Forge', symbol: 'BHARATFORG.BO' },
  { name: 'Biocon', symbol: 'BIOCON.BO' },
  { name: 'Bharat Petroleum', symbol: 'BPCL.BO' },
  { name: 'Canara Bank', symbol: 'CANBK.BO' },
  { name: 'Cholamandalam Investment', symbol: 'CHOLAFIN.BO' },
  { name: 'Cipla', symbol: 'CIPLA.BO' },
  { name: 'Coal India', symbol: 'COALINDIA.BO' },
  { name: 'Colgate-Palmolive India', symbol: 'COLPAL.BO' },
  { name: 'Container Corporation of India', symbol: 'CONCOR.BO' },
  { name: 'Cummins India', symbol: 'CUMMINSIND.BO' },
  { name: 'Dabur India', symbol: 'DABUR.BO' },
  { name: "Divi's Laboratories", symbol: 'DIVISLAB.BO' },
  { name: 'DLF', symbol: 'DLF.BO' },
  { name: "Dr. Reddy's Laboratories", symbol: 'DRREDDY.BO' },
  { name: 'Eicher Motors', symbol: 'EICHERMOT.BO' },
  { name: 'Eternal', symbol: 'ETERNAL.BO' },
  { name: 'Federal Bank', symbol: 'FEDERALBNK.BO' },
  { name: 'GAIL India', symbol: 'GAIL.BO' },
  { name: 'Godrej Consumer Products', symbol: 'GODREJCP.BO' },
  { name: 'Godrej Properties', symbol: 'GODREJPROP.BO' },
  { name: 'Grasim Industries', symbol: 'GRASIM.BO' },
  { name: 'HCL Technologies', symbol: 'HCLTECH.BO' },
  { name: 'Hero MotoCorp', symbol: 'HEROMOTOCO.BO' },
  { name: 'Hindalco Industries', symbol: 'HINDALCO.BO' },
  { name: 'Hindustan Unilever', symbol: 'HINDUNILVR.BO' },
  { name: 'The Indian Hotels Company', symbol: 'INDHOTEL.BO' },
  { name: 'Indus Towers', symbol: 'INDUSTOWER.BO' },
  { name: 'Indian Oil Corporation', symbol: 'IOC.BO' },
  { name: 'IRCTC', symbol: 'IRCTC.BO' },
  { name: 'Indian Railway Finance Corporation', symbol: 'IRFC.BO' },
  { name: 'Jindal Steel', symbol: 'JINDALSTEL.BO' },
  { name: 'Jio Financial Services', symbol: 'JIOFIN.BO' },
  { name: 'JSW Energy', symbol: 'JSWENERGY.BO' },
  { name: 'JSW Steel', symbol: 'JSWSTEEL.BO' },
  { name: 'Kotak Mahindra Bank', symbol: 'KOTAKBANK.BO' },
  { name: 'L&T Finance', symbol: 'LTF.BO' },
  { name: 'Life Insurance Corporation of India', symbol: 'LICI.BO' },
  { name: 'LTIMindtree', symbol: 'LTIM.BO' },
  { name: 'Lupin', symbol: 'LUPIN.BO' },
  { name: 'Mankind Pharma', symbol: 'MANKIND.BO' },
  { name: 'Marico', symbol: 'MARICO.BO' },
  { name: 'Max Healthcare Institute', symbol: 'MAXHEALTH.BO' },
  { name: 'Mazagon Dock Shipbuilders', symbol: 'MAZDOCK.BO' },
  { name: 'Samvardhana Motherson International', symbol: 'MOTHERSON.BO' },
  { name: 'Muthoot Finance', symbol: 'MUTHOOTFIN.BO' },
  { name: 'Nestle India', symbol: 'NESTLEIND.BO' },
  { name: 'NHPC', symbol: 'NHPC.BO' },
  { name: 'NMDC', symbol: 'NMDC.BO' },
  { name: 'NTPC', symbol: 'NTPC.BO' },
  { name: 'Oil and Natural Gas Corporation', symbol: 'ONGC.BO' },
  { name: 'Page Industries', symbol: 'PAGEIND.BO' },
  { name: 'Persistent Systems', symbol: 'PERSISTENT.BO' },
  { name: 'Pidilite Industries', symbol: 'PIDILITIND.BO' },
  { name: 'Punjab National Bank', symbol: 'PNB.BO' },
  { name: 'Power Grid Corporation', symbol: 'POWERGRID.BO' },
  { name: 'Power Finance Corporation', symbol: 'PFC.BO' },
  { name: 'REC Limited', symbol: 'REC.BO' },
  { name: 'Steel Authority of India', symbol: 'SAIL.BO' },
  { name: 'SBI Life Insurance', symbol: 'SBILIFE.BO' },
  { name: 'Shree Cement', symbol: 'SHREECEM.BO' },
  { name: 'Siemens India', symbol: 'SIEMENS.BO' },
  { name: 'SRF', symbol: 'SRF.BO' },
  { name: 'Sun TV Network', symbol: 'SUNTV.BO' },
];
const POPULAR_NSE_FALLBACK = [
  { name: 'Reliance Industries', symbol: 'RELIANCE.NS' },
  { name: 'HDFC Bank', symbol: 'HDFCBANK.NS' },
  { name: 'ICICI Bank', symbol: 'ICICIBANK.NS' },
  { name: 'Infosys', symbol: 'INFY.NS' },
  { name: 'Tata Consultancy Services', symbol: 'TCS.NS' },
  { name: 'State Bank of India', symbol: 'SBIN.NS' },
  { name: 'Bharti Airtel', symbol: 'BHARTIARTL.NS' },
  { name: 'Larsen & Toubro', symbol: 'LT.NS' },
  { name: 'ITC', symbol: 'ITC.NS' },
  { name: 'Axis Bank', symbol: 'AXISBANK.NS' },
  { name: 'Kotak Mahindra Bank', symbol: 'KOTAKBANK.NS' },
  { name: 'Bajaj Finance', symbol: 'BAJFINANCE.NS' },
  { name: 'Maruti Suzuki India', symbol: 'MARUTI.NS' },
  { name: 'Sun Pharmaceutical', symbol: 'SUNPHARMA.NS' },
  { name: 'Titan Company', symbol: 'TITAN.NS' },
  { name: 'NTPC', symbol: 'NTPC.NS' },
  { name: 'ONGC', symbol: 'ONGC.NS' },
  { name: 'Tata Motors Passenger Vehicles', symbol: 'TMPV.NS' },
  { name: 'Bharat Electronics', symbol: 'BEL.NS' },
  { name: 'Adani Ports', symbol: 'ADANIPORTS.NS' },
];

function formatCurrency(value, currency) {
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
  }).format(value);
}

function getStockCurrency(stock) {
  if (stock?.currency) {
    return stock.currency;
  }

  const dataSymbol = stock?.data_symbol || stock?.symbol || '';
  return dataSymbol.endsWith('.BO') || dataSymbol.endsWith('.NS') ? 'INR' : 'USD';
}

function App() {
  const [token, setToken] = useState(localStorage.getItem('token') || '');
  const [adminToken, setAdminToken] = useState(localStorage.getItem('admin_token') || '');
  const [theme, setTheme] = useState(localStorage.getItem('theme') || 'light');

  const toggleTheme = () => {
    setTheme((current) => {
      const themes = ['light', 'dark', 'royal'];
      const next = themes[(themes.indexOf(current) + 1) % themes.length];
      localStorage.setItem('theme', next);
      return next;
    });
  };

  const handleLogin = (newToken) => {
    setToken(newToken);
    localStorage.setItem('token', newToken);
  };

  const handleLogout = () => {
    const activeToken = localStorage.getItem('token');
    if (activeToken) {
      void fetch(`${API_BASE_URL}/auth/logout`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${activeToken}` },
      }).catch((error) => console.warn('Unable to record user logout', error));
    }
    setToken('');
    localStorage.removeItem('token');
    Object.keys(localStorage).filter((key) => key.startsWith('user_')).forEach((key) => localStorage.removeItem(key));
    window.location.replace('/login');
  };

  const handleAdminLogout = () => {
    setAdminToken('');
    localStorage.removeItem('admin_token');
    Object.keys(localStorage).filter((key) => key.startsWith('admin_')).forEach((key) => localStorage.removeItem(key));
    window.location.replace('/login');
  };

  return (
    <div className="site" data-theme={theme}>
      <BrowserRouter>
        <AppErrorBoundary>
        <Routes>
          <Route
            path="/login"
            element={
              <AuthPage
                onLogin={handleLogin}
                onAdminLogin={(newToken) => {
                  setAdminToken(newToken);
                  localStorage.setItem('admin_token', newToken);
                }}
                token={token}
                theme={theme}
                onToggleTheme={toggleTheme}
              />
            }
          />
          <Route
            path="/dashboard"
            element={
              token ? (
                <DashboardPage token={token} onLogout={handleLogout} theme={theme} onToggleTheme={toggleTheme} />
              ) : (
                <Navigate to="/login" replace />
              )
            }
          />
          <Route
            path="/admin/login"
            element={<Navigate to="/login?mode=admin" replace />}
          />
          <Route
            path="/admin/*"
            element={adminToken ? (
              <AdminPanel
                apiBaseUrl={API_BASE_URL}
                token={adminToken}
                theme={theme}
                onToggleTheme={toggleTheme}
                onLogout={handleAdminLogout}
              />
            ) : (
              <Navigate to="/admin/login" replace />
            )}
          />
          <Route path="*" element={<Navigate to={token ? '/dashboard' : '/login'} replace />} />
        </Routes>
        </AppErrorBoundary>
      </BrowserRouter>
    </div>
  );
}

class AppErrorBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error('Dashboard render failed', error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="app-error-page">
          <section className="panel">
            <h2>The dashboard could not load</h2>
            <p>{this.state.error.message || 'An unexpected interface error occurred.'}</p>
            <button type="button" className="logout-button" onClick={() => window.location.reload()}>Reload site</button>
          </section>
        </div>
      );
    }
    return this.props.children;
  }
}

function AuthPage({ onLogin, onAdminLogin, token, theme, onToggleTheme }) {
  const navigate = useNavigate();
  const [authMode, setAuthMode] = useState(
    new URLSearchParams(window.location.search).get('mode') === 'admin' ? 'admin' : 'user',
  );
  const [form, setForm] = useState({ email: '', username: '', password: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const isRegistering = authMode === 'register';
  const isAdmin = authMode === 'admin';

  if (token) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');

    try {
      const endpoint = isRegistering ? '/auth/register' : isAdmin ? '/admin/login' : '/auth/login';
      const payload = isRegistering
        ? form
        : { username: form.username, password: form.password };

      const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Authentication failed');
      }

      if (isRegistering) {
        setAuthMode('user');
        setForm({ email: '', username: '', password: '' });
        setError('Registration successful. Please sign in.');
      } else if (isAdmin) {
        onAdminLogin(data.access_token);
        navigate('/admin', { replace: true });
      } else {
        onLogin(data.access_token);
      }
    } catch (err) {
      setError(err.message || 'Something went wrong');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <ThemeToggle theme={theme} onToggle={onToggleTheme} />
      <section className="auth-visual" aria-hidden="true" />
      <div className="auth-card">
        <div className="brand-block">
          <span className="pill brand-logo">EQUISENSE <b>AI</b></span>
          <h1>Intelligence Behind Every Investment</h1>
          <p className="brand-category">AI-Powered Financial Research Platform</p>
          <p>
            {isRegistering
              ? 'Create an account to start researching.'
              : isAdmin
                ? 'Secure administrator access to platform management.'
                : 'Sign in to continue to your financial research workspace.'}
          </p>
        </div>

        <div className="auth-mode-switch" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            className={authMode === 'user' ? 'active' : ''}
            onClick={() => {
              setAuthMode('user');
              setError('');
            }}
          >
            User
          </button>
          <button
            type="button"
            className={authMode === 'admin' ? 'active' : ''}
            onClick={() => {
              setAuthMode('admin');
              setError('');
            }}
          >
            Administrator
          </button>
          <button
            type="button"
            className={authMode === 'register' ? 'active' : ''}
            onClick={() => {
              setAuthMode('register');
              setError('');
            }}
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit} className="auth-form">
          {isRegistering && (
            <label>
              Email
              <input
                type="email"
                name="email"
                value={form.email}
                onChange={handleChange}
                placeholder="name@example.com"
                required
              />
            </label>
          )}

          <label>
            Username
            <input
              type="text"
              name="username"
              value={form.username}
              onChange={handleChange}
              placeholder="demouser"
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              name="password"
              value={form.password}
              onChange={handleChange}
              placeholder="********"
              required
            />
          </label>

          {error && <div className={isRegistering ? 'info-box' : 'error-box'}>{error}</div>}

          <button type="submit" disabled={loading}>
            {loading
              ? (isRegistering ? 'Creating account...' : 'Signing in...')
              : isRegistering
                ? 'Register'
                : isAdmin
                  ? 'Login as Administrator'
                  : 'Login'}
          </button>
        </form>
      </div>
    </div>
  );
}

function DashboardPage({ token, onLogout, theme, onToggleTheme }) {
  const [symbol, setSymbol] = useState('AAPL');
  const [rangeMode, setRangeMode] = useState('since_year');
  const [startYear, setStartYear] = useState('2015');
  const [yearsBack, setYearsBack] = useState('5');
  const [selectedYear, setSelectedYear] = useState(String(CURRENT_YEAR));
  const [selectedMonth, setSelectedMonth] = useState(String(new Date().getMonth() + 1));
  const [stock, setStock] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [researchReport, setResearchReport] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState('');
  const [savedResearchTasks, setSavedResearchTasks] = useState([]);
  const [savedResearchLoading, setSavedResearchLoading] = useState(false);
  const [savedResearchError, setSavedResearchError] = useState('');
  const [selectedResearchTaskId, setSelectedResearchTaskId] = useState(null);
  const [openingResearchTaskId, setOpeningResearchTaskId] = useState(null);
  const reportContentRef = useRef(null);
  const [history, setHistory] = useState([]);
  const [news, setNews] = useState([]);
  const [newsPage, setNewsPage] = useState(1);
  const [newsHasMore, setNewsHasMore] = useState(false);
  const [newsSymbol, setNewsSymbol] = useState('');
  const [newsLoading, setNewsLoading] = useState(false);
  const [newsError, setNewsError] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [marketOverview, setMarketOverview] = useState(null);
  const [marketLoading, setMarketLoading] = useState(true);
  const [marketError, setMarketError] = useState('');
  const [niftyFilter, setNiftyFilter] = useState('');
  const [stockExchanges, setStockExchanges] = useState({});
  const [selectedBseSymbol, setSelectedBseSymbol] = useState('');
  const [selectedNseSymbol, setSelectedNseSymbol] = useState('');
  const [profile, setProfile] = useState(null);
  const [watchlist, setWatchlist] = useState([]);
  const [viewHistory, setViewHistory] = useState([]);
  const [portfolioView, setPortfolioView] = useState('watchlist');
  const [portfolioLoading, setPortfolioLoading] = useState(true);
  const [portfolioError, setPortfolioError] = useState('');
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantInput, setAssistantInput] = useState('');
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [assistantTurns, setAssistantTurns] = useState([]);
  const [assistantPosition, setAssistantPosition] = useState(null);
  const [assistantPanelPlacement, setAssistantPanelPlacement] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [activeNav, setActiveNav] = useState('dashboard');
  const assistantWidgetRef = useRef(null);
  const assistantWindowRef = useRef(null);
  const assistantDragRef = useRef(null);
  const assistantSuppressClickRef = useRef(false);
  const assistantMenuClickRef = useRef(false);
  const assistantMenuClickTimerRef = useRef(null);
  const assistantEndRef = useRef(null);

  const handleAssistantPointerDown = (event) => {
    if (event.button !== 0) return;
    const clickedButton = event.target.closest?.('button');
    if (clickedButton && clickedButton !== event.currentTarget) return;
    const launcher = assistantWidgetRef.current?.querySelector('.assistant-launcher');
    if (!launcher) return;
    const rect = launcher.getBoundingClientRect();
    assistantDragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      left: rect.left,
      top: rect.top,
      moved: false,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handleAssistantPointerMove = (event) => {
    const drag = assistantDragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const deltaX = event.clientX - drag.startX;
    const deltaY = event.clientY - drag.startY;
    if (!drag.moved && Math.hypot(deltaX, deltaY) < 5) return;
    drag.moved = true;
    const launcher = assistantWidgetRef.current?.querySelector('.assistant-launcher');
    if (!launcher) return;
    const launcherWidth = launcher.getBoundingClientRect().width;
    const windowWidth = assistantWindowRef.current?.getBoundingClientRect().width || launcherWidth;
    const minLeft = Math.max(8, assistantOpen ? windowWidth - launcherWidth + 8 : 8);
    const maxLeft = Math.max(minLeft, window.innerWidth - launcherWidth - 8);
    const maxTop = Math.max(8, window.innerHeight - launcher.getBoundingClientRect().height - 8);
    setAssistantPosition({
      left: Math.min(maxLeft, Math.max(minLeft, drag.left + deltaX)),
      top: Math.min(maxTop, Math.max(8, drag.top + deltaY)),
    });
  };

  const handleAssistantPointerEnd = (event) => {
    const drag = assistantDragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    assistantDragRef.current = null;
    if (drag.moved) {
      assistantSuppressClickRef.current = true;
      window.setTimeout(() => { assistantSuppressClickRef.current = false; }, 0);
    }
  };

  useEffect(() => {
    if (!assistantOpen) {
      setAssistantPanelPlacement(null);
      return undefined;
    }
    const updatePlacement = () => {
      const launcher = assistantWidgetRef.current?.querySelector('.assistant-launcher');
      if (!launcher) return;
      const rect = launcher.getBoundingClientRect();
      const spaceAbove = rect.top - 12;
      const spaceBelow = window.innerHeight - rect.bottom - 12;
      const opensDownward = spaceAbove < 360 && spaceBelow > spaceAbove;
      const availableSpace = opensDownward ? spaceBelow : spaceAbove;
      setAssistantPanelPlacement({
        opensDownward,
        maxHeight: Math.max(180, Math.min(640, availableSpace)),
      });
    };
    updatePlacement();
    window.addEventListener('resize', updatePlacement);
    return () => window.removeEventListener('resize', updatePlacement);
  }, [assistantOpen, assistantPosition]);

  useEffect(() => () => {
    if (assistantMenuClickTimerRef.current) {
      window.clearTimeout(assistantMenuClickTimerRef.current);
    }
  }, []);

  const loadPersonalStocks = async () => {
    const headers = { Authorization: `Bearer ${token}` };
    try {
      const [profileResponse, watchlistResponse, historyResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/auth/me`, { headers }),
        fetch(`${API_BASE_URL}/portfolio/watchlist`, { headers }),
        fetch(`${API_BASE_URL}/portfolio/history`, { headers }),
      ]);
      const [profileData, watchlistData, historyData] = await Promise.all([
        profileResponse.json(), watchlistResponse.json(), historyResponse.json(),
      ]);
      if (profileResponse.ok) setProfile(profileData);
      if (watchlistResponse.ok) setWatchlist(watchlistData);
      if (historyResponse.ok) setViewHistory(historyData);
      if (!profileResponse.ok || !watchlistResponse.ok || !historyResponse.ok) {
        throw new Error('Unable to load your saved stocks.');
      }
      setPortfolioError('');
    } catch (err) {
      setPortfolioError(err.message || 'Unable to load your saved stocks.');
    } finally {
      setPortfolioLoading(false);
    }
  };

  const updateWatchlist = async () => {
    if (!stock) return;
    const alreadySaved = watchlist.some((entry) => entry.symbol === stock.symbol);
    try {
      const response = await fetch(
        alreadySaved
          ? `${API_BASE_URL}/portfolio/watchlist/${encodeURIComponent(stock.symbol)}`
          : `${API_BASE_URL}/portfolio/watchlist`,
        {
          method: alreadySaved ? 'DELETE' : 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            ...(alreadySaved ? {} : { 'Content-Type': 'application/json' }),
          },
          ...(!alreadySaved ? { body: JSON.stringify({ symbol: stock.symbol }) } : {}),
        },
      );
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Unable to update your watchlist.');
      }
      await loadPersonalStocks();
    } catch (err) {
      setPortfolioError(err.message || 'Unable to update your watchlist.');
    }
  };

  const clearViewHistory = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/portfolio/history`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error('Unable to clear recent history.');
      setViewHistory([]);
    } catch (err) {
      setPortfolioError(err.message || 'Unable to clear recent history.');
    }
  };

  const loadMarketOverview = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/market/overview`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Market overview unavailable');
      setMarketOverview(data);
      setMarketError(data.available === false ? 'Market quotes are temporarily unavailable from Yahoo Finance.' : '');
    } catch (err) {
      setMarketError(err.message || 'Market overview unavailable');
    } finally {
      setMarketLoading(false);
    }
  };

  const getCompanyNews = async (newsSymbol, page = 1) => {
    if (page === 1) setNewsSymbol(newsSymbol);
    setNewsLoading(true);
    setNewsError('');

    try {
      const response = await fetch(
        `${API_BASE_URL}/news/company?symbol=${encodeURIComponent(newsSymbol)}&page=${page}`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Unable to load company news');
      }
      const articles = data.articles || [];
      setNews((current) => page === 1 ? articles : [...current, ...articles]);
      setNewsPage(page);
      setNewsHasMore(Boolean(data.has_more));
    } catch (err) {
      if (page === 1) setNews([]);
      setNewsError(err.message || 'Unable to load company news');
    } finally {
      setNewsLoading(false);
    }
  };

  const generateResearchReport = async () => {
    if (!stock) return;
    setReportLoading(true);
    setReportError('');
    setResearchReport(null);
    const body = {
      symbol: stock.data_symbol || stock.symbol,
      range_mode: rangeMode,
      start_year: Number(startYear),
      years: Number(yearsBack),
      year: Number(selectedYear),
      month: Number(selectedMonth),
      force_exchange: true,
    };
    try {
      const response = await fetch(`${API_BASE_URL}/research/tasks`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Unable to generate research report.');
      setResearchReport(result.research_report?.report_json || null);
      setSelectedResearchTaskId(result.id);
      if (!result.research_report?.report_json) throw new Error('The research task completed without a report.');
    } catch (err) {
      setReportError(err.message || 'Unable to generate research report.');
    } finally {
      setReportLoading(false);
      void loadSavedResearchTasks();
    }
  };

  const loadSavedResearchTasks = async () => {
    setSavedResearchLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/research/tasks?limit=50`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Unable to load saved reports.');
      setSavedResearchTasks(data.filter((task) => task.research_report?.report_json));
      setSavedResearchError('');
    } catch (err) {
      setSavedResearchError(err.message || 'Unable to load saved reports.');
    } finally {
      setSavedResearchLoading(false);
    }
  };

  const askAssistant = async (event, suggestedQuestion, historyOverride = assistantTurns) => {
    event?.preventDefault();
    const message = (suggestedQuestion || assistantInput).trim();
    if (!message || assistantBusy) return;
    const previous = historyOverride.slice(-10);
    setAssistantTurns((turns) => [...turns, { role: 'user', content: message }]);
    setAssistantInput(''); setAssistantBusy(true);
    try {
      const response = await fetch(`${API_BASE_URL}/assistant/chat`, {
        method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, symbol: stock?.data_symbol || stock?.symbol || symbol, conversation: previous }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Assistant request failed.');
      setAssistantTurns((turns) => [...turns, { role: 'assistant', content: data.answer, source: data.source, retryable: data.retryable }]);
    } catch (err) {
      setAssistantTurns((turns) => [...turns, { role: 'assistant', content: err.message || 'The assistant is unavailable right now.', source: 'ai_unavailable', retryable: true }]);
    } finally { setAssistantBusy(false); }
  };

  useEffect(() => { assistantEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }, [assistantTurns, assistantBusy]);


  const openSavedResearchTask = async (taskId) => {
    setSelectedResearchTaskId(taskId);
    setReportError('');
    setResearchReport(null);
    setOpeningResearchTaskId(taskId);
    try {
      const response = await fetch(`${API_BASE_URL}/research/tasks/${taskId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const task = await response.json();
      if (!response.ok) throw new Error(task.detail || 'Unable to open this saved report.');
      setResearchReport(task.research_report?.report_json || null);
      if (!task.research_report?.report_json) {
        throw new Error(task.error_message || 'This task has no saved report.');
      }
      window.requestAnimationFrame(() => {
        reportContentRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    } catch (err) {
      setResearchReport(null);
      setReportError(err.message || 'Unable to open this saved report.');
    } finally {
      setOpeningResearchTaskId(null);
    }
  };

  const reportMarkdown = () => {
    if (!researchReport) return '';
    const executive = researchReport.executive_report || {};
    return [`# Executive Research Report · ${researchReport.symbol || researchReport.data_symbol || symbol}`,
      `Generated: ${researchReport.generated_at || 'timestamp unavailable'}`,
      `Directional reading: ${executive.directional_reading || 'Not classified'}`,
      `Agent data coverage: ${executive.evidence_coverage_percent ?? 'Unavailable'}%`,
      '', '## Executive summary', researchReport.executive_summary || 'Unavailable', '',
      '## Agent findings', ...Object.values(executive.agent_summaries || {}).flatMap((agent) => [
        `### ${agent.name} · ${agent.execution_status}`,
        `Agent score: ${agent.score ?? 'Unavailable'}${agent.score != null ? `/100 · ${agent.score_label}` : ''}`,
        agent.summary,
        agent.score_basis ? `Score method: ${agent.score_basis}` : '',
        ...(agent.limitations || []).map((item) => `- Limitation: ${item}`),
        '',
      ]),
      '## Key strengths', ...(executive.key_strengths || []).map((item) => `- ${item}`), '',
      '## Key risks and conflicts', ...(executive.key_risks_and_conflicts || []).map((item) => `- ${item}`), '',
      '## Conclusion', executive.conclusion || 'Unavailable', '',
      '## Sources', ...(researchReport.sources || []).map((source) => `- [${source.title || source.provider}](${source.url}) · Retrieved ${source.retrieved_at || 'unknown'}${source.published_at ? ` · Published ${source.published_at}` : ''}`),
      `Providers: ${(researchReport.methodology?.sources || []).join(', ')}`, '',
      researchReport.disclaimer || 'Informational research only.'].join('\n');
  };
  const copyReportSummary = async () => {
    try { await navigator.clipboard.writeText(reportMarkdown()); } catch { setReportError('Clipboard access is unavailable in this browser.'); }
  };
  const downloadReportMarkdown = () => {
    const blob = new Blob([reportMarkdown()], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url;
    link.download = `${researchReport?.symbol || symbol}-research-report.md`; link.click(); URL.revokeObjectURL(url);
  };

  useEffect(() => {
    const initialSymbol = new URLSearchParams(window.location.search).get('symbol');
    getResearch(undefined, initialSymbol || undefined, Boolean(initialSymbol));
    loadMarketOverview();
    loadPersonalStocks();
    loadSavedResearchTasks();
    const refreshTimer = window.setInterval(loadMarketOverview, 300_000);
    return () => window.clearInterval(refreshTimer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const getResearch = async (event, symbolOverride, forceExchange = false) => {
    event?.preventDefault();
    const requestedSymbol = (symbolOverride || symbol).trim().toUpperCase();
    if (!requestedSymbol) {
      setError('Enter a ticker symbol.');
      return;
    }

    setLoading(true);
    setSymbol(requestedSymbol);
    setError('');
    setNews([]);
    setNewsPage(1);
    setNewsHasMore(false);
    setNewsError('');
    setAnalysis(null);
    setResearchReport(null);
    setReportError('');

    try {
      const params = new URLSearchParams({
        symbol: requestedSymbol,
        range_mode: rangeMode,
      });
      if (forceExchange) params.set('force_exchange', 'true');
      if (rangeMode === 'since_year') {
        params.set('start_year', startYear);
      } else if (rangeMode === 'last_years') {
        params.set('years', yearsBack);
      } else if (rangeMode === 'calendar_year') {
        params.set('year', selectedYear);
      } else if (rangeMode === 'month') {
        params.set('year', selectedYear);
        params.set('month', selectedMonth);
      }

      const response = await fetch(
        `${API_BASE_URL}/stock/research?${params}`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Unable to fetch stock research');
      }

      setStock(data);
      setHistory(data.points);
      void loadPersonalStocks();
      setAnalysisLoading(true);
      fetch(`${API_BASE_URL}/stock/analysis?${params}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then(async (analysisResponse) => {
          const result = await analysisResponse.json();
          if (!analysisResponse.ok) throw new Error(result.detail || 'Analysis unavailable');
          setAnalysis(result);
        })
        .catch(() => setAnalysis(null))
        .finally(() => setAnalysisLoading(false));
      void getCompanyNews(data.data_symbol || requestedSymbol);
    } catch (err) {
      setStock(null);
      setHistory([]);
      setError(err.message || 'Failed to load market data');
    } finally {
      setLoading(false);
    }
  };

  const currency = getStockCurrency(stock);
  const selectNiftyStock = (item, exchange = stockExchanges[item.symbol] || 'NS') => {
    setStockExchanges((current) => ({ ...current, [item.symbol]: exchange }));
    setSelectedBseSymbol('');
    setSelectedNseSymbol('');
    void getResearch(undefined, `${item.symbol.replace(/\.NS$/, '')}.${exchange}`, true);
  };

  return (
    <div className={`dashboard-shell${sidebarCollapsed ? ' nav-collapsed' : ''}`}>
      <button
        type="button"
        className="mobile-nav-launcher"
        onClick={() => setMobileSidebarOpen(true)}
        aria-label="Open dashboard navigation"
      >
        ☰
      </button>
      {mobileSidebarOpen && <button className="dashboard-nav-backdrop" type="button" aria-label="Close dashboard navigation" onClick={() => setMobileSidebarOpen(false)} />}
      <aside className={`dashboard-left-nav${sidebarCollapsed ? ' collapsed' : ''}${mobileSidebarOpen ? ' mobile-open' : ''}`} aria-label="Dashboard navigation">
        <div className="dashboard-nav-brand">
          <span className="dashboard-nav-logo">E</span>
          <strong>EQUISENSE</strong>
          <button type="button" className="dashboard-nav-collapse" onClick={() => setSidebarCollapsed((value) => !value)} aria-label={sidebarCollapsed ? 'Expand navigation' : 'Collapse navigation'}>{sidebarCollapsed ? '›' : '‹'}</button>
        </div>
        <nav>
          {[
            ['dashboard', 'Dashboard & Market', '▦', 'market-content'],
            ['search', 'Stock Search', '⌕', 'stock-search'],
            ['analysis', 'Analysis & AI Agents', '⌁', 'analysis-heading'],
            ['news', 'News & Sentiment', '◉', 'company-news-heading'],
            ['reports', 'Reports & History', '▤', 'research-report-heading'],
            ['chatbot', 'AI Chatbot', '◎', 'assistant-launcher'],
            ['account', 'My Activity & Account', '◴', 'personal-stocks'],
          ].map(([id, label, icon, target]) => (
            <button
              type="button"
              key={id}
              className={activeNav === id ? 'active' : ''}
              title={sidebarCollapsed ? label : undefined}
              onClick={() => {
                setActiveNav(id);
                if (id === 'chatbot') {
                  if (assistantMenuClickRef.current) {
                    window.clearTimeout(assistantMenuClickTimerRef.current);
                    assistantMenuClickRef.current = false;
                    setAssistantOpen(false);
                    setMobileSidebarOpen(false);
                  } else {
                    assistantMenuClickRef.current = true;
                    setAssistantOpen(true);
                    assistantMenuClickTimerRef.current = window.setTimeout(() => {
                      assistantMenuClickRef.current = false;
                      setMobileSidebarOpen(false);
                    }, 600);
                  }
                } else {
                  setMobileSidebarOpen(false);
                }
                const element = document.getElementById(target) || document.querySelector(`[aria-label="${target}"]`) || document.querySelector(`.${target}`);
                if (id === 'account') {
                  setPortfolioView('history');
                  const dashboardContent = document.querySelector('.research-layout');
                  const topbar = document.querySelector('.topbar');
                  if (dashboardContent) {
                    const top = window.scrollY + dashboardContent.getBoundingClientRect().top - (topbar?.getBoundingClientRect().height || 0) - 12;
                    window.scrollTo({ top, behavior: 'smooth' });
                  }
                } else if (id !== 'chatbot') {
                  element?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
              }}
              onDoubleClick={id === 'chatbot' ? () => {
                window.clearTimeout(assistantMenuClickTimerRef.current);
                assistantMenuClickRef.current = false;
                setAssistantOpen(false);
                setMobileSidebarOpen(false);
              } : undefined}
            >
              <span className="dashboard-nav-icon" aria-hidden="true">{icon}</span>
              <span className="dashboard-nav-label">{label}</span>
            </button>
          ))}
        </nav>
        <button type="button" className="dashboard-nav-logout" onClick={onLogout} title={sidebarCollapsed ? 'Logout' : undefined}>
          <span aria-hidden="true">↪</span><span className="dashboard-nav-label">Logout</span>
        </button>
      </aside>
      <div className="dashboard-hero">
        <img
          className="dashboard-banner"
          src="/EquiSense%20AI_%20Bullish%20Intelligence.png"
          alt="EquiSense AI, Intelligence Behind Every Investment"
        />
        <a className="scroll-cue" href="#market-content" aria-label="Scroll down to dashboard content">
          <span>Scroll to explore</span>
          <span className="scroll-cue-arrow" aria-hidden="true">⌄</span>
        </a>
      </div>
      <header className="topbar" id="topbar-profile">
        <div className="topbar-brand-group">
          <div className="topbar-brand-copy">
          <p className="eyebrow">AI-Powered Financial Research Platform</p>
          <h2 className="dashboard-brand">EQUISENSE <span>AI</span></h2>
          <p className="dashboard-tagline">Intelligence Behind Every Investment</p>
          </div>
        </div>
        <div className="topbar-actions">
          <span className="user-greeting">{profile ? `Welcome, ${profile.username}` : 'Welcome'}</span>
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
          <button className="logout-button" onClick={onLogout}>Logout</button>
        </div>
      </header>

      <section className="market-strip" id="market-content" aria-label="Indian market indices">
        {(Array.isArray(marketOverview?.indexes) ? marketOverview.indexes : []).map((index) => (
          <MarketIndex key={index.symbol} index={index} />
        ))}
        {!marketOverview && (
          <p className="market-strip-state">{marketLoading ? 'Loading market indices…' : marketError}</p>
        )}
        {marketOverview?.available === false && <p className="market-strip-state" role="status">{marketError || 'Market quotes are temporarily unavailable.'}</p>}
        {marketOverview && (
          <span className="market-source">
            {marketOverview.stale ? 'Showing cached market data' : 'Delayed daily data'}{marketOverview.indexes?.find((index) => index.as_of)?.as_of ? ` · As of ${marketOverview.indexes.find((index) => index.as_of).as_of}` : ''}
          </span>
        )}
      </section>

      <div className="research-layout">
      <aside className="nifty-sidebar" aria-label="Nifty 50 quick view">
        <div className="nifty-sidebar-heading">
          <div><span className="nifty-mark">N</span><strong>Nifty 50</strong></div>
          <span>50 stocks</span>
        </div>
        <section className="personal-stocks" id="personal-stocks" aria-label="Your watchlist and recent stocks">
          <div className="personal-stocks-heading">
            <div className="personal-account-summary">
              <h3>My Activity &amp; Account</h3>
              <span>{profile ? `${profile.username}${profile.email ? ` · ${profile.email}` : ''}` : 'Loading account…'}</span>
            </div>
            {portfolioView === 'history' && viewHistory.length > 0 && (
              <button type="button" onClick={clearViewHistory}>Clear history</button>
            )}
          </div>
          <div className="personal-stock-tabs" role="tablist" aria-label="Your stocks">
            <button type="button" role="tab" aria-selected={portfolioView === 'watchlist'} className={portfolioView === 'watchlist' ? 'active' : ''} onClick={() => setPortfolioView('watchlist')}>Watchlist ({watchlist.length})</button>
            <button type="button" role="tab" aria-selected={portfolioView === 'history'} className={portfolioView === 'history' ? 'active' : ''} onClick={() => setPortfolioView('history')}>Recent ({viewHistory.length})</button>
          </div>
          {portfolioError && <p className="portfolio-error">{portfolioError}</p>}
          <div className="personal-stock-list">
            {portfolioLoading && <p className="sidebar-state">Loading your stocks…</p>}
            {!portfolioLoading && portfolioView === 'watchlist' && watchlist.length === 0 && <p className="sidebar-state">Add a stock from its research panel to keep it here.</p>}
            {!portfolioLoading && portfolioView === 'history' && viewHistory.length === 0 && <p className="sidebar-state">Stocks you research will appear here.</p>}
            {!portfolioLoading && (portfolioView === 'watchlist' ? watchlist : viewHistory).map((entry) => (
              <div className="personal-stock-row" key={`${portfolioView}-${entry.symbol}`}>
                {portfolioView === 'watchlist' ? (
                  <a className="personal-stock-open" href={`/dashboard?symbol=${encodeURIComponent(entry.symbol)}`} target="_blank" rel="noreferrer">
                    <strong>{entry.company_name || entry.symbol}</strong>
                    <small>{entry.symbol}</small>
                  </a>
                ) : (
                  <button type="button" className="personal-stock-open" onClick={() => void getResearch(undefined, entry.symbol, true)}>
                    <strong>{entry.company_name || entry.symbol}</strong>
                    <small>{entry.symbol}{entry.view_count > 1 ? ` · Viewed ${entry.view_count} times` : ''}</small>
                  </button>
                )}
                {portfolioView === 'watchlist' && (
                  <button type="button" className="remove-saved-stock" onClick={() => {
                    fetch(`${API_BASE_URL}/portfolio/watchlist/${encodeURIComponent(entry.symbol)}`, {
                      method: 'DELETE', headers: { Authorization: `Bearer ${token}` },
                    }).then((response) => {
                      if (!response.ok) throw new Error('Unable to remove this stock.');
                      return loadPersonalStocks();
                    }).catch((err) => setPortfolioError(err.message));
                  }} aria-label={`Remove ${entry.symbol} from watchlist`}>×</button>
                )}
              </div>
            ))}
          </div>
        </section>
        <label className="nifty-search">
          <span className="sr-only">Filter Nifty 50 stocks</span>
          <input value={niftyFilter} onChange={(event) => setNiftyFilter(event.target.value)} placeholder="Find a Nifty 50 stock" />
        </label>
        <div className="nifty-list" aria-live="polite">
          {(Array.isArray(marketOverview?.nifty50) ? marketOverview.nifty50 : []).filter((item) => `${item.name} ${item.symbol}`.toLowerCase().includes(niftyFilter.toLowerCase())).map((item) => {
            const itemBase = item.symbol.replace(/\.NS$/, '');
            const itemSelected = Boolean(stock && stock.symbol.replace(/\.(NS|BO)$/, '') === itemBase);
            const selectedQuote = itemSelected ? stock : item;
            const quoteSource = itemSelected && stock.data_symbol?.endsWith('.BO') ? 'BSE' : 'NSE';
            return (
            <div
              className={`nifty-stock${itemSelected ? ' selected' : ''}`}
              key={item.symbol}
            >
              <button
                className="nifty-stock-main"
                type="button"
                onClick={() => selectNiftyStock(item)}
                title={`Research ${item.name} on ${stockExchanges[item.symbol] === 'BO' ? 'BSE' : 'NSE'}`}
              >
                <span className="nifty-stock-name"><strong>{item.name}</strong><small>{itemBase} · {itemSelected ? `${quoteSource} quote` : 'NSE quote'}</small></span>
                <span className="nifty-stock-quote">
                  <strong>{selectedQuote.price != null ? formatIndexValue(selectedQuote.price) : '—'}</strong>
                  <small className={(selectedQuote.change ?? 0) >= 0 ? 'market-up' : 'market-down'}>
                    {formatChangePercent(selectedQuote.change_percent, selectedQuote.change)}
                  </small>
                </span>
              </button>
              <div className="exchange-switch" aria-label={`${item.name} exchange`}>
                <button
                  type="button"
                  className={(stockExchanges[item.symbol] || 'NS') === 'NS' ? 'active' : ''}
                  onClick={() => selectNiftyStock(item, 'NS')}
                  aria-label={`Research ${item.name} on NSE`}
                >NSE</button>
                <button
                  type="button"
                  className={stockExchanges[item.symbol] === 'BO' ? 'active' : ''}
                  onClick={() => selectNiftyStock(item, 'BO')}
                  aria-label={`Research ${item.name} on BSE`}
                >BSE</button>
              </div>
            </div>
            );
          })}
          {marketLoading && <p className="sidebar-state">Loading Nifty 50 stocks…</p>}
          {!marketLoading && marketOverview && Array.isArray(marketOverview.nifty50) && marketOverview.nifty50.filter((item) => `${item.name} ${item.symbol}`.toLowerCase().includes(niftyFilter.toLowerCase())).length === 0 && <p className="sidebar-state">No matching stocks.</p>}
          {!marketLoading && !marketOverview && <p className="sidebar-state">{marketError || 'Stock quotes unavailable.'}</p>}
        </div>
        <p className="sidebar-note">Select a stock to open its research. Prices may be delayed.</p>
      </aside>

      <main className="research-main">
      <form className="toolbar" id="stock-search" onSubmit={getResearch}>
        <input
          value={symbol}
          onChange={(event) => {
            setSymbol(event.target.value);
            setSelectedBseSymbol('');
            setSelectedNseSymbol('');
          }}
          aria-label="Stock ticker symbol"
          placeholder="Enter a ticker, e.g. RELIANCE.BO"
        />
        <select
          aria-label="Popular BSE companies"
          value={selectedBseSymbol}
          onChange={(event) => {
            setSelectedBseSymbol(event.target.value);
            setSelectedNseSymbol('');
            setSymbol(event.target.value);
          }}
        >
          <option value="" disabled>Popular BSE</option>
          {BSE_COMPANIES.map((company) => (
            <option key={company.symbol} value={company.symbol}>
              {company.name} ({company.symbol})
            </option>
          ))}
        </select>
        <select
          aria-label="Popular NSE companies"
          value={selectedNseSymbol}
          onChange={(event) => {
            setSelectedNseSymbol(event.target.value);
            setSelectedBseSymbol('');
            setSymbol(event.target.value);
          }}
        >
          <option value="" disabled>Popular NSE</option>
          {(marketOverview?.nifty50?.length
            ? marketOverview.nifty50.map((company) => ({ name: company.name, symbol: company.symbol }))
            : POPULAR_NSE_FALLBACK
          ).map((company) => (
            <option key={company.symbol} value={company.symbol}>
              {company.name} ({company.symbol})
            </option>
          ))}
        </select>
        <select
          aria-label="Chart range"
          value={rangeMode}
          onChange={(event) => setRangeMode(event.target.value)}
        >
          <option value="today">Today</option>
          <option value="yesterday">Yesterday</option>
          <option value="last_week">Last 7 days</option>
          <option value="last_month">Last month</option>
          <option value="last_3_months">Last 3 months</option>
          <option value="since_year">Since selected year</option>
          <option value="last_years">Last N years</option>
          <option value="current_year">Current year</option>
          <option value="calendar_year">Calendar year</option>
          <option value="month">Specific month</option>
        </select>
        {rangeMode === 'since_year' && (
          <select
            aria-label="Start year"
            value={startYear}
            onChange={(event) => setStartYear(event.target.value)}
          >
            {AVAILABLE_YEARS.map((availableYear) => (
              <option key={availableYear} value={availableYear}>{availableYear}</option>
            ))}
          </select>
        )}
        {rangeMode === 'last_years' && (
          <select
            aria-label="Number of years"
            value={yearsBack}
            onChange={(event) => setYearsBack(event.target.value)}
          >
            {Array.from({ length: CURRENT_YEAR - FIRST_HISTORY_YEAR }, (_, index) => index + 1).map((count) => (
              <option key={count} value={count}>{count} {count === 1 ? 'year' : 'years'}</option>
            ))}
          </select>
        )}
        {(rangeMode === 'calendar_year' || rangeMode === 'month') && (
          <select
            aria-label={rangeMode === 'month' ? 'Month year' : 'Calendar year'}
            value={selectedYear}
            onChange={(event) => setSelectedYear(event.target.value)}
          >
            {AVAILABLE_YEARS.map((availableYear) => (
              <option key={availableYear} value={availableYear}>{availableYear}</option>
            ))}
          </select>
        )}
        {rangeMode === 'month' && (
          <select
            aria-label="Month"
            value={selectedMonth}
            onChange={(event) => setSelectedMonth(event.target.value)}
          >
            {MONTHS.map((monthName, index) => (
              <option
                key={monthName}
                value={index + 1}
                disabled={Number(selectedYear) === CURRENT_YEAR && index + 1 > new Date().getMonth() + 1}
              >
                {monthName}
              </option>
            ))}
          </select>
        )}
        <button type="submit" disabled={loading}>{loading ? 'Loading...' : 'Research'}</button>
      </form>

      {error && <div className="error-box">{error}</div>}

      {loading && <div className="info-box">Loading market data...</div>}

      {stock && (
        <div className="dashboard-grid">
          <div className="panel summary-panel">
            <div className="panel-header">
              <span className="tag">{stock.symbol}</span>
              <div className="snapshot-actions">
                <span className="status">Daily close in selected range</span>
                <button
                  type="button"
                  className={`watchlist-toggle${watchlist.some((entry) => entry.symbol === stock.symbol) ? ' saved' : ''}`}
                  disabled={portfolioLoading}
                  onClick={() => void updateWatchlist()}
                >
                  {watchlist.some((entry) => entry.symbol === stock.symbol) ? '✓ Saved' : '+ Watchlist'}
                </button>
                {/\.(NS|BO)$/.test(stock.symbol) && (
                  <div className="exchange-switch current-exchange-switch" aria-label="Current stock exchange">
                    <button
                      type="button"
                      disabled={loading}
                      className={stock.data_symbol.endsWith('.NS') ? 'active' : ''}
                      onClick={() => void getResearch(undefined, `${stock.symbol.replace(/\.(NS|BO)$/, '')}.NS`, true)}
                    >NSE</button>
                    <button
                      type="button"
                      disabled={loading}
                      className={stock.data_symbol.endsWith('.BO') ? 'active' : ''}
                      onClick={() => void getResearch(undefined, `${stock.symbol.replace(/\.(NS|BO)$/, '')}.BO`, true)}
                    >BSE</button>
                  </div>
                )}
              </div>
            </div>
            <h3>Market snapshot</h3>
            <div className="price-row">
              <strong>{formatCurrency(stock.price, currency)}</strong>
              {stock.change !== null && (
                <span className={stock.change >= 0 ? 'change-positive' : 'change-negative'}>
                  {formatCurrency(stock.change, currency)}
                </span>
              )}
            </div>
            <p>
              {stock.change_percent
                ? `Daily change: ${stock.change_percent}`
                : 'Daily change unavailable for a single trading-day range.'}
            </p>
            <p className="volume-snapshot">
              Volume{history.length > 0 && history[history.length - 1].volume != null
                ? `: ${new Intl.NumberFormat('en-IN').format(history[history.length - 1].volume)} shares`
                : ': unavailable'}
              {history.length > 0 && ` · ${history[history.length - 1].date}`}
            </p>
          </div>

          <div className="panel chart-panel">
            <div className="panel-header chart-heading">
              <div>
                <h3>Daily price chart: {stock.range_label}</h3>
                <p>{history.length} trading-day observations</p>
              </div>
              <span className="status">
                {stock.data_symbol === stock.symbol
                  ? stock.source
                  : `NSE history (${stock.data_symbol})`}
              </span>
            </div>
            <div className="chart-container">
              <Suspense fallback={<div className="chart-loading">Loading chart...</div>}>
                <PriceChart history={history} currency={currency} technical={analysis?.technical} theme={theme} />
              </Suspense>
            </div>
            {history.length > 0 && (
              <>
                <p className="chart-footnote">
                  Daily close history: {history[0].date} to {history[history.length - 1].date}.
                  Market data may be delayed and is subject to provider limits.
                  {stock.data_symbol !== stock.symbol && ' BSE history was unavailable; the corresponding NSE listing is shown.'}
                </p>
                {stock.data_quality && (
                  <p className="chart-footnote" aria-live="polite">
                    Data checks: {stock.data_quality.status.replaceAll('_', ' ')}.
                    {' '}{stock.data_quality.valid_rows} valid of {stock.data_quality.source_rows} rows;
                    {' '}{stock.data_quality.duplicate_dates} duplicate dates.
                    {stock.data_quality.missing_fields.length > 0
                      && ` Missing fields: ${stock.data_quality.missing_fields.join(', ')}.`}
                  </p>
                )}
              </>
            )}
          </div>

          <OhlcvTable key={`${stock.symbol}-${stock.range_label}`} history={history} currency={currency} />

          <section className="panel analysis-panel" aria-labelledby="analysis-heading">
            <div className="panel-header chart-heading">
              <div>
                <h3 id="analysis-heading">Financial and quantitative analysis</h3>
                <p>Deterministic calculations from provider data and daily closes</p>
              </div>
              <span className="status">{analysisLoading ? 'Calculating…' : 'Individual agents'}</span>
            </div>
            {analysis ? (
              <>
                <div className="metrics-grid">
                  <Metric label="Trailing P/E" value={analysis.fundamental.data.ratios?.pe} format="ratio" />
                  <Metric label="Price / book" value={analysis.fundamental.data.ratios?.pb} format="ratio" />
                  <Metric label="Return on equity" value={analysis.fundamental.data.ratios?.roe} format="percent" />
                  <Metric label="RSI (14)" value={analysis.technical.data.latest.rsi_14} format="number" />
                  <Metric label="MACD (12, 26)" value={analysis.technical.data.latest.macd} format="number" />
                  <Metric label="Annualized volatility" value={analysis.risk.data.annualized_volatility} format="percent" />
                  <Metric label="Daily historical VaR (95%)" value={analysis.risk.data.historical_var_95_daily} format="percent" />
                  <Metric label="Maximum drawdown" value={analysis.risk.data.max_drawdown} format="percent" />
                </div>
                <Suspense fallback={<div className="chart-loading analysis-chart-loading">Loading agent charts…</div>}>
                  <AnalysisCharts analysis={analysis} theme={theme} />
                </Suspense>
                <div className="agent-notes">
                  <p><strong>Indicators:</strong> {analysis.technical.data.method}. SMA 20 and EMA 20 are overlaid on the chart.</p>
                  <p><strong>Risk method:</strong> {analysis.risk.data.method}</p>
                  {[analysis.fundamental, analysis.technical, analysis.risk].flatMap((agent) =>
                    (agent.limitations || []).map((limitation) => (
                      <p key={`${agent.agent_name}-${limitation}`}><strong>{agent.agent_name}:</strong> {limitation}</p>
                    )),
                  )}
                </div>
              </>
            ) : (
              <p className="news-state">{analysisLoading ? 'Calculating analysis…' : 'Analysis could not be loaded.'}</p>
            )}
          </section>

          <section className="panel research-report-panel" aria-labelledby="research-report-heading">
            <div className="panel-header chart-heading">
              <div>
                <h3 id="research-report-heading">Supervised research report</h3>
                <p>Combines the four agent results into a saved, source-attributed report</p>
              </div>
              <button type="button" disabled={reportLoading || loading} onClick={() => void generateResearchReport()}>
                {reportLoading ? 'Generating report…' : 'Generate report'}
              </button>
            </div>
            {reportError && <div className="error-box">{reportError}</div>}
            <div className="saved-research" id="saved-research">
              <div className="saved-research-heading">
                <h4>Saved reports</h4>
                <button type="button" className="secondary-button" onClick={() => void loadSavedResearchTasks()} disabled={savedResearchLoading}>
                  {savedResearchLoading ? 'Refreshing…' : 'Refresh'}
                </button>
              </div>
              {savedResearchError && <div className="error-box">{savedResearchError}</div>}
              {savedResearchTasks.length > 0 ? (
                <ul className="saved-research-list">
                  {savedResearchTasks.map((task) => (
                    <li key={task.id}>
                      <button
                        type="button"
                        className={selectedResearchTaskId === task.id ? 'saved-research-item active' : 'saved-research-item'}
                        data-research-task={task.id}
                        onClick={() => void openSavedResearchTask(task.id)}
                        disabled={openingResearchTaskId !== null}
                        aria-busy={openingResearchTaskId === task.id}
                        aria-current={selectedResearchTaskId === task.id ? 'true' : undefined}
                      >
                        <span><strong>{task.symbol}</strong><small>{task.created_at ? new Date(task.created_at).toLocaleString() : 'Saved research'}</small></span>
                        <span className={`saved-research-status ${task.status}`}>{openingResearchTaskId === task.id ? 'Opening…' : task.status}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                !savedResearchLoading && !savedResearchError && <p className="news-state">No saved research reports yet.</p>
              )}
            </div>
            {openingResearchTaskId !== null && <p className="news-state" role="status">Opening saved report…</p>}
            {researchReport && (
              <ExecutiveResearchReport report={researchReport} reportRef={reportContentRef}
                onCopy={() => void copyReportSummary()} onDownloadPdf={() => downloadResearchReportPdf(reportContentRef.current)}
                onDownload={downloadReportMarkdown} />
            )}
            {!researchReport && !reportError && <p className="news-state">Generate a report to save an auditable research task with its agent outputs and news sources.</p>}
          </section>

          <section className="panel news-panel" aria-labelledby="company-news-heading">
            <div className="panel-header chart-heading">
              <div>
                <h3 id="company-news-heading">Recent company news</h3>
                <p>Recent ticker matched articles, up to the last 48 hours</p>
              </div>
              <span className="status">NewsData.io</span>
            </div>

            {newsLoading && <p className="news-state">Loading recent news...</p>}
            {newsError && <div className="error-box">{newsError}</div>}
            {!newsLoading && !newsError && news.length === 0 && (
              <p className="news-state">No recent company news was found.</p>
            )}
            {news.length > 0 && (
              <ul className="news-list">
                {news.map((article) => (
                  <li key={article.id}>
                    <a href={article.url} target="_blank" rel="noreferrer">
                      {article.title}
                    </a>
                    <p className="news-meta">
                      {article.source}
                      {article.published_at && ` · ${new Date(article.published_at).toLocaleString()}`}
                      {article.sentiment !== null && article.sentiment !== undefined
                        && ` · Sentiment ${article.sentiment.toFixed(2)}`}
                    </p>
                    {article.snippet && <p className="news-snippet">{article.snippet}</p>}
                  </li>
                ))}
              </ul>
            )}
            {newsHasMore && !newsLoading && (
              <button className="secondary-button" type="button" onClick={() => getCompanyNews(newsSymbol, newsPage + 1)}>
                Load more news
              </button>
            )}
            <p className="news-attribution">Headlines, summaries, and article sentiment provided by NewsData.io. Read full articles at their source.</p>
          </section>
        </div>
      )}
      </main>
      <section
        ref={assistantWidgetRef}
        className={`site-assistant${assistantOpen ? ' is-open' : ''}${assistantPosition ? ' is-positioned' : ''}`}
        aria-label="Stock Research AI Assistant"
        style={assistantPosition ? {
          left: `${assistantPosition.left}px`,
          top: `${assistantPosition.top}px`,
          right: 'auto',
          bottom: 'auto',
        } : undefined}
      >
        {assistantOpen && <div
          ref={assistantWindowRef}
          className={`assistant-window${assistantPanelPlacement?.opensDownward ? ' opens-downward' : ''}`}
          style={assistantPanelPlacement ? { maxHeight: `${assistantPanelPlacement.maxHeight}px` } : undefined}
        >
          <header
            className="assistant-header"
            title="Drag to move the assistant"
            onPointerDown={handleAssistantPointerDown}
            onPointerMove={handleAssistantPointerMove}
            onPointerUp={handleAssistantPointerEnd}
            onPointerCancel={handleAssistantPointerEnd}
          ><div className="assistant-avatar">E</div><div><strong>Stock Research AI</strong><span>Site guide · market concepts · your saved reports</span></div><button type="button" aria-label="Close assistant" onClick={() => setAssistantOpen(false)}>×</button></header>
          <div className="assistant-messages" aria-live="polite">
            {!assistantTurns.length && <div className="assistant-welcome"><span className="assistant-sparkle">✦</span><h3>What can I help you understand?</h3><p>Ask about the dashboard, market concepts, or the latest saved research for {stock?.symbol || symbol}.</p><div className="assistant-suggestions"><button type="button" onClick={(event) => void askAssistant(event, `Explain the latest research for ${stock?.symbol || symbol}`)}>Explain latest research</button><button type="button" onClick={(event) => void askAssistant(event, 'What do RSI and MACD mean?')}>Explain RSI &amp; MACD</button><button type="button" onClick={(event) => void askAssistant(event, 'How do I use this dashboard?')}>How the site works</button></div></div>}
            {assistantTurns.map((turn, index) => <div className={`assistant-message ${turn.role}`} key={`${index}-${turn.role}`}><span>{turn.role === 'assistant' ? 'EquiSense AI' : 'You'}</span><p>{turn.content}</p>{turn.role === 'assistant' && turn.retryable && assistantTurns[index - 1]?.role === 'user' && <button className="assistant-retry" type="button" onClick={(event) => { const history = assistantTurns.slice(0, index - 1); const question = assistantTurns[index - 1].content; setAssistantTurns(history); void askAssistant(event, question, history); }}>Try again</button>}</div>)}
            {assistantBusy && <div className="assistant-thinking"><span></span><span></span><span></span> Thinking through the evidence…</div>}
            <div ref={assistantEndRef} />
          </div>
          <form className="assistant-composer" onSubmit={(event) => void askAssistant(event)}><textarea value={assistantInput} onChange={(event) => setAssistantInput(event.target.value)} placeholder="Ask a question…" rows="1" maxLength="4000" aria-label="Ask the Stock Research AI Assistant" /><button type="submit" disabled={assistantBusy || !assistantInput.trim()} aria-label="Send question">➤</button></form>
          <p className="assistant-footnote">Research explanations are educational. Saved stock findings are timestamped and may not be live.</p>
        </div>}
        <button
          id="assistant-launcher"
          className="assistant-launcher"
          type="button"
          title="Drag to move the assistant"
          onPointerDown={handleAssistantPointerDown}
          onPointerMove={handleAssistantPointerMove}
          onPointerUp={handleAssistantPointerEnd}
          onPointerCancel={handleAssistantPointerEnd}
          onClick={() => {
            if (assistantSuppressClickRef.current) {
              assistantSuppressClickRef.current = false;
              return;
            }
            setAssistantOpen((open) => !open);
          }}
          aria-expanded={assistantOpen}
          aria-label={assistantOpen ? 'Close Stock Research AI Assistant' : 'Open Stock Research AI Assistant'}
        ><span className="assistant-launcher-icon">✦</span><span>{assistantOpen ? 'Close assistant' : 'Ask EquiSense AI'}</span><i /></button>
      </section>
      </div>
    </div>
  );
}

function formatIndexValue(value) {
  return Number(value).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 2 });
}

function MarketIndex({ index }) {
  return (
    <div className="market-index">
      <span className="market-index-name">{index.name}</span>
      <strong>{index.price != null ? formatIndexValue(index.price) : '—'}</strong>
      <span className={index.change >= 0 ? 'market-up' : 'market-down'}>
        {index.change != null && index.change_percent != null
          ? `${index.change >= 0 ? '+' : ''}${formatIndexValue(index.change)} (${index.change_percent >= 0 ? '+' : ''}${index.change_percent.toFixed(2)}%)`
          : 'Quote unavailable'}
      </span>
    </div>
  );
}

function ThemeToggle({ theme, onToggle }) {
  const nextTheme = theme === 'light' ? 'dark' : theme === 'dark' ? 'royal' : 'light';
  return (
    <button className="theme-toggle" type="button" onClick={onToggle} aria-label={`Switch to ${nextTheme} mode`} title={`${theme} mode · switch to ${nextTheme}`}>
      <span aria-hidden="true">{theme === 'light' ? '☾' : theme === 'dark' ? '✦' : '☀'}</span>
    </button>
  );
}

function OhlcvTable({ history, currency }) {
  const [page, setPage] = useState(0);
  const pageSize = 20;
  const rows = [...history].reverse();
  const pageCount = Math.ceil(rows.length / pageSize);
  const visibleRows = rows.slice(page * pageSize, (page + 1) * pageSize);
  const firstRow = rows.length ? page * pageSize + 1 : 0;
  const lastRow = Math.min((page + 1) * pageSize, rows.length);

  const price = (value) => (typeof value === 'number' && Number.isFinite(value)
    ? formatCurrency(value, currency)
    : '—');
  const volume = (value) => (typeof value === 'number' && Number.isFinite(value)
    ? new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(value)
    : '—');

  return (
    <section className="panel ohlcv-panel" aria-labelledby="ohlcv-heading">
      <div className="panel-header ohlcv-heading">
        <div>
          <h3 id="ohlcv-heading">OHLCV data</h3>
          <p>Daily open, high, low, close and traded volume</p>
        </div>
        <span className="status">{history.length} trading days</span>
      </div>
      {history.length > 0 ? (
        <>
          <div className="ohlcv-table-wrap">
            <table className="ohlcv-table">
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Open</th>
                  <th scope="col">High</th>
                  <th scope="col">Low</th>
                  <th scope="col">Close</th>
                  <th scope="col">Volume</th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => (
                  <tr key={row.date}>
                    <th scope="row">{row.date}</th>
                    <td>{price(row.open)}</td>
                    <td>{price(row.high)}</td>
                    <td>{price(row.low)}</td>
                    <td>{price(row.close)}</td>
                    <td>{volume(row.volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="ohlcv-pagination" aria-label="OHLCV table pagination">
            <span>Showing {firstRow}–{lastRow} of {rows.length}</span>
            <div>
              <button type="button" onClick={() => setPage((current) => current - 1)} disabled={page === 0}>Previous</button>
              <span>Page {page + 1} of {pageCount}</span>
              <button type="button" onClick={() => setPage((current) => current + 1)} disabled={page + 1 >= pageCount}>Next</button>
            </div>
          </div>
        </>
      ) : (
        <p className="ohlcv-empty">OHLCV history is unavailable for this selection.</p>
      )}
    </section>
  );
}

function Metric({ label, value, format }) {
  let display = 'Unavailable';
  if (typeof value === 'string') display = value || 'Unavailable';
  else if (typeof value === 'number' && Number.isFinite(value)) {
    if (format === 'percent') display = `${(value * 100).toFixed(2)}%`;
    else display = value.toFixed(2);
  }
  return <div className="metric-card"><span>{label}</span><strong>{display}</strong></div>;
}

function ExecutiveResearchReport({ report, reportRef, onCopy, onDownloadPdf, onDownload }) {
  const executive = report.executive_report || {};
  const agents = executive.agent_summaries || {};
  const statusClass = (value = '') => value.toLowerCase().replaceAll(' ', '-');
  return (
    <article className="executive-report" ref={reportRef} aria-live="polite">
      <header className="executive-report-header">
        <div className="executive-report-meta">
          <span>{report.overall_status === 'completed' ? 'Complete data run' : 'Partial data run'}</span>
          <span>LangGraph supervised workflow</span>
          <span className={`report-stance ${statusClass(executive.directional_reading)}`}>{executive.directional_reading || 'Reading unavailable'}</span>
        </div>
        <h2>Executive Research Report · {report.symbol || report.data_symbol}</h2>
        <p>{report.generated_at ? new Date(report.generated_at).toLocaleString() : 'Timestamp unavailable'} · {report.range || 'Selected research period'}</p>
        <div className="executive-report-actions">
          <button type="button" onClick={onCopy}>Copy summary</button>
          <button type="button" onClick={onDownloadPdf}>Download PDF</button>
          <button type="button" onClick={onDownload}>Download .MD</button>
        </div>
      </header>
      <section className="agent-score-guide">
        <h3>Agent investment signal scores (0–100)</h3>
        <p>These are transparent, rule-based readings of the available evidence, not probabilities, price targets, or buy/sell recommendations. Red means a weak signal or higher measured historical risk; amber means mixed evidence; green means a stronger signal or lower measured historical risk. The risk agent score is reversed in meaning: a higher score means lower measured historical risk. Scores are withheld when evidence is insufficient.</p>
      </section>
      <div className="agent-status-grid">
        {Object.entries(agents).map(([key, agent]) => (
          <section key={key} className="agent-status-card">
            <span>{agent.name}</span>
            <strong className={`execution-pill ${statusClass(agent.execution_status)}`}>{agent.execution_status}</strong>
            <div className={`agent-score ${agent.score_tone || 'unscored'}`} aria-label={`${agent.name} score: ${agent.score ?? 'unavailable'} out of 100`}>
              <strong>{agent.score ?? '—'}<small>/100</small></strong>
              <span>{agent.score_label || 'Score unavailable'}</span>
            </div>
            <p>{agent.summary}</p>
            {agent.score_basis && <small className="score-basis">Score method: {agent.score_basis}</small>}
            {(agent.limitations || []).map((item) => <small key={item}>Data note: {item}</small>)}
          </section>
        ))}
      </div>
      <section className="executive-summary-block"><h3>Executive summary</h3><p>{report.executive_summary}</p><p className="coverage-note">Agent data coverage: {executive.evidence_coverage_percent ?? 'Unavailable'}% of agents returned complete outputs. This measures data completeness, not forecast confidence.</p></section>
      <div className="report-findings-grid">
        <section className="report-finding-card strengths"><h3>Key strengths and positive signals</h3>{executive.key_strengths?.length ? <ul>{executive.key_strengths.map((item) => <li key={item}>{item}</li>)}</ul> : <p>No positive signal was established from available agent data.</p>}</section>
        <section className="report-finding-card risks"><h3>Key risks and conflicts</h3>{executive.key_risks_and_conflicts?.length ? <ul>{executive.key_risks_and_conflicts.map((item) => <li key={item}>{item}</li>)}</ul> : <p>No specific risk signal was established; see the data limitations below.</p>}</section>
      </div>
      {(report.conflicting_findings || []).map((item, index) => <p className="report-conflict" key={index}><strong>Conflicting evidence:</strong> {item.findings.join(' · ')}. {item.detail}</p>)}
      <details className="report-data-details"><summary>View underlying metrics and source details</summary><div className="metrics-grid">{report.findings.map((finding) => <Metric key={`${finding.category}-${finding.metric}`} label={finding.metric} value={finding.value} format="text" />)}</div><p><strong>Price snapshot:</strong> {report.price_snapshot?.price ?? 'Unavailable'} {report.currency || ''} · as of {report.price_snapshot?.as_of || 'unknown'}</p><h3>Sources</h3>{(report.sources || []).map((source) => <p key={source.id}><a href={source.url} target="_blank" rel="noreferrer">{source.title || source.provider}</a> · Retrieved {source.retrieved_at || 'unknown'}{source.published_at ? ` · Published ${source.published_at}` : ''}</p>)}{(report.limitations || []).map((item, index) => <p key={`${item.agent}-${index}`}><strong>{item.agent} limitation:</strong> {item.detail}</p>)}</details>
      <footer className="executive-report-conclusion"><h3>Research conclusion</h3><p>{executive.conclusion || 'Conclusion unavailable because agent evidence is incomplete.'}</p><p className="news-attribution">{report.disclaimer}</p></footer>
    </article>
  );
}

function downloadResearchReportPdf(reportElement) {
  if (!reportElement) return;

  const reportCopy = reportElement.cloneNode(true);
  reportCopy.querySelector('.executive-report-actions')?.remove();
  reportCopy.querySelectorAll('details').forEach((details) => { details.open = true; });

  const title = reportCopy.querySelector('h2')?.textContent?.trim() || 'Stock research report';
  const scoreToneColors = {
    favorable: '0.08 0.47 0.27',
    positive: '0.22 0.50 0.33',
    caution: '0.52 0.37 0.08',
    negative: '0.65 0.15 0.22',
    unscored: '0.36 0.42 0.38',
  };
  const printableLines = Array.from(reportCopy.querySelectorAll(
    'h2, h3, p, li, summary, .executive-report-meta span, .agent-status-card > span, .execution-pill, .agent-score, .agent-status-card > small',
  ))
    .map((element) => {
      const isScore = element.matches('.agent-score');
      const scoreValue = element.querySelector('strong')?.textContent?.trim();
      const scoreLabel = element.querySelector('span')?.textContent?.trim();
      const text = isScore && scoreValue?.startsWith('—')
        ? 'Score unavailable'
        : isScore ? [scoreValue, scoreLabel].filter(Boolean).join(' - ') : element.textContent;
      const tone = isScore
        ? Object.keys(scoreToneColors).find((name) => element.classList.contains(name))
        : null;
      return {
        text: text.replaceAll('\u00a0', ' ').replace(/\s+/g, ' ').trim(),
        color: tone ? scoreToneColors[tone] : null,
      };
    })
    .filter(({ text }) => text && !['Copy summary', 'Download PDF', 'Download .MD'].includes(text));
  const fontSafe = (text) => text.normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replaceAll('\u20b9', 'INR ')
    .replace(/[^\x20-\x7e]/g, '-');

  const pageWidth = 595.28;
  const pageHeight = 841.89;
  const margin = 48;
  const pages = [];
  let page = [];
  let cursorY = pageHeight - margin;
  const beginPage = () => { page = []; pages.push(page); cursorY = pageHeight - margin; };
  const addText = (text, { size = 10, bold = false, gap = 14, color = '0.12 0.18 0.14' } = {}) => {
    const safeText = fontSafe(text);
    const maxChars = Math.max(30, Math.floor((pageWidth - margin * 2) / (size * 0.52)));
    const words = safeText.split(/\s+/);
    const wrapped = [];
    let current = '';
    words.forEach((word) => {
      const candidate = current ? `${current} ${word}` : word;
      if (candidate.length > maxChars && current) {
        wrapped.push(current);
        current = word;
      } else {
        current = candidate;
      }
    });
    if (current) wrapped.push(current);

    wrapped.forEach((line) => {
      const lineGap = size + 4;
      if (cursorY - lineGap < margin) beginPage();
      const escaped = line.replaceAll('\\', '\\\\').replaceAll('(', '\\(').replaceAll(')', '\\)');
      page.push(`BT /${bold ? 'F2' : 'F1'} ${size} Tf ${color} rg 1 0 0 1 ${margin} ${cursorY} Tm (${escaped}) Tj ET`);
      cursorY -= lineGap;
    });
    cursorY -= gap;
  };

  beginPage();
  addText(title, { size: 18, bold: true, gap: 12, color: '0.08 0.34 0.22' });
  printableLines.filter(({ text }) => text !== title).forEach(({ text, color }) => {
    const isSectionHeading = /^(Executive summary|Key strengths and positive signals|Key risks and conflicts|Research conclusion|Sources|Fundamental Agent|Technical Agent|News Sentiment Agent|Risk & Conflict Agent|View underlying metrics and source details)$/i.test(text);
    addText(text, isSectionHeading
      ? { size: 12, bold: true, gap: 5, color: '0.08 0.34 0.22' }
      : { size: 9, gap: 4, ...(color ? { color } : {}) });
  });

  const objects = [];
  objects[1] = '<< /Type /Catalog /Pages 2 0 R >>';
  objects[3] = '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>';
  objects[4] = '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>';
  const pageObjectIds = [];
  pages.forEach((pageOperations, index) => {
    const pageObjectId = 5 + index * 2;
    const streamObjectId = pageObjectId + 1;
    pageObjectIds.push(`${pageObjectId} 0 R`);
    const stream = `${pageOperations.join('\n')}\n`;
    objects[pageObjectId] = `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pageWidth} ${pageHeight}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${streamObjectId} 0 R >>`;
    objects[streamObjectId] = `<< /Length ${stream.length} >>\nstream\n${stream}endstream`;
  });
  objects[2] = `<< /Type /Pages /Kids [${pageObjectIds.join(' ')}] /Count ${pages.length} >>`;

  let pdf = '%PDF-1.4\n';
  const offsets = [0];
  for (let id = 1; id < objects.length; id += 1) {
    offsets[id] = pdf.length;
    pdf += `${id} 0 obj\n${objects[id]}\nendobj\n`;
  }
  const xrefOffset = pdf.length;
  pdf += `xref\n0 ${objects.length}\n0000000000 65535 f \n`;
  for (let id = 1; id < objects.length; id += 1) {
    pdf += `${String(offsets[id]).padStart(10, '0')} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`;

  const pdfUrl = URL.createObjectURL(new Blob([pdf], { type: 'application/pdf' }));
  const downloadLink = document.createElement('a');
  downloadLink.href = pdfUrl;
  downloadLink.download = `${fontSafe(title).replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase() || 'research-report'}.pdf`;
  document.body.appendChild(downloadLink);
  downloadLink.click();
  downloadLink.remove();
  window.setTimeout(() => URL.revokeObjectURL(pdfUrl), 1000);
}

export default App;
