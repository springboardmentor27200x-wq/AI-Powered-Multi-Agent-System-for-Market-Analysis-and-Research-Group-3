import React, { useState, useEffect, useCallback } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Calculator,
  Search,
  TrendingUp,
  FileText,
  Newspaper,
  Building2,
  RefreshCw,
  CheckCircle2,
  History,
  Layers,
  PieChart,
  Activity,
  MessageSquare,
  ShieldAlert,
  ChevronDown,
  ArrowRight,
  User,
  LogOut,
  Shield,
  Menu,
  X,
  Bookmark,
  ArrowLeftRight,
  Scale
} from 'lucide-react';
import { useStock } from '../../context/StockContext';
import { useAuth } from '../../context/AuthContext';
import { BRANDING } from '../../config/branding';
import { api } from '../../services/api';
import { CopilotWidget } from '../assistant/CopilotWidget';

const NAV_GROUPS = [
  {
    title: 'WORKSPACE',
    items: [
      { path: '/app/overview', label: 'Overview', icon: LayoutDashboard },
      { path: '/app/investment-explorer', label: 'Investment Explorer', icon: Calculator },
      { path: '/app/stock-explorer', label: 'Stock Explorer', icon: Search },
      { path: '/app/watchlist', label: 'Watchlist', icon: Bookmark },
      { path: '/app/compare-stocks', label: 'Compare Companies', icon: Scale },
      { path: '/app/market-data', label: 'Market Data', icon: TrendingUp },
      { path: '/app/financial-documents', label: 'Financial Documents', icon: FileText },
      { path: '/app/news', label: 'News & Disclosures', icon: Newspaper }
    ]
  },
  {
    title: 'RESEARCH AGENTS',
    items: [
      { path: '/app/comprehensive-research', label: 'Comprehensive Research', icon: Layers },
      { path: '/app/agents/fundamental', label: 'Fundamental Analysis', icon: PieChart },
      { path: '/app/agents/technical', label: 'Technical Analysis', icon: Activity },
      { path: '/app/agents/sentiment', label: 'News & Sentiment', icon: MessageSquare },
      { path: '/app/agents/risk', label: 'Risk Analysis', icon: ShieldAlert }
    ]
  },
  {
    title: 'HISTORY',
    items: [
      { path: '/app/research-history', label: 'Research History', icon: History },
      { path: '/app/compare-reports', label: 'Compare Reports', icon: ArrowLeftRight }
    ]
  },
  {
    title: 'ACCOUNT',
    items: [
      { path: '/app/profile', label: 'Profile', icon: User }
    ]
  }
];

const DEFAULT_BENCHMARK_COMPANIES = [
  { ticker: 'RELIANCE', name: 'Reliance Industries Limited', exchange: 'NSE', origin: 'Default' },
  { ticker: 'TCS', name: 'Tata Consultancy Services Limited', exchange: 'NSE', origin: 'Default' },
  { ticker: 'INFY', name: 'Infosys Limited', exchange: 'NSE', origin: 'Default' },
  { ticker: 'HDFCBANK', name: 'HDFC Bank Limited', exchange: 'NSE', origin: 'Default' },
];

export function Shell({ children }) {
  const {
    selectedStock,
    selectStock,
    isSelectingStock,
    selectionError,
    selectionWarning,
    clearSelectionError,
    clearSelectionWarning,
    retryLastSelection,
    isRefreshing,
    refreshMessage,
    refreshData,
  } = useStock();
  const { user, isAdmin, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [isCompanyDropdownOpen, setIsCompanyDropdownOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [quickSelectCompanies, setQuickSelectCompanies] = useState(DEFAULT_BENCHMARK_COMPANIES);

  const loadQuickSelectCompanies = useCallback(async () => {
    if (!user?.id) return;
    try {
      const [recentRes, watchRes] = await Promise.allSettled([
        api.getRecentCompanies(),
        api.getWatchlist(),
      ]);
      const merged = [];
      const seen = new Set();

      const pushItem = (ticker, name, exchange = 'NSE', origin = '') => {
        const key = `${String(ticker || '').toUpperCase()}:${String(exchange || 'NSE').toUpperCase()}`;
        if (!ticker || seen.has(key)) return;
        seen.add(key);
        merged.push({
          ticker: String(ticker).toUpperCase(),
          name: name || String(ticker).toUpperCase(),
          exchange: String(exchange || 'NSE').toUpperCase(),
          origin,
        });
      };

      if (selectedStock?.ticker) {
        pushItem(selectedStock.ticker, selectedStock.name, selectedStock.exchange, 'Active');
      }
      if (recentRes.status === 'fulfilled') {
        const items = Array.isArray(recentRes.value?.items)
          ? recentRes.value.items
          : (Array.isArray(recentRes.value) ? recentRes.value : []);
        for (const r of items) {
          pushItem(r.ticker, r.company_name || r.name, r.exchange, r.selection_origin || 'Recent');
        }
      }
      if (watchRes.status === 'fulfilled') {
        const wItems = Array.isArray(watchRes.value?.items)
          ? watchRes.value.items
          : (Array.isArray(watchRes.value) ? watchRes.value : []);
        for (const w of wItems) {
          pushItem(w.ticker, w.company_name || w.name, w.exchange, 'Watchlist');
        }
      }
      for (const def of DEFAULT_BENCHMARK_COMPANIES) {
        pushItem(def.ticker, def.name, def.exchange, def.origin);
      }
      setQuickSelectCompanies(merged.slice(0, 8));
    } catch {
      // Keep existing quick-select list on transient error
    }
  }, [user?.id, selectedStock?.id, selectedStock?.ticker]);

  useEffect(() => {
    loadQuickSelectCompanies();
  }, [loadQuickSelectCompanies]);

  let pageTitle = 'Research Workspace';
  for (const group of NAV_GROUPS) {
    const found = group.items.find((item) => location.pathname.startsWith(item.path));
    if (found) {
      pageTitle = found.label;
      break;
    }
  }

  const handleSelectPredefined = async (item) => {
    setIsCompanyDropdownOpen(false);
    try {
      await selectStock(item.ticker, item.exchange, null, null, null, 'QUICK_SELECT');
    } catch {
      // Handled visibly via StockContext selectionError banner
    }
  };

  const handleSignOut = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="app-shell">
      {/* Top Navigation Bar */}
      <header className="top-navbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <button
            type="button"
            aria-label="Toggle workspace navigation"
            className="mobile-nav-toggle"
            onClick={() => setIsMobileMenuOpen((prev) => !prev)}
          >
            {isMobileMenuOpen ? <X size={16} /> : <Menu size={16} />}
          </button>
          <div
            onClick={() => navigate('/app/overview')}
            style={{ display: 'flex', alignItems: 'center', gap: '10px', cursor: 'pointer' }}
          >
            <div
              style={{
                width: '28px',
                height: '28px',
                borderRadius: '5px',
                backgroundColor: 'var(--color-primary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#FFFFFF',
                fontWeight: 700,
                fontSize: '14px'
              }}
            >
              E
            </div>
            <span style={{ fontWeight: 700, fontSize: '15px', letterSpacing: '-0.02em', color: '#FFFFFF' }}>
              {BRANDING.productName}
            </span>
          </div>

          {/* Active Company Selector */}
          <div style={{ position: 'relative' }}>
            <button
              type="button"
              onClick={() => {
                const next = !isCompanyDropdownOpen;
                setIsCompanyDropdownOpen(next);
                if (next) loadQuickSelectCompanies();
              }}
              aria-haspopup="menu"
              aria-expanded={isCompanyDropdownOpen}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                padding: '5px 12px',
                backgroundColor: 'rgba(255, 255, 255, 0.08)',
                borderRadius: 'var(--radius-xs)',
                fontSize: '12px',
                border: '1px solid rgba(255, 255, 255, 0.16)',
                color: '#FFFFFF',
                cursor: 'pointer'
              }}
            >
              <Building2 size={13} color="#94A3B8" />
              <span style={{ color: '#94A3B8' }}>{isSelectingStock ? 'Switching:' : 'Active:'}</span>
              <strong style={{ color: '#FFFFFF' }}>
                {selectedStock ? selectedStock.ticker : 'Select Company'}
              </strong>
              {selectedStock && (
                <span style={{ color: '#94A3B8', fontSize: '11px' }}>({selectedStock.exchange})</span>
              )}
              <ChevronDown size={12} color="#94A3B8" />
            </button>

            {isCompanyDropdownOpen && (
              <div
                style={{
                  position: 'absolute',
                  top: '100%',
                  left: 0,
                  marginTop: '6px',
                  backgroundColor: '#FFFFFF',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-xs)',
                  boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
                  minWidth: '280px',
                  maxHeight: '340px',
                  overflowY: 'auto',
                  zIndex: 200
                }}
              >
                <div style={{ padding: '8px 12px', backgroundColor: '#F8FAFC', fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', borderBottom: '1px solid var(--color-border-subtle)' }}>
                  Quick Select Security (Recent &amp; Watchlist)
                </div>
                {quickSelectCompanies.map((c) => (
                  <button
                    key={`${c.ticker}-${c.exchange}`}
                    type="button"
                    onClick={() => handleSelectPredefined(c)}
                    style={{
                      width: '100%',
                      border: 'none',
                      textAlign: 'left',
                      padding: '10px 14px',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      cursor: 'pointer',
                      borderBottom: '1px solid #F1F5F9',
                      backgroundColor: selectedStock?.ticker === c.ticker ? '#F0F7FF' : '#FFFFFF'
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, fontSize: '13px', color: 'var(--color-text-primary)' }}>
                        {c.ticker} <span style={{ fontWeight: 400, color: 'var(--color-text-secondary)', fontSize: '12px' }}>({c.exchange})</span>
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                        {c.name}
                      </div>
                    </div>
                    {selectedStock?.ticker === c.ticker ? (
                      <span style={{ fontSize: '10px', color: 'var(--color-primary)', fontWeight: 600 }}>Active</span>
                    ) : (
                      c.origin && c.origin !== 'Default' && (
                        <span style={{ fontSize: '10px', color: 'var(--color-text-muted)', fontWeight: 500 }}>
                          {c.origin}
                        </span>
                      )
                    )}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => {
                    setIsCompanyDropdownOpen(false);
                    navigate('/app/stock-explorer');
                  }}
                  style={{
                    width: '100%',
                    border: 'none',
                    padding: '8px 14px',
                    fontSize: '11px',
                    color: 'var(--color-primary)',
                    fontWeight: 600,
                    cursor: 'pointer',
                    backgroundColor: '#F8FAFC',
                    textAlign: 'center'
                  }}
                >
                  Open Stock Explorer →
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Right Actions: Refresh, Admin Console link (if admin), User, Logout */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          {selectedStock && (
            <button
              type="button"
              onClick={() => refreshData()}
              disabled={isRefreshing}
              className="btn btn-secondary"
              style={{
                padding: '5px 12px',
                fontSize: '12px',
                backgroundColor: 'rgba(255, 255, 255, 0.08)',
                color: '#FFFFFF',
                borderColor: 'rgba(255, 255, 255, 0.2)'
              }}
              title="Update stored company market data and filings"
            >
              <RefreshCw size={13} className={isRefreshing ? 'spin-animation' : ''} />
              <span>{isRefreshing ? 'Updating...' : 'Refresh Data'}</span>
            </button>
          )}

          {isAdmin && (
            <button
              type="button"
              onClick={() => navigate('/admin/overview')}
              className="btn btn-secondary"
              style={{
                padding: '5px 10px',
                fontSize: '12px',
                backgroundColor: 'rgba(40, 91, 158, 0.35)',
                color: '#FFFFFF',
                borderColor: 'rgba(147, 197, 253, 0.35)'
              }}
            >
              <Shield size={13} /> Admin Console
            </button>
          )}

          <span style={{ fontSize: '12px', color: '#CBD5E1' }}>
            {user?.full_name}
          </span>

          <button
            type="button"
            onClick={handleSignOut}
            style={{
              background: 'none',
              border: '1px solid rgba(255,255,255,0.2)',
              borderRadius: '4px',
              color: '#E2E8F0',
              fontSize: '12px',
              padding: '4px 10px',
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px'
            }}
          >
            <LogOut size={12} /> Sign Out
          </button>
        </div>
      </header>

      {refreshMessage && (
        <div
          style={{
            backgroundColor: '#1E467B',
            color: '#FFFFFF',
            fontSize: '13px',
            padding: '8px 20px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            zIndex: 90
          }}
        >
          <CheckCircle2 size={16} color="#60A5FA" />
          <span>{refreshMessage}</span>
        </div>
      )}

      {selectionError && (
        <div
          role="alert"
          style={{
            backgroundColor: '#FEF2F2',
            color: '#991B1B',
            borderBottom: '1px solid #FECACA',
            fontSize: '12.5px',
            padding: '9px 20px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '10px',
            zIndex: 89
          }}
        >
          <span>
            <strong>Company Selection Notice:</strong> {selectionError.message}
          </span>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            {selectionError.type === 'auth' ? (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ fontSize: '11.5px', padding: '4px 10px' }}
                onClick={() => navigate('/login')}
              >
                Sign In
              </button>
            ) : (
              <>
                {selectionError.canRetry && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: '11.5px', padding: '4px 10px' }}
                    onClick={() => retryLastSelection().catch(() => {})}
                  >
                    Retry
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: '11.5px', padding: '4px 10px' }}
                  onClick={() => navigate('/app/stock-explorer')}
                >
                  Select Another Company
                </button>
              </>
            )}
            <button
              type="button"
              onClick={clearSelectionError}
              style={{
                background: 'none',
                border: '1px solid #FCA5A5',
                borderRadius: '4px',
                color: '#991B1B',
                fontSize: '11.5px',
                padding: '4px 8px',
                cursor: 'pointer'
              }}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {selectionWarning && (
        <div
          role="status"
          style={{
            backgroundColor: '#FFFBEB',
            color: '#92400E',
            borderBottom: '1px solid #FDE68A',
            fontSize: '12.5px',
            padding: '8px 20px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '10px',
            zIndex: 88
          }}
        >
          <span>
            <strong>Data Freshness Notice ({selectionWarning.ticker}):</strong> {selectionWarning.message}
          </span>
          <button
            type="button"
            onClick={clearSelectionWarning}
            style={{
              background: 'none',
              border: '1px solid #FCD34D',
              borderRadius: '4px',
              color: '#92400E',
              fontSize: '11.5px',
              padding: '3px 8px',
              cursor: 'pointer'
            }}
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="body-container">
        <aside className={`sidebar ${isMobileMenuOpen ? 'sidebar-open' : ''}`} style={{ overflowY: 'auto' }}>
          {NAV_GROUPS.map((group) => (
            <div key={group.title} style={{ marginBottom: '8px' }}>
              <div
                style={{
                  padding: '12px 14px 6px',
                  fontSize: '11px',
                  fontWeight: 700,
                  color: 'var(--color-text-secondary)',
                  letterSpacing: '0.04em'
                }}
              >
                {group.title}
              </div>
              <nav style={{ display: 'flex', flexDirection: 'column', gap: '2px', padding: '0 8px' }}>
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={() => setIsMobileMenuOpen(false)}
                      style={({ isActive }) => ({
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px',
                        padding: '8px 12px',
                        borderRadius: 'var(--radius-xs)',
                        fontSize: '13px',
                        fontWeight: isActive ? 600 : 500,
                        textDecoration: 'none',
                        color: isActive ? 'var(--color-primary)' : 'var(--color-text-primary)',
                        backgroundColor: isActive ? 'var(--color-primary-subtle)' : 'transparent',
                        borderLeft: isActive ? '3px solid var(--color-primary)' : '3px solid transparent'
                      })}
                    >
                      <Icon size={15} />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </nav>
            </div>
          ))}

          {selectedStock && (
            <div
              style={{
                marginTop: 'auto',
                margin: '12px',
                padding: '12px',
                borderRadius: 'var(--radius-xs)',
                backgroundColor: 'var(--color-surface-subtle)',
                border: '1px solid var(--color-border)'
              }}
            >
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginBottom: '4px', textTransform: 'uppercase', fontWeight: 600 }}>
                Active Security
              </div>
              <div style={{ fontWeight: 700, fontSize: '13px', color: 'var(--color-text-primary)' }}>
                {selectedStock.name}
              </div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                {selectedStock.ticker} • {selectedStock.exchange}
              </div>
              {selectedStock.sector && (
                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                  {selectedStock.sector}
                </div>
              )}
            </div>
          )}

          <div style={{ padding: '10px 16px', borderTop: '1px solid var(--color-border)', fontSize: '11px', color: 'var(--color-text-muted)' }}>
            Coverage: NSE & BSE India
          </div>
        </aside>

        <main className="main-content">
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              fontSize: '12px',
              color: 'var(--color-text-secondary)',
              marginBottom: '16px'
            }}
          >
            <span>{BRANDING.productName}</span>
            <ArrowRight size={12} />
            <span>{pageTitle}</span>
            {selectedStock && (
              <>
                <ArrowRight size={12} />
                <span style={{ color: 'var(--color-primary)', fontWeight: 600 }}>
                  {selectedStock.ticker} ({selectedStock.exchange})
                </span>
              </>
            )}
          </div>

          {children}
        </main>
      </div>

      <CopilotWidget />

      <style>{`
        .spin-animation {
          animation: spin 1s linear infinite;
        }
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}

export default Shell;
