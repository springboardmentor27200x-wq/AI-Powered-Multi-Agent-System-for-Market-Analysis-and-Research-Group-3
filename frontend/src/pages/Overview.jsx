import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Search,
  TrendingUp,
  Building2,
  PieChart,
  Activity,
  MessageSquare,
  ShieldAlert,
  Layers,
  ArrowRight,
  RefreshCw,
  Clock,
  Info,
  ArrowLeftRight,
  Flame,
  BarChart2
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { BRANDING } from '../config/branding';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';
import { WatchlistButton } from '../components/common/WatchlistButton';
import { IndexTrendChart } from '../components/common/IndexTrendChart';
import { useWatchlistState } from '../hooks/useWatchlistState';

const TREND_PERIODS = [
  { label: '1W', value: '1w' },
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
];

const SEARCH_WINDOWS = [
  { label: '7 Days', value: '7d' },
  { label: '30 Days', value: '30d' },
  { label: 'All Time', value: 'all' },
];

function formatDataTierLabel(tier) {
  if (tier === 'END_OF_DAY') return { label: 'End-of-Day', cls: 'badge badge-primary' };
  if (tier === 'DELAYED') return { label: 'Delayed', cls: 'badge badge-neutral' };
  if (tier === 'STALE') return { label: 'Stale EOD', cls: 'badge badge-warning' };
  return { label: 'Unavailable', cls: 'badge badge-neutral' };
}

function formatTs(isoStr) {
  if (!isoStr) return 'Unavailable';
  try {
    return new Date(isoStr).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return String(isoStr);
  }
}

export function Overview() {
  const { selectedStock, selectStock } = useStock();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchInput, setSearchInput] = useState('');
  const [stockSummary, setStockSummary] = useState(null);
  const { isWatchlisted, isBusy, toggleWatchlist } = useWatchlistState();

  // Market Intelligence state (functions even with zero selected company)
  const [selectedIndex, setSelectedIndex] = useState('NIFTY50');
  const [trendPeriod, setTrendPeriod] = useState('3mo');
  const [moversTab, setMoversTab] = useState('gainers'); // 'gainers' | 'losers' | 'most_active'
  const [searchedWindow, setSearchedWindow] = useState('30d');
  const [marketOverview, setMarketOverview] = useState(null);
  const [indexTrend, setIndexTrend] = useState(null);
  const [loadingMarket, setLoadingMarket] = useState(true);
  const [loadingTrend, setLoadingTrend] = useState(false);
  const [isRefreshingMarket, setIsRefreshingMarket] = useState(false);
  const [marketError, setMarketError] = useState(null);

  const loadMarketIntelligence = useCallback(async (forceRefresh = false) => {
    if (forceRefresh) {
      setIsRefreshingMarket(true);
    } else {
      setLoadingMarket(true);
    }
    setMarketError(null);
    try {
      const res = await api.getMarketOverview({
        indexSymbol: selectedIndex,
        period: trendPeriod,
        mostSearchedWindow: searchedWindow,
        refresh: forceRefresh,
      });
      setMarketOverview(res);
      setIndexTrend(res?.index_trend || null);
    } catch (err) {
      setMarketError(err?.message || 'Unable to load market intelligence overview.');
    } finally {
      setLoadingMarket(false);
      setIsRefreshingMarket(false);
    }
  }, [selectedIndex, trendPeriod, searchedWindow]);

  useEffect(() => {
    loadMarketIntelligence(false);
  }, [searchedWindow]);

  const handleSelectTrend = async (sym, per) => {
    setSelectedIndex(sym);
    setTrendPeriod(per);
    setLoadingTrend(true);
    try {
      const res = await api.getIndexTrend({ indexSymbol: sym, period: per, refresh: false });
      setIndexTrend(res);
    } catch (err) {
      setMarketError(err?.message || 'Failed to update index trend.');
    } finally {
      setLoadingTrend(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    setStockSummary(null);
    async function loadStockMarketSummary() {
      if (!selectedStock?.id) {
        setStockSummary(null);
        return;
      }
      const targetId = selectedStock.id;
      try {
        const res = await api.getMarketData(targetId, '1y');
        if (isMounted) {
          setStockSummary(res?.summary || null);
        }
      } catch {
        if (isMounted) {
          setStockSummary(null);
        }
      }
    }
    loadStockMarketSummary();
    return () => { isMounted = false; };
  }, [selectedStock?.id]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (searchInput.trim()) {
      const aid = typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
      navigate(
        `/app/stock-explorer?q=${encodeURIComponent(searchInput.trim())}&aid=${encodeURIComponent(aid)}`
      );
    }
  };

  const RESEARCH_AGENTS_LIST = [
    {
      name: 'Fundamental Analysis',
      path: '/app/agents/fundamental',
      icon: PieChart,
      desc: 'Financial ratios, profitability margins, return on equity, leverage, and valuation context.'
    },
    {
      name: 'Technical Analysis',
      path: '/app/agents/technical',
      icon: Activity,
      desc: 'Moving average trends, RSI momentum, MACD velocity, volatility, and historical support zones.'
    },
    {
      name: 'News & Sentiment',
      path: '/app/agents/sentiment',
      icon: MessageSquare,
      desc: 'Verified financial media coverage, corporate announcements, and extracted news catalysts.'
    },
    {
      name: 'Risk Analysis',
      path: '/app/agents/risk',
      icon: ShieldAlert,
      desc: 'Annualized volatility, historical drawdowns, 95% Daily VaR, and cross-signal audits.'
    }
  ];

  const mStatus = marketOverview?.market_status;
  const indicesBlock = marketOverview?.indices;
  const indexCards = indicesBlock?.indices || [];
  const movers = marketOverview?.movers;
  const mostSearched = marketOverview?.most_searched;
  const recentCompanies = marketOverview?.recent_companies || [];

  const activeMoversList =
    moversTab === 'gainers'
      ? movers?.gainers || []
      : moversTab === 'losers'
      ? movers?.losers || []
      : movers?.most_active || [];

  const defaultPairUrl =
    recentCompanies.length >= 2
      ? `/app/compare-stocks?stock_a=${recentCompanies[0].stock_id}&stock_b=${recentCompanies[1].stock_id}`
      : '/app/compare-stocks';

  return (
    <ErrorBoundary fallbackTitle="Overview Workspace Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Welcome Banner & Market Session Bar */}
        <div
          className="enterprise-card"
          style={{
            backgroundColor: '#FFFFFF',
            borderLeft: '4px solid var(--color-primary)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '16px',
            marginBottom: 0
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)', margin: 0 }}>
                Welcome back, {user?.full_name}
              </h1>
              {mStatus && (
                <span
                  className={`badge ${mStatus.status === 'CLOSED_WEEKEND' ? 'badge-neutral' : 'badge-warning'}`}
                  style={{ fontSize: '11px' }}
                  title={mStatus.note}
                >
                  <Clock size={11} style={{ marginRight: '4px' }} />
                  {mStatus.label} (IST)
                </span>
              )}
            </div>
            <p style={{ fontSize: '13px', color: 'var(--color-text-secondary)', maxWidth: '780px', lineHeight: '1.5', marginTop: '4px', marginBottom: 0 }}>
              {BRANDING.productName} Market &amp; Equity Intelligence Workspace — monitor Indian benchmark indices, track covered company movements, and run evidence-grounded research.
            </p>
            {mStatus?.note && (
              <p style={{ fontSize: '11px', color: 'var(--color-text-muted)', marginTop: '4px', marginBottom: 0 }}>
                {mStatus.note}
              </p>
            )}
          </div>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
            <button
              type="button"
              onClick={() => loadMarketIntelligence(true)}
              disabled={isRefreshingMarket || loadingMarket}
              className="btn btn-secondary"
              style={{ fontSize: '12px' }}
              title="Refresh market index observations (subject to provider cooldown)"
            >
              <RefreshCw size={13} className={isRefreshingMarket ? 'spin-animation' : ''} />
              <span>{isRefreshingMarket ? 'Syncing Indices...' : 'Sync Indices'}</span>
            </button>
            <Link to={defaultPairUrl} className="btn btn-secondary" style={{ textDecoration: 'none', fontSize: '12px' }}>
              <ArrowLeftRight size={13} /> Compare Companies
            </Link>
            <Link to="/app/stock-explorer" className="btn btn-primary" style={{ textDecoration: 'none', fontSize: '13px' }}>
              <Search size={14} /> Find a Company
            </Link>
          </div>
        </div>

        {/* Progressive Beginner Guidance */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.overview} compact />
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
            <TopicExplorerStrip
              topicIds={['nse_bse', 'nifty50', 'india_vix', 'freshness_coverage']}
              heading="Market Basics"
            />
            <Link to="/app/investment-explorer" style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-primary)', textDecoration: 'none' }}>
              Open Investment &amp; Affordability Explorer →
            </Link>
          </div>
        </div>

        {/* Market Error or Provider Warnings */}
        {marketError && (
          <div style={{ padding: '10px 14px', backgroundColor: '#FEF2F2', border: '1px solid #FECACA', borderRadius: '4px', color: '#991B1B', fontSize: '12.5px' }}>
            {marketError}
          </div>
        )}
        {(indicesBlock?.provider_warnings || []).length > 0 && (
          <div style={{ padding: '10px 14px', backgroundColor: '#FFFBEB', border: '1px solid #FDE68A', borderRadius: '4px', color: '#92400E', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Info size={14} style={{ flexShrink: 0 }} />
            <span>
              <strong>Market Feed Notice:</strong> {indicesBlock.provider_warnings.join(' | ')}
            </span>
          </div>
        )}

        {/* Section 4.1: Indian Market Index KPI Cards */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <BarChart2 size={16} color="var(--color-primary)" />
              <span>Indian Market Indices Snapshot</span>
            </div>
            <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
              Verified End-of-Day / Delayed Benchmark Observations (Never Labeled Live)
            </span>
          </div>

          {loadingMarket && indexCards.length === 0 ? (
            <div style={{ padding: '24px', textAlign: 'center', fontSize: '13px', color: 'var(--color-text-secondary)' }}>
              Loading benchmark index snapshots...
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(225px, 1fr))', gap: '12px' }}>
              {indexCards.map((idxCard) => {
                const tierInfo = formatDataTierLabel(idxCard.data_tier);
                const isVix = idxCard.instrument_role === 'VOLATILITY_INDEX';
                const hasVal = idxCard.latest_value != null;
                const chgPos = (idxCard.absolute_change || 0) > 0;
                const chgNeg = (idxCard.absolute_change || 0) < 0;
                const isSelectedChart = selectedIndex === idxCard.symbol;

                // Volatility index never uses green/red stock return colors
                const chgColor = !hasVal
                  ? 'var(--color-text-muted)'
                  : isVix
                  ? chgPos
                    ? '#B45309'
                    : '#475569'
                  : chgPos
                  ? 'var(--color-positive)'
                  : chgNeg
                  ? 'var(--color-negative)'
                  : 'var(--color-text-secondary)';

                return (
                  <button
                    key={idxCard.symbol}
                    type="button"
                    onClick={() => handleSelectTrend(idxCard.symbol, trendPeriod)}
                    style={{
                      textAlign: 'left',
                      padding: '13px 15px',
                      backgroundColor: isSelectedChart ? '#F0F6FF' : '#FFFFFF',
                      border: isSelectedChart ? '1.5px solid var(--color-primary)' : '1px solid var(--color-border)',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '6px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}>
                      <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                        {idxCard.display_name}
                      </span>
                      <span className={tierInfo.cls} style={{ fontSize: '10px' }}>
                        {tierInfo.label}
                      </span>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '8px' }}>
                      <span className="tabular-nums" style={{ fontSize: '21px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                        {hasVal ? idxCard.latest_value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : 'Unavailable'}
                      </span>
                      {idxCard.absolute_change != null && (
                        <span className="tabular-nums" style={{ fontSize: '12px', fontWeight: 600, color: chgColor }}>
                          {idxCard.absolute_change > 0 ? '+' : ''}{idxCard.absolute_change.toFixed(2)}
                          {idxCard.pct_change != null ? ` (${idxCard.pct_change > 0 ? '+' : ''}${idxCard.pct_change.toFixed(2)}%)` : ''}
                        </span>
                      )}
                    </div>

                    <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                      Prev Close: {idxCard.previous_close != null ? idxCard.previous_close.toLocaleString('en-IN', { minimumFractionDigits: 2 }) : 'Unavailable'}
                      {' • '}Obs: {idxCard.observation_date || 'None'}
                    </div>
                    <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                      <span>{idxCard.source_attribution} • Synced: {formatTs(idxCard.retrieved_at)}</span>
                      {String(idxCard.source_attribution || '').toLowerCase().includes('synthetic') && (
                        <span style={{ fontSize: '9.5px', fontWeight: 700, padding: '1px 5px', borderRadius: '3px', backgroundColor: '#FEF3C7', color: '#92400E' }}>
                          SYNTHETIC DEMO
                        </span>
                      )}
                    </div>
                    {idxCard.interpretation_hint && (
                      <div style={{ fontSize: '10.5px', color: '#92400E', lineHeight: 1.35 }}>
                        {idxCard.interpretation_hint}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          {indicesBlock?.usage_disclosure && (
            <div
              style={{
                marginTop: '10px',
                fontSize: '11px',
                padding: indicesBlock?.is_synthetic_demo ? '8px 10px' : 0,
                backgroundColor: indicesBlock?.is_synthetic_demo ? '#FFFBEB' : 'transparent',
                border: indicesBlock?.is_synthetic_demo ? '1px solid #FDE68A' : 'none',
                borderRadius: indicesBlock?.is_synthetic_demo ? '4px' : 0,
                color: indicesBlock?.is_synthetic_demo ? '#92400E' : 'var(--color-text-muted)',
              }}
            >
              {indicesBlock.is_synthetic_demo && <strong>Synthetic Demonstration Notice: </strong>}
              {indicesBlock.usage_disclosure}
            </div>
          )}
        </div>

        {/* Section 5: Interactive Market Index Trend Visualization */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <TrendingUp size={16} color="var(--color-primary)" />
              <span>Market Index Trend — {indexTrend?.display_name || selectedIndex}</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', gap: '3px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: '4px' }}>
                {['NIFTY50', 'SENSEX', 'NIFTYBANK', 'INDIAVIX'].map((sym) => (
                  <button
                    key={sym}
                    type="button"
                    onClick={() => handleSelectTrend(sym, trendPeriod)}
                    style={{
                      padding: '3px 8px',
                      fontSize: '11px',
                      fontWeight: 600,
                      border: 'none',
                      borderRadius: '3px',
                      cursor: 'pointer',
                      backgroundColor: selectedIndex === sym ? '#FFFFFF' : 'transparent',
                      color: selectedIndex === sym ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                    }}
                  >
                    {sym === 'NIFTY50' ? 'NIFTY 50' : sym === 'NIFTYBANK' ? 'NIFTY BANK' : sym === 'INDIAVIX' ? 'INDIA VIX' : 'SENSEX'}
                  </button>
                ))}
              </div>
              <div style={{ display: 'flex', gap: '3px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: '4px' }}>
                {TREND_PERIODS.map((p) => (
                  <button
                    key={p.value}
                    type="button"
                    onClick={() => handleSelectTrend(selectedIndex, p.value)}
                    style={{
                      padding: '3px 8px',
                      fontSize: '11px',
                      fontWeight: 600,
                      border: 'none',
                      borderRadius: '3px',
                      cursor: 'pointer',
                      backgroundColor: trendPeriod === p.value ? '#FFFFFF' : 'transparent',
                      color: trendPeriod === p.value ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                    }}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {loadingTrend ? (
            <div style={{ padding: '40px', textAlign: 'center', fontSize: '13px', color: 'var(--color-text-secondary)' }}>
              Loading historical index observations...
            </div>
          ) : (indexTrend?.observations || []).length > 0 ? (
            <>
              <IndexTrendChart
                observations={indexTrend.observations}
                displayName={indexTrend.display_name}
                instrumentRole={indexTrend.instrument_role}
                height={290}
              />
              <div style={{ marginTop: '8px', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px', fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                <span>{indexTrend.coverage_note}</span>
                <span>Source: {indexTrend.source_attribution} • Updated: {formatTs(indexTrend.last_updated_at)}</span>
              </div>
            </>
          ) : (
            <div style={{ padding: '36px', textAlign: 'center', color: 'var(--color-text-muted)', fontSize: '13px' }}>
              No validated historical index observations stored for {selectedIndex} ({trendPeriod.toUpperCase()}).
            </div>
          )}
        </div>

        {/* Section 6: Market Movers & Top 5 Most Searched Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '16px' }}>
          {/* Market Movers */}
          <div className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header">
              <div className="card-title">
                <Activity size={16} color="var(--color-primary)" />
                <span>Market Movers</span>
              </div>
              <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                {[
                  { key: 'gainers', label: 'Top 5 Gainers' },
                  { key: 'losers', label: 'Top 5 Losers' },
                  { key: 'most_active', label: 'Most Active' },
                ].map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    onClick={() => setMoversTab(t.key)}
                    className={`btn ${moversTab === t.key ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ fontSize: '11px', padding: '3px 8px' }}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>

            {movers && (
              <div style={{ marginBottom: '10px', padding: '7px 10px', borderRadius: '4px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                <strong>Universe:</strong> {movers.universe_label} ({movers.eligible_count} eligible of {movers.total_tracked_equities} stored)
                {' • '}
                <span>{movers.coverage_disclosure}</span>
              </div>
            )}

            {activeMoversList.length > 0 ? (
              <table className="enterprise-table" style={{ fontSize: '12px' }}>
                <thead>
                  <tr>
                    <th>Company</th>
                    <th>Close (₹)</th>
                    <th>Daily %</th>
                    {moversTab === 'most_active' && <th>Volume</th>}
                    <th>Obs Date</th>
                  </tr>
                </thead>
                <tbody>
                  {activeMoversList.map((m) => (
                    <tr
                      key={`${moversTab}-${m.stock_id}`}
                      onClick={() => selectStock(m.ticker, m.exchange, null, null, null, 'MARKET_MOVERS')}
                      style={{ cursor: 'pointer' }}
                    >
                      <td>
                        <div style={{ fontWeight: 700, color: 'var(--color-primary)' }}>{m.ticker}</div>
                        <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{m.company_name} ({m.exchange})</div>
                      </td>
                      <td className="tabular-nums">{Number(m.latest_price).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                      <td
                        className="tabular-nums"
                        style={{
                          fontWeight: 700,
                          color: m.daily_return_pct > 0 ? 'var(--color-positive)' : m.daily_return_pct < 0 ? 'var(--color-negative)' : 'var(--color-text-secondary)',
                        }}
                      >
                        {m.daily_return_pct > 0 ? '+' : ''}{m.daily_return_pct.toFixed(2)}%
                      </td>
                      {moversTab === 'most_active' && (
                        <td className="tabular-nums">{Number(m.volume || 0).toLocaleString('en-IN')}</td>
                      )}
                      <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{m.observation_date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div style={{ padding: '24px', textAlign: 'center', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
                No tracked companies qualify for {moversTab.replace('_', ' ')} under the current stored snapshot.
              </div>
            )}
          </div>

          {/* Top 5 Most Searched */}
          <div className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header">
              <div className="card-title">
                <Flame size={16} color="var(--color-primary)" />
                <span>Top 5 Most Searched Companies</span>
              </div>
              <div style={{ display: 'flex', gap: '4px' }}>
                {SEARCH_WINDOWS.map((w) => (
                  <button
                    key={w.value}
                    type="button"
                    onClick={() => setSearchedWindow(w.value)}
                    className={`btn ${searchedWindow === w.value ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ fontSize: '11px', padding: '3px 8px' }}
                  >
                    {w.label}
                  </button>
                ))}
              </div>
            </div>

            {mostSearched?.kpi_definition && (
              <div style={{ marginBottom: '10px', fontSize: '11px', color: 'var(--color-text-muted)' }}>
                KPI: {mostSearched.kpi_definition}
              </div>
            )}

            {(mostSearched?.items || []).length > 0 ? (
              <table className="enterprise-table" style={{ fontSize: '12px' }}>
                <thead>
                  <tr>
                    <th>Security</th>
                    <th>Completed Searches</th>
                    <th>Latest Close</th>
                  </tr>
                </thead>
                <tbody>
                  {mostSearched.items.map((item) => (
                    <tr
                      key={`ms-${item.stock_id}`}
                      onClick={() => selectStock(item.ticker, item.exchange, null, null, null, 'MOST_SEARCHED')}
                      style={{ cursor: 'pointer' }}
                    >
                      <td>
                        <div style={{ fontWeight: 700, color: 'var(--color-primary)' }}>{item.ticker}</div>
                        <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{item.company_name} ({item.exchange})</div>
                      </td>
                      <td className="tabular-nums" style={{ fontWeight: 700 }}>{item.completed_search_count}</td>
                      <td className="tabular-nums">
                        {item.latest_price != null ? `₹${Number(item.latest_price).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : 'Not Available'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div style={{ padding: '24px', textAlign: 'center', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
                No completed company-linked searches recorded in the selected window ({searchedWindow}).
              </div>
            )}
          </div>
        </div>

        {/* Section 7: Personalized Recently Explored Companies */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Clock size={16} color="var(--color-primary)" />
              <span>Recently Explored Companies</span>
            </div>
            {recentCompanies.length >= 2 && (
              <Link to={defaultPairUrl} className="btn btn-primary" style={{ fontSize: '11.5px', padding: '4px 10px', textDecoration: 'none' }}>
                <ArrowLeftRight size={12} /> Compare {recentCompanies[0].ticker} vs {recentCompanies[1].ticker}
              </Link>
            )}
          </div>

          {recentCompanies.length > 0 ? (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
              {recentCompanies.map((rc, idx) => {
                const peerTarget = recentCompanies.find((other) => other.stock_id !== rc.stock_id);
                const cmpUrl = peerTarget
                  ? `/app/compare-stocks?stock_a=${rc.stock_id}&stock_b=${peerTarget.stock_id}`
                  : `/app/compare-stocks?stock_a=${rc.stock_id}`;
                return (
                  <div
                    key={`rc-${rc.stock_id}-${idx}`}
                    style={{
                      padding: '12px 14px',
                      backgroundColor: '#F8FAFC',
                      border: '1px solid var(--color-border-subtle)',
                      borderRadius: '4px',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: '8px',
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                        <span style={{ fontWeight: 700, fontSize: '13px', color: 'var(--color-text-primary)' }}>
                          {rc.ticker}
                        </span>
                        <span className="badge badge-neutral" style={{ fontSize: '10px' }}>
                          {rc.selection_origin}
                        </span>
                      </div>
                      <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                        {rc.company_name} ({rc.exchange})
                      </div>
                      <div className="tabular-nums" style={{ fontSize: '13px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '6px' }}>
                        {rc.latest_price != null ? `₹${Number(rc.latest_price).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : 'Price Not Stored'}
                      </div>
                      <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                        Selected: {formatTs(rc.last_selected_at)}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        onClick={() => selectStock(rc.ticker, rc.exchange, null, null, null, 'RECENT_SUGGESTION')}
                        className="btn btn-primary"
                        style={{ fontSize: '11px', padding: '4px 8px', flex: 1 }}
                      >
                        Open Research
                      </button>
                      <Link
                        to={cmpUrl}
                        className="btn btn-secondary"
                        style={{ fontSize: '11px', padding: '4px 8px', textDecoration: 'none' }}
                      >
                        Compare
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)' }}>
              No recent company selections recorded for your account yet. Search or select a company below to populate personalized quick access.
            </div>
          )}
        </div>

        {/* Quick Search Card */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Search size={16} color="var(--color-primary)" />
              <span>Company Lookup</span>
            </div>
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              One company active per workspace
            </span>
          </div>

          <form onSubmit={handleSearchSubmit} style={{ display: 'flex', gap: '10px', maxWidth: '640px' }}>
            <div style={{ position: 'relative', flex: 1 }}>
              <Search
                size={16}
                style={{
                  position: 'absolute',
                  left: '12px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  color: 'var(--color-text-secondary)'
                }}
              />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search ticker (e.g. RELIANCE, TCS) or legal name..."
                style={{
                  width: '100%',
                  padding: '9px 12px 9px 36px',
                  fontSize: '13px',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-xs)',
                  backgroundColor: '#FFFFFF',
                  outline: 'none'
                }}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              Search
            </button>
          </form>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '12px', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)', fontWeight: 500 }}>
              Quick Select:
            </span>
            {[
              { ticker: 'RELIANCE', name: 'Reliance Industries Limited', exchange: 'NSE' },
              { ticker: 'TCS', name: 'Tata Consultancy Services', exchange: 'NSE' }
            ].map((item) => (
              <button
                key={item.ticker}
                type="button"
                onClick={async () => {
                  await selectStock(item.ticker, item.exchange, null, null, null, 'QUICK_SELECT');
                }}
                className="btn btn-secondary"
                style={{
                  padding: '4px 10px',
                  fontSize: '12px',
                  borderRadius: '4px',
                  borderColor: selectedStock?.ticker === item.ticker ? 'var(--color-primary)' : 'var(--color-border)',
                  backgroundColor: selectedStock?.ticker === item.ticker ? 'var(--color-primary-subtle)' : '#FFFFFF'
                }}
              >
                <strong>{item.ticker}</strong> — {item.name}
              </button>
            ))}
          </div>
        </div>

        {/* Active Security Workspace OR Clean Empty Selection Prompt */}
        {selectedStock ? (
          <div className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header">
              <div className="card-title">
                <Building2 size={16} color="var(--color-primary)" />
                <span>Active Security: {selectedStock.name} ({selectedStock.ticker})</span>
              </div>
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <WatchlistButton
                  isSaved={isWatchlisted(selectedStock.ticker, selectedStock.exchange)}
                  isBusy={isBusy(selectedStock.ticker, selectedStock.exchange)}
                  onClick={() =>
                    toggleWatchlist({
                      stockId: selectedStock.id,
                      ticker: selectedStock.ticker,
                      exchange: selectedStock.exchange,
                      bseCode: selectedStock.bse_code,
                    })
                  }
                />
                <Link to={`/app/compare-stocks?stock_a=${selectedStock.id}`} className="btn btn-secondary" style={{ fontSize: '12px', padding: '4px 10px', textDecoration: 'none' }}>
                  <ArrowLeftRight size={13} /> Compare Peer
                </Link>
                <Link to="/app/market-data" className="btn btn-secondary" style={{ fontSize: '12px', padding: '4px 10px', textDecoration: 'none' }}>
                  <TrendingUp size={13} /> Market Chart
                </Link>
                <Link to="/app/stock-explorer" className="btn btn-primary" style={{ fontSize: '12px', padding: '4px 10px', textDecoration: 'none' }}>
                  Company Overview →
                </Link>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '14px', marginBottom: '18px' }}>
              <div style={{ padding: '12px 14px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Latest Closing Price
                </div>
                <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '2px' }}>
                  {stockSummary?.latest_price != null ? `₹${Number(stockSummary.latest_price).toFixed(2)}` : 'Not Available'}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                  {stockSummary?.latest_trading_date ? String(stockSummary.latest_trading_date) : 'Daily EOD Record'}
                </div>
              </div>

              <div style={{ padding: '12px 14px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Exchange Listing
                </div>
                <div style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '2px' }}>
                  {selectedStock.exchange}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                  Symbol: {selectedStock.ticker}
                </div>
              </div>

              <div style={{ padding: '12px 14px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Sector
                </div>
                <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--color-text-primary)', marginTop: '4px' }}>
                  {selectedStock.sector || 'Equities'}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                  {selectedStock.industry || 'Indian Listed Security'}
                </div>
              </div>

              <div style={{ padding: '12px 14px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  ISIN Identifier
                </div>
                <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--color-text-primary)', marginTop: '4px' }}>
                  {selectedStock.isin || 'Registered'}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                  Security Reference
                </div>
              </div>
            </div>

            <div
              onClick={() => navigate('/app/comprehensive-research')}
              style={{
                padding: '14px 16px',
                marginBottom: '14px',
                backgroundColor: '#F0F6FF',
                border: '1px solid #BFDBFE',
                borderRadius: 'var(--radius-xs)',
                cursor: 'pointer',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '12px',
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '14px', color: 'var(--color-primary)' }}>
                  <Layers size={16} />
                  <span>Comprehensive Multi-Agent Research (LangGraph Supervisor)</span>
                </div>
                <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', margin: '4px 0 0' }}>
                  Execute all four specialist agents over a single atomic snapshot and compile a unified, conflict-audited equity research report.
                </p>
              </div>
              <ArrowRight size={16} color="var(--color-primary)" />
            </div>

            <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '10px' }}>
              Research Agents
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '14px' }}>
              {RESEARCH_AGENTS_LIST.map((ag) => {
                const Icon = ag.icon;
                return (
                  <div
                    key={ag.name}
                    onClick={() => navigate(ag.path)}
                    style={{
                      padding: '14px 16px',
                      backgroundColor: '#FFFFFF',
                      border: '1px solid var(--color-border)',
                      borderRadius: 'var(--radius-xs)',
                      cursor: 'pointer'
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '6px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '13px', color: 'var(--color-text-primary)' }}>
                        <Icon size={16} color="var(--color-primary)" />
                        {ag.name}
                      </div>
                      <ArrowRight size={13} color="var(--color-text-muted)" />
                    </div>
                    <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: '1.45', margin: 0 }}>
                      {ag.desc}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="enterprise-card" style={{ padding: '44px 24px', textAlign: 'center', marginBottom: 0 }}>
            <Building2 size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px', opacity: 0.8 }} />
            <h2 style={{ fontSize: '17px', fontWeight: 700, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
              No Company Currently Selected
            </h2>
            <p style={{ fontSize: '13px', color: 'var(--color-text-secondary)', maxWidth: '520px', margin: '0 auto 18px', lineHeight: 1.6 }}>
              Your workspace is ready. Review Market Intelligence above, search for an Indian listed security, or open Stock Explorer to run specialist research.
            </p>
            <Link to="/app/stock-explorer" className="btn btn-primary" style={{ textDecoration: 'none' }}>
              Open Stock Explorer
            </Link>
          </div>
        )}
      </div>
    </ErrorBoundary>
  );
}

export default Overview;
