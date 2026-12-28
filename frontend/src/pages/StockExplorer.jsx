import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useSearchParams, useNavigate, Link } from 'react-router-dom';
import {
  Search,
  Building2,
  TrendingUp,
  RefreshCw,
  FileText,
  Newspaper,
  AlertCircle,
  ChevronRight,
  ArrowUpRight,
  ArrowDownRight,
  X,
  Info
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';
import { WatchlistButton } from '../components/common/WatchlistButton';
import { useWatchlistState } from '../hooks/useWatchlistState';

function newActionId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function StockExplorer() {
  const { selectedStock, selectStock, isRefreshing, refreshData } = useStock();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [searchQuery, setSearchQuery] = useState(searchParams.get('q') || '');
  const [exchangeFilter, setExchangeFilter] = useState(searchParams.get('ex') || 'ALL');
  const [searchResults, setSearchResults] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [isSelecting, setIsSelecting] = useState(false);
  const [searchError, setSearchError] = useState(null);

  const lastHistoryIdRef = useRef(null);
  const lastActionIdRef = useRef(null);
  const completedActionIdRef = useRef(null);
  const selectionInFlightRef = useRef(false);

  // Market Summary for active stock
  const [marketData, setMarketData] = useState(null);
  const [docSummary, setDocSummary] = useState(null);
  const [newsSummary, setNewsSummary] = useState(null);
  const [isLoadingDetails, setIsLoadingDetails] = useState(false);
  const { isWatchlisted, isBusy, toggleWatchlist, watchlistError } = useWatchlistState();

  const executeSearch = useCallback(async (queryText, exchange, actionId, signal) => {
    if (!queryText || queryText.trim().length < 1) {
      setSearchResults([]);
      setHasSearched(false);
      return;
    }

    // Avoid repeating an identical search action already resolved in this component instance
    if (actionId && completedActionIdRef.current === actionId) {
      return;
    }

    setIsSearching(true);
    setSearchError(null);
    setHasSearched(true);

    try {
      const res = await api.searchStocks(queryText.trim(), exchange, true, actionId, signal);
      if (signal?.aborted) return;
      setSearchResults(res.results || []);
      lastHistoryIdRef.current = res.history_id || null;
      lastActionIdRef.current = actionId || null;
      if (actionId) {
        completedActionIdRef.current = actionId;
      }
    } catch (err) {
      if (err?.name === 'AbortError' || signal?.aborted) return;
      setSearchError(err.message || 'Failed to execute stock search.');
      setSearchResults([]);
    } finally {
      if (!signal?.aborted) {
        setIsSearching(false);
      }
    }
  }, []);

  // Single Source of Truth: URL searchParams drive search execution cleanly with debounce + AbortController.
  useEffect(() => {
    const q = searchParams.get('q');
    const ex = searchParams.get('ex') || 'ALL';
    const aid = searchParams.get('aid');

    if (!q || !q.trim()) {
      return;
    }

    setSearchQuery(q);
    setExchangeFilter(ex);

    const controller = new AbortController();
    const timer = setTimeout(() => {
      executeSearch(q, ex, aid, controller.signal);
    }, 150);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [searchParams, executeSearch]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const trimmed = searchQuery.trim();
    if (!trimmed) return;
    const aid = newActionId();
    setSearchParams({ q: trimmed, ex: exchangeFilter, aid });
  };

  const handleExchangeChange = (ex) => {
    setExchangeFilter(ex);
    const trimmed = searchQuery.trim();
    if (trimmed) {
      const aid = newActionId();
      setSearchParams({ q: trimmed, ex, aid });
    }
  };

  const handleClearSearch = () => {
    setSearchQuery('');
    setSearchResults([]);
    setHasSearched(false);
    setSearchError(null);
    lastHistoryIdRef.current = null;
    lastActionIdRef.current = null;
    completedActionIdRef.current = null;
    setSearchParams({});
  };

  const handleSelectCompany = async (item) => {
    if (selectionInFlightRef.current || isSelecting) return;
    selectionInFlightRef.current = true;
    setIsSelecting(true);
    setSearchError(null);

    try {
      const histId = lastHistoryIdRef.current;
      const actionId = lastActionIdRef.current;
      const prevStockId = selectedStock?.id;
      const nextStock = await selectStock(item.ticker, item.exchange, item.bse_code, histId, actionId, 'STOCK_EXPLORER');
      if (nextStock?.id && nextStock.id !== prevStockId) {
        setMarketData(null);
        setDocSummary(null);
        setNewsSummary(null);
      }
      setSearchResults([]);
      setHasSearched(false);
      lastHistoryIdRef.current = null;
      lastActionIdRef.current = null;
      // Clear query params silently so subsequent page reloads / navigation don't re-trigger search
      setSearchParams({}, { replace: true });
    } catch (err) {
      setSearchError(err.message || 'Could not select company. Previous company workspace preserved.');
    } finally {
      selectionInFlightRef.current = false;
      setIsSelecting(false);
    }
  };

  useEffect(() => {
    const stockId = selectedStock?.id;
    setMarketData(null);
    setDocSummary(null);
    setNewsSummary(null);
    if (!stockId) return;
    let isMounted = true;

    async function loadStockDetails() {
      setIsLoadingDetails(true);
      try {
        const [mRes, dRes, nRes] = await Promise.allSettled([
          api.getMarketData(stockId, '1y'),
          api.getDocuments(stockId),
          api.getNews(stockId, null, 10)
        ]);

        if (isMounted) {
          setMarketData(mRes.status === 'fulfilled' ? mRes.value : null);
          setDocSummary(dRes.status === 'fulfilled' ? dRes.value : null);
          setNewsSummary(nRes.status === 'fulfilled' ? nRes.value : null);
        }
      } catch (e) {
        console.error('Error fetching stock overview:', e);
      } finally {
        if (isMounted) setIsLoadingDetails(false);
      }
    }

    loadStockDetails();
    return () => { isMounted = false; };
  }, [selectedStock?.id]);

  const summary = marketData?.summary;
  const isPositive = summary?.change != null && summary.change >= 0;

  return (
    <ErrorBoundary fallbackTitle="Stock Explorer Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Search Bar & Exchange Filter */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '14px',
              flexWrap: 'wrap',
              gap: '10px'
            }}
          >
            <div>
              <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Stock Explorer Workspace
              </h1>
              <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                Search covered Indian equities on NSE and BSE by corporate name or stock ticker.
              </p>
            </div>

            <div style={{ display: 'flex', gap: '4px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: 'var(--radius-xs)' }}>
              {['ALL', 'NSE', 'BSE'].map((ex) => (
                <button
                  key={ex}
                  type="button"
                  onClick={() => handleExchangeChange(ex)}
                  style={{
                    padding: '4px 12px',
                    fontSize: '12px',
                    fontWeight: 600,
                    border: 'none',
                    borderRadius: '3px',
                    cursor: 'pointer',
                    backgroundColor: exchangeFilter === ex ? '#FFFFFF' : 'transparent',
                    color: exchangeFilter === ex ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                    boxShadow: exchangeFilter === ex ? '0 1px 2px rgba(0,0,0,0.06)' : 'none'
                  }}
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleSearchSubmit} style={{ display: 'flex', gap: '10px' }}>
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
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search ticker (e.g. RELIANCE, TCS, INFY) or corporate name..."
                style={{
                  width: '100%',
                  padding: '9px 36px 9px 36px',
                  fontSize: '13px',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-xs)',
                  backgroundColor: '#FFFFFF',
                  outline: 'none',
                  color: 'var(--color-text-primary)'
                }}
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={handleClearSearch}
                  style={{
                    position: 'absolute',
                    right: '10px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    background: 'none',
                    border: 'none',
                    cursor: 'pointer',
                    color: 'var(--color-text-muted)'
                  }}
                  title="Clear search"
                >
                  <X size={15} />
                </button>
              )}
            </div>
            <button
              type="submit"
              disabled={isSearching}
              className="btn btn-primary"
              style={{ padding: '0 18px' }}
            >
              {isSearching ? 'Searching...' : 'Search'}
            </button>
          </form>

          <details style={{ marginTop: '10px' }}>
            <summary style={{ fontSize: '11.5px', fontWeight: 600, color: '#285B9E', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
              <Info size={12} color="var(--color-primary)" />
              <span>Coverage &amp; Exchange Guide</span>
            </summary>
            <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                Historical prices, financial statements, and news load on demand for supported NSE and BSE equities (corporate filings load progressively when viewing filings or running comprehensive research).
              </div>
              <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.stock_explorer} compact />
              <TopicExplorerStrip topicIds={['nse_bse', 'equity', 'freshness_coverage']} heading="Exchange & Coverage Terms" />
            </div>
          </details>

          {searchResults.length > 0 && (
            <div
              style={{
                marginTop: '14px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)',
                overflow: 'hidden',
                backgroundColor: '#FFFFFF'
              }}
            >
              <div
                style={{
                  padding: '8px 14px',
                  backgroundColor: '#F8FAFC',
                  fontSize: '11px',
                  fontWeight: 600,
                  color: 'var(--color-text-secondary)',
                  borderBottom: '1px solid var(--color-border)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center'
                }}
              >
                <span>Matching Equities ({searchResults.length})</span>
                <span style={{ fontSize: '11px', fontWeight: 400 }}>
                  {isSelecting ? 'Selecting security...' : 'Select a security to load research'}
                </span>
              </div>
              <div style={{ maxHeight: '260px', overflowY: 'auto' }}>
                {searchResults.map((item) => (
                  <div
                    key={`${item.ticker}-${item.exchange}`}
                    onClick={() => !isSelecting && handleSelectCompany(item)}
                    style={{
                      padding: '10px 14px',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      borderBottom: '1px solid var(--color-border-subtle)',
                      cursor: isSelecting ? 'wait' : 'pointer',
                      opacity: isSelecting ? 0.7 : 1,
                      backgroundColor: selectedStock?.ticker === item.ticker ? '#F0F7FF' : '#FFFFFF'
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <strong style={{ fontSize: '13px', color: 'var(--color-text-primary)' }}>
                          {item.ticker}
                        </strong>
                        <Badge variant={item.exchange === 'NSE' ? 'primary' : 'neutral'}>
                          {item.exchange}
                        </Badge>
                        <span style={{ fontSize: '13px', color: 'var(--color-text-primary)' }}>
                          {item.name}
                        </span>
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                        {item.sector || 'General'} {item.industry ? `• ${item.industry}` : ''} {item.isin ? `• ISIN: ${item.isin}` : ''}
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                      <WatchlistButton
                        compact
                        isSaved={isWatchlisted(item.ticker, item.exchange)}
                        isBusy={isBusy(item.ticker, item.exchange)}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleWatchlist({
                            stockId: item.id || null,
                            ticker: item.ticker,
                            exchange: item.exchange,
                            bseCode: item.bse_code,
                          });
                        }}
                      />
                      <button
                        type="button"
                        disabled={isSelecting}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleSelectCompany(item);
                        }}
                        className="btn btn-secondary"
                        style={{ fontSize: '11px', padding: '3px 8px' }}
                      >
                        {isSelecting ? 'Loading...' : 'Select'} <ChevronRight size={13} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {hasSearched && !isSearching && searchResults.length === 0 && !searchError && (
            <div style={{ marginTop: '12px', padding: '12px 14px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', borderRadius: '4px', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              No matching equities found for "{searchQuery}" within the current searchable universe.
            </div>
          )}

          {searchError && (
            <div
              role="alert"
              style={{
                marginTop: '10px',
                padding: '9px 12px',
                backgroundColor: 'var(--color-negative-bg)',
                border: '1px solid var(--color-negative-subtle)',
                borderRadius: '4px',
                fontSize: '12px',
                color: 'var(--color-negative)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '8px'
              }}
            >
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                <AlertCircle size={14} />
                <span>{searchError}</span>
              </span>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ fontSize: '11px', padding: '3px 9px' }}
                onClick={handleClearSearch}
              >
                Clear &amp; Return
              </button>
            </div>
          )}

          {watchlistError && (
            <div style={{ marginTop: '8px', fontSize: '12px', color: 'var(--color-negative)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <AlertCircle size={14} />
              <span>{watchlistError}</span>
            </div>
          )}
        </div>

        {/* Selected Company Profile */}
        {selectedStock ? (
          <>
            <div
              className="enterprise-card"
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                flexWrap: 'wrap',
                gap: '16px',
                marginBottom: 0
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '4px' }}>
                  <h2 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                    {selectedStock.name}
                  </h2>
                  <Badge variant={selectedStock.exchange === 'NSE' ? 'primary' : 'neutral'}>
                    {selectedStock.exchange}: {selectedStock.ticker}
                  </Badge>
                </div>
                <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
                  <span><strong>Sector:</strong> {selectedStock.sector || 'N/A'}</span>
                  <span><strong>Industry:</strong> {selectedStock.industry || 'N/A'}</span>
                  <span><strong>ISIN:</strong> {selectedStock.isin || 'N/A'}</span>
                </div>
              </div>

              <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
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
                <button
                  type="button"
                  onClick={() => refreshData()}
                  disabled={isRefreshing}
                  className="btn btn-secondary"
                >
                  <RefreshCw size={13} className={isRefreshing ? 'spin-animation' : ''} />
                  {isRefreshing ? 'Refreshing...' : 'Refresh Data'}
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/app/market-data')}
                  className="btn btn-primary"
                >
                  <TrendingUp size={14} /> View Chart
                </button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '14px' }}>
              <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
                  Latest Closing Price
                </div>
                {isLoadingDetails ? (
                  <Skeleton height="32px" />
                ) : summary?.latest_price != null ? (
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
                    <span className="tabular-nums" style={{ fontSize: '24px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                      ₹{summary.latest_price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                    <span
                      className="tabular-nums"
                      style={{
                        fontSize: '12px',
                        fontWeight: 600,
                        color: isPositive ? 'var(--color-positive)' : 'var(--color-negative)',
                        display: 'inline-flex',
                        alignItems: 'center'
                      }}
                    >
                      {isPositive ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}
                      {summary.change > 0 ? `+${summary.change.toFixed(2)}` : summary.change?.toFixed(2)} ({summary.change_percent != null ? `${summary.change_percent}%` : ''})
                    </span>
                  </div>
                ) : (
                  <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>Pending Sync</div>
                )}
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                  Date: {summary?.latest_trading_date ? String(summary.latest_trading_date) : 'Historical'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
                  Day Range (Low — High)
                </div>
                {isLoadingDetails ? (
                  <Skeleton height="32px" />
                ) : summary?.day_low != null && summary?.day_high != null ? (
                  <div className="tabular-nums" style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                    ₹{summary.day_low.toFixed(2)} — ₹{summary.day_high.toFixed(2)}
                  </div>
                ) : (
                  <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>N/A</div>
                )}
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                  Previous close: {summary?.previous_close != null ? `₹${summary.previous_close.toFixed(2)}` : 'N/A'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
                  Trading Volume
                </div>
                {isLoadingDetails ? (
                  <Skeleton height="32px" />
                ) : summary?.latest_volume != null ? (
                  <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                    {summary.latest_volume.toLocaleString('en-IN')}
                  </div>
                ) : (
                  <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>N/A</div>
                )}
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                  Traded shares on session date
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
                  Available Price History
                </div>
                {isLoadingDetails ? (
                  <Skeleton height="32px" />
                ) : (
                  <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                    {summary?.data_points_count || marketData?.prices?.length || 0} Sessions
                  </div>
                )}
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                  Verified EOD records
                </div>
              </div>
            </div>

            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <Building2 size={16} color="var(--color-primary)" />
                  <span>Available Research Coverage</span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '14px' }}>
                <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-xs)', border: '1px solid var(--color-border)', backgroundColor: '#F8FAFC' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', fontWeight: 600 }}>
                      <TrendingUp size={15} color="var(--color-primary)" />
                      Market Prices (OHLCV)
                    </div>
                    <Badge variant={marketData?.prices?.length > 0 ? 'positive' : 'warning'}>
                      {marketData?.prices?.length > 0 ? `${marketData.prices.length} Records` : 'Pending'}
                    </Badge>
                  </div>
                  <Link to="/app/market-data" style={{ fontSize: '11px', color: 'var(--color-primary)', fontWeight: 600, textDecoration: 'none' }}>
                    Open Market Chart →
                  </Link>
                </div>

                <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-xs)', border: '1px solid var(--color-border)', backgroundColor: '#F8FAFC' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', fontWeight: 600 }}>
                      <FileText size={15} color="var(--color-primary)" />
                      Corporate Filings
                    </div>
                    <Badge variant={docSummary?.total_count > 0 ? 'positive' : 'neutral'}>
                      {docSummary?.total_count || 0} Documents
                    </Badge>
                  </div>
                  <Link to="/app/financial-documents" style={{ fontSize: '11px', color: 'var(--color-primary)', fontWeight: 600, textDecoration: 'none' }}>
                    View Filings →
                  </Link>
                </div>

                <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-xs)', border: '1px solid var(--color-border)', backgroundColor: '#F8FAFC' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', fontWeight: 600 }}>
                      <Newspaper size={15} color="var(--color-primary)" />
                      News & Disclosures
                    </div>
                    <Badge variant={newsSummary?.total_count > 0 ? 'positive' : 'neutral'}>
                      {newsSummary?.total_count || 0} Articles
                    </Badge>
                  </div>
                  <Link to="/app/news" style={{ fontSize: '11px', color: 'var(--color-primary)', fontWeight: 600, textDecoration: 'none' }}>
                    View News Stream →
                  </Link>
                </div>
              </div>
            </div>
          </>
        ) : (
          <EmptyState
            icon={Building2}
            title="Select a Company to Begin Research"
            description="Search above for an NSE or BSE listed company (such as RELIANCE or TCS) to load market prices, official filings, and research agents."
          />
        )}
      </div>
    </ErrorBoundary>
  );
}

export default StockExplorer;
