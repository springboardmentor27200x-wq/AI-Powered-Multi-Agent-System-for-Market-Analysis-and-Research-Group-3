import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Link, useSearchParams, useNavigate } from 'react-router-dom';
import {
  Scale,
  Search,
  TrendingUp,
  ShieldAlert,
  BarChart2,
  AlertTriangle,
  AlertCircle,
  Info,
  RotateCw,
  ArrowRight,
  Bookmark,
  Clock
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';
import { ComparisonLineChart } from '../components/common/ComparisonLineChart';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

const COMPARE_PERIODS = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
];

const COLOR_A = '#172B45';
const COLOR_B = '#0D9488';

function UnitGroupedBarChart({ title, unitSuffix = '', rows = [], tickerA, tickerB, fixedMax = null }) {
  const validRows = rows.filter(
    (r) => r.comparable && r.company_a_value != null && r.company_b_value != null
  );
  const excludedCount = rows.length - validRows.length;

  if (validRows.length === 0) {
    return (
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <div className="card-title">
            <BarChart2 size={15} color="var(--color-primary)" />
            <span>{title}</span>
          </div>
        </div>
        <div style={{ padding: '20px', fontSize: '12.5px', color: 'var(--color-text-muted)', textAlign: 'center' }}>
          No comparable {title.toLowerCase()} observations available for both companies under compatible units/scope. Missing items are never rendered as zero.
        </div>
      </div>
    );
  }

  const maxAbs =
    fixedMax ||
    Math.max(
      1,
      ...validRows.flatMap((r) => [Math.abs(r.company_a_value), Math.abs(r.company_b_value)])
    );

  return (
    <div className="enterprise-card" style={{ marginBottom: 0 }}>
      <div className="card-header">
        <div className="card-title">
          <BarChart2 size={15} color="var(--color-primary)" />
          <span>{title}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', fontSize: '11px' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
            <span style={{ width: '9px', height: '9px', backgroundColor: COLOR_A, borderRadius: '2px', display: 'inline-block' }} />
            <strong>{tickerA}</strong>
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
            <span style={{ width: '9px', height: '9px', backgroundColor: COLOR_B, borderRadius: '2px', display: 'inline-block' }} />
            <strong>{tickerB}</strong>
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {validRows.map((r) => {
          const wA = Math.min(100, (Math.abs(r.company_a_value) / maxAbs) * 100);
          const wB = Math.min(100, (Math.abs(r.company_b_value) / maxAbs) * 100);
          return (
            <div key={r.metric_key} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                <span style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                  {r.label}
                  {(r.company_a_provisional || r.company_b_provisional) && (
                    <span style={{ fontSize: '10px', color: '#B45309', marginLeft: '5px' }}>(Provisional/Fallback)</span>
                  )}
                </span>
                <span className="tabular-nums" style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                  {tickerA}: <strong>{r.company_a_formatted}</strong> | {tickerB}: <strong>{r.company_b_formatted}</strong>
                </span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                <div style={{ height: '7px', backgroundColor: '#EEF2F6', borderRadius: '3px', overflow: 'hidden' }}>
                  <div style={{ width: `${wA}%`, height: '100%', backgroundColor: COLOR_A }} title={`${tickerA}: ${r.company_a_value}${unitSuffix}`} />
                </div>
                <div style={{ height: '7px', backgroundColor: '#EEF2F6', borderRadius: '3px', overflow: 'hidden' }}>
                  <div style={{ width: `${wB}%`, height: '100%', backgroundColor: COLOR_B }} title={`${tickerB}: ${r.company_b_value}${unitSuffix}`} />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {excludedCount > 0 && (
        <div style={{ marginTop: '10px', fontSize: '11px', color: 'var(--color-text-muted)' }}>
          Note: {excludedCount} metric{excludedCount === 1 ? '' : 's'} excluded from bars due to unavailable or incompatible data (see full table below).
        </div>
      )}
    </div>
  );
}

export function CompareStocks() {
  const { selectedStock, selectStock } = useStock();
  const { syncPageContext } = useCopilotContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [recentItems, setRecentItems] = useState([]);
  const [watchlistItems, setWatchlistItems] = useState([]);
  const [catalogStocks, setCatalogStocks] = useState([]);

  const [stockAId, setStockAId] = useState(() => {
    const raw = searchParams.get('stock_a');
    return raw && /^\d+$/.test(raw) ? Number(raw) : '';
  });
  const [stockBId, setStockBId] = useState(() => {
    const raw = searchParams.get('stock_b');
    return raw && /^\d+$/.test(raw) ? Number(raw) : '';
  });
  const [period, setPeriod] = useState(() => {
    const raw = (searchParams.get('period') || '1y').toLowerCase();
    return ['1mo', '3mo', '6mo', '1y'].includes(raw) ? raw : '1y';
  });
  const [includeBenchmark, setIncludeBenchmark] = useState(true);

  const [searchSlot, setSearchSlot] = useState('B'); // 'A' | 'B'
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);

  const [comparison, setComparison] = useState(null);
  const [loadingCompare, setLoadingCompare] = useState(false);
  const [compareError, setCompareError] = useState(null);

  // Load recent companies + watchlist suggestions without creating artificial searches
  const loadSuggestions = useCallback(async () => {
    try {
      const [recRes, wlRes, baseSearch] = await Promise.all([
        api.getRecentCompanies(),
        api.getWatchlist(),
        api.searchStocks('a', 'ALL', false),
      ]);
      const recs = Array.isArray(recRes?.items) ? recRes.items : [];
      const wls = Array.isArray(wlRes?.items) ? wlRes.items : [];
      setRecentItems(recs);
      setWatchlistItems(wls);

      const mergedMap = new Map();
      const addOpt = (id, ticker, name, exchange) => {
        if (!id || mergedMap.has(id)) return;
        mergedMap.set(id, { stock_id: id, ticker, company_name: name, exchange });
      };
      recs.forEach((r) => addOpt(r.stock_id, r.ticker, r.company_name, r.exchange));
      wls.forEach((w) => addOpt(w.stock_id, w.ticker, w.company_name, w.exchange));
      if (selectedStock?.id) {
        addOpt(selectedStock.id, selectedStock.ticker, selectedStock.name, selectedStock.exchange);
      }
      (baseSearch?.results || []).filter((s) => s.is_saved && s.id).forEach((s) => addOpt(s.id, s.ticker, s.name, s.exchange));
      setCatalogStocks(Array.from(mergedMap.values()));

      // Default to top 2 recent companies ONLY when user hasn't picked via URL
      setStockAId((prevA) => {
        if (prevA) return prevA;
        if (selectedStock?.id) return selectedStock.id;
        return recs[0]?.stock_id || wls[0]?.stock_id || '';
      });
      setStockBId((prevB) => {
        if (prevB) return prevB;
        const chosenA = Number(searchParams.get('stock_a')) || selectedStock?.id || recs[0]?.stock_id || wls[0]?.stock_id;
        const candidate = recs.find((r) => r.stock_id !== chosenA) || wls.find((w) => w.stock_id !== chosenA);
        return candidate?.stock_id || '';
      });
    } catch {
      // Non-fatal suggestion fallback
    }
  }, [selectedStock?.id, selectedStock?.ticker, selectedStock?.name, selectedStock?.exchange, searchParams]);

  useEffect(() => {
    loadSuggestions();
  }, [loadSuggestions]);

  const executeComparison = useCallback(async (idA, idB, per, bench) => {
    if (!idA || !idB) return;
    if (Number(idA) === Number(idB)) {
      setComparison(null);
      setCompareError('Select two different companies to run a visual comparison.');
      return;
    }
    setLoadingCompare(true);
    setCompareError(null);
    try {
      const data = await api.compareStocks({
        stockAId: Number(idA),
        stockBId: Number(idB),
        period: per,
        includeBenchmark: bench,
      });
      setComparison(data);
    } catch (err) {
      setComparison(null);
      setCompareError(err?.message || 'Unable to compare selected companies.');
    } finally {
      setLoadingCompare(false);
    }
  }, []);

  useEffect(() => {
    if (stockAId && stockBId && Number(stockAId) !== Number(stockBId)) {
      executeComparison(stockAId, stockBId, period, includeBenchmark);
    } else if (stockAId && stockBId && Number(stockAId) === Number(stockBId)) {
      setComparison(null);
      setCompareError('Select two different companies for comparison.');
    }
  }, [stockAId, stockBId, period, includeBenchmark, executeComparison]);

  // Sync authoritative Copilot context whenever comparison resolves
  useEffect(() => {
    if (!comparison?.company_a || !comparison?.company_b) return;
    syncPageContext({
      stockId: comparison.company_a.stock_id,
      stockTicker: comparison.company_a.ticker,
      stockExchange: comparison.company_a.exchange,
      comparisonStockId: comparison.company_b.stock_id,
      comparisonTicker: comparison.company_b.ticker,
      analysisPeriod: comparison.period || period,
      workflowId: comparison.company_a.authorized_workflow_id || null,
      isHistorical: false,
    });
  }, [comparison, period, syncPageContext]);

  const handleManualSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setIsSearching(true);
    try {
      const res = await api.searchStocks(searchQuery.trim(), 'ALL', false);
      setSearchResults(res?.results || []);
    } catch {
      setSearchResults([]);
    } finally {
      setIsSearching(false);
    }
  };

  const handlePickFromSearch = async (item) => {
    try {
      let sid = item.id;
      if (!sid) {
        const ensured = await api.selectStock(item.ticker, item.exchange, item.bse_code, null, null, 'COMPARE_STOCKS');
        sid = ensured?.id;
      }
      if (!sid) return;
      setCatalogStocks((prev) => {
        if (prev.some((x) => x.stock_id === sid)) return prev;
        return [...prev, { stock_id: sid, ticker: item.ticker, company_name: item.name, exchange: item.exchange }];
      });
      if (searchSlot === 'A') {
        setStockAId(sid);
        setSearchParams((prev) => {
          const next = new URLSearchParams(prev);
          next.set('stock_a', String(sid));
          return next;
        }, { replace: true });
      } else {
        setStockBId(sid);
        setSearchParams((prev) => {
          const next = new URLSearchParams(prev);
          next.set('stock_b', String(sid));
          return next;
        }, { replace: true });
      }
      setSearchResults([]);
      setSearchQuery('');
    } catch (err) {
      setCompareError(err?.message || 'Unable to assign searched company to comparison slot.');
    }
  };

  const handleOpenRunResearch = async (profile) => {
    if (!profile?.ticker) return;
    await selectStock(profile.ticker, profile.exchange, null, null, null, 'COMPARE_STOCKS');
    navigate('/app/comprehensive-research');
  };

  const pctMetrics = useMemo(() => {
    if (!comparison?.financial_metrics) return [];
    return comparison.financial_metrics.filter((m) => m.unit_group === 'PERCENT' && (m.category === 'PROFITABILITY' || m.category === 'GROWTH'));
  }, [comparison]);

  const ratioMultiples = useMemo(() => {
    if (!comparison?.financial_metrics) return [];
    return comparison.financial_metrics.filter((m) => m.unit_group === 'RATIO' || m.unit_group === 'MULTIPLE');
  }, [comparison]);

  const boundedScores = useMemo(() => {
    if (!comparison?.financial_metrics) return [];
    return comparison.financial_metrics.filter((m) => m.unit_group === 'SCORE_100');
  }, [comparison]);

  const ca = comparison?.company_a;
  const cb = comparison?.company_b;
  const pp = comparison?.price_performance;
  const bench = pp?.benchmark;
  const riskRows = (comparison?.financial_metrics || []).filter((m) => m.category === 'MARKET_RISK');

  const copilotContextOverrides = comparison
    ? {
        stockId: ca?.stock_id,
        stockTicker: ca?.ticker,
        stockExchange: ca?.exchange,
        comparisonStockId: cb?.stock_id,
        comparisonTicker: cb?.ticker,
        analysisPeriod: period,
      }
    : {};

  return (
    <ErrorBoundary fallbackTitle="Company Comparison Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
        {/* Header */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '14px',
            marginBottom: 0,
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <Scale size={18} color="var(--color-primary)" />
              <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)', margin: 0 }}>
                Company-to-Company Comparison Workspace
              </h1>
              <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>Stored Evidence &amp; Aligned Prices</span>
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px', marginBottom: 0 }}>
              Compare two distinct NSE/BSE companies across common-date normalized returns, NIFTY 50 relative performance, drawdowns, and compatibility-checked metrics. Separate from Historical Report Comparison.
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
            {comparison && (
              <AskCopilotButton
                label="Explain Company Comparison"
                metricLabel={`${ca?.ticker} vs ${cb?.ticker}`}
                prompt={`Compare ${ca?.ticker} and ${cb?.ticker} over the ${period.toUpperCase()} window across aligned price performance, NIFTY 50 relative return, profitability ratios, risk exposure, and any compatibility or missing metric limitations.`}
                contextOverrides={{ ...copilotContextOverrides, metricId: 'company_comparison' }}
              />
            )}
            <Link to="/app/compare-reports" className="btn btn-secondary" style={{ fontSize: '12px', textDecoration: 'none' }}>
              Compare Same-Company Reports →
            </Link>
          </div>
        </div>

        {/* Beginner Comparison Guide */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.compare_stocks} compact />
          <TopicExplorerStrip topicIds={['nifty50', 'pe_ratio', 'roe', 'max_drawdown']} heading="Comparison Concepts" />
        </div>

        {/* Selector Controls */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px', alignItems: 'end' }}>
            <div>
              <label htmlFor="compare-stock-a" style={{ display: 'block', fontSize: '11.5px', fontWeight: 700, color: COLOR_A, marginBottom: '5px' }}>
                Company A (Primary Navy)
              </label>
              <select
                id="compare-stock-a"
                value={stockAId}
                onChange={(e) => {
                  const v = e.target.value ? Number(e.target.value) : '';
                  setStockAId(v);
                }}
                style={{ width: '100%', padding: '7px 10px', fontSize: '12.5px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
              >
                <option value="">Select Company A...</option>
                {catalogStocks.map((s) => (
                  <option key={`opt-a-${s.stock_id}`} value={s.stock_id}>
                    {s.ticker} — {s.company_name} ({s.exchange})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="compare-stock-b" style={{ display: 'block', fontSize: '11.5px', fontWeight: 700, color: COLOR_B, marginBottom: '5px' }}>
                Company B (Secondary Teal)
              </label>
              <select
                id="compare-stock-b"
                value={stockBId}
                onChange={(e) => {
                  const v = e.target.value ? Number(e.target.value) : '';
                  setStockBId(v);
                }}
                style={{ width: '100%', padding: '7px 10px', fontSize: '12.5px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
              >
                <option value="">Select Company B...</option>
                {catalogStocks.map((s) => (
                  <option key={`opt-b-${s.stock_id}`} value={s.stock_id} disabled={Number(stockAId) === s.stock_id}>
                    {s.ticker} — {s.company_name} ({s.exchange})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '5px' }}>
                Comparison Horizon
              </label>
              <div style={{ display: 'flex', gap: '3px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: '4px' }}>
                {COMPARE_PERIODS.map((p) => (
                  <button
                    key={p.value}
                    type="button"
                    onClick={() => setPeriod(p.value)}
                    style={{
                      flex: 1,
                      padding: '5px 8px',
                      fontSize: '12px',
                      fontWeight: 600,
                      border: 'none',
                      borderRadius: '3px',
                      cursor: 'pointer',
                      backgroundColor: period === p.value ? '#FFFFFF' : 'transparent',
                      color: period === p.value ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                    }}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--color-text-primary)', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeBenchmark}
                  onChange={(e) => setIncludeBenchmark(e.target.checked)}
                />
                <span>Overlay NIFTY 50 Benchmark</span>
              </label>
              <button
                type="button"
                onClick={() => executeComparison(stockAId, stockBId, period, includeBenchmark)}
                disabled={!stockAId || !stockBId || Number(stockAId) === Number(stockBId) || loadingCompare}
                className="btn btn-primary"
                style={{ fontSize: '12.5px' }}
              >
                {loadingCompare ? 'Comparing...' : 'Compare Companies'}
              </button>
            </div>
          </div>

          {/* Suggestions Bar: Recent & Watchlist + Manual Symbol Lookup */}
          <div style={{ marginTop: '14px', paddingTop: '12px', borderTop: '1px solid var(--color-border-subtle)', display: 'flex', flexDirection: 'column', gap: '10px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', fontSize: '11.5px' }}>
              {recentItems.length >= 2 && (
                <button
                  type="button"
                  onClick={() => {
                    setStockAId(recentItems[0].stock_id);
                    setStockBId(recentItems[1].stock_id);
                  }}
                  className="btn btn-secondary"
                  style={{ fontSize: '11px', padding: '3px 9px' }}
                >
                  <Clock size={11} /> Use Recent Pair: {recentItems[0].ticker} vs {recentItems[1].ticker}
                </button>
              )}
              {watchlistItems.length >= 2 && (
                <button
                  type="button"
                  onClick={() => {
                    setStockAId(watchlistItems[0].stock_id);
                    setStockBId(watchlistItems[1].stock_id);
                  }}
                  className="btn btn-secondary"
                  style={{ fontSize: '11px', padding: '3px 9px' }}
                >
                  <Bookmark size={11} /> Use Watchlist Pair: {watchlistItems[0].ticker} vs {watchlistItems[1].ticker}
                </button>
              )}
            </div>

            <form onSubmit={handleManualSearch} style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
              <select
                aria-label="Assign company search result to slot"
                value={searchSlot}
                onChange={(e) => setSearchSlot(e.target.value)}
                style={{ padding: '6px 8px', fontSize: '12px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
              >
                <option value="B">Assign Search to Company B</option>
                <option value="A">Assign Search to Company A</option>
              </select>
              <div style={{ position: 'relative', flex: '1 1 240px', maxWidth: '380px' }}>
                <Search size={14} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: 'var(--color-text-muted)' }} />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Find another NSE/BSE company to compare..."
                  style={{ width: '100%', padding: '6px 10px 6px 30px', fontSize: '12px', border: '1px solid var(--color-border)', borderRadius: '4px' }}
                />
              </div>
              <button type="submit" disabled={isSearching || !searchQuery.trim()} className="btn btn-secondary" style={{ fontSize: '12px', padding: '6px 12px' }}>
                {isSearching ? 'Searching...' : 'Find Company'}
              </button>
            </form>

            {searchResults.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {searchResults.slice(0, 6).map((item) => (
                  <button
                    key={`${item.ticker}-${item.exchange}`}
                    type="button"
                    onClick={() => handlePickFromSearch(item)}
                    className="btn btn-secondary"
                    style={{ fontSize: '11px', padding: '4px 9px' }}
                  >
                    + Assign to {searchSlot}: <strong>{item.ticker}</strong> ({item.name})
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {compareError && (
          <div role="alert" style={{ padding: '12px 16px', backgroundColor: '#FEF2F2', border: '1px solid #FECACA', borderRadius: '4px', color: '#991B1B', fontSize: '13px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertCircle size={16} />
            <span>{compareError}</span>
          </div>
        )}

        {loadingCompare && (
          <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center', marginBottom: 0 }}>
            <RotateCw size={24} color="var(--color-primary)" className="spin-animation" style={{ marginBottom: '8px' }} />
            <div style={{ fontSize: '13px', fontWeight: 600 }}>Aligning Market Series &amp; Evaluating Financial Compatibility...</div>
          </div>
        )}

        {comparison && !loadingCompare && (
          <>
            {/* Compatibility & Cross-Sector Disclosures */}
            {(comparison.compatibility_disclosures || []).length > 0 && (
              <div style={{ padding: '12px 16px', backgroundColor: '#FFFBEB', border: '1px solid #FDE68A', borderRadius: '4px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <div style={{ fontSize: '12.5px', fontWeight: 700, color: '#92400E', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <AlertTriangle size={15} />
                  <span>Comparability &amp; Sector Disclosures</span>
                </div>
                {comparison.compatibility_disclosures.map((d, i) => (
                  <div key={i} style={{ fontSize: '12px', color: '#78350F' }}>
                    • {d.message}
                  </div>
                ))}
              </div>
            )}

            {/* Side-by-Side Identity & Research Readiness */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '14px' }}>
              {[
                { prof: ca, accent: COLOR_A, slot: 'Company A' },
                { prof: cb, accent: COLOR_B, slot: 'Company B' },
              ].map(({ prof, accent, slot }) => (
                <div key={prof.stock_id} className="enterprise-card" style={{ marginBottom: 0, borderTop: `3px solid ${accent}` }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px', flexWrap: 'wrap' }}>
                    <div>
                      <div style={{ fontSize: '11px', fontWeight: 700, color: accent, textTransform: 'uppercase' }}>{slot}</div>
                      <h2 style={{ fontSize: '16px', fontWeight: 700, color: 'var(--color-text-primary)', margin: '2px 0' }}>
                        {prof.company_name} ({prof.ticker})
                      </h2>
                      <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                        {prof.exchange} • {prof.sector} • Reporting: {prof.reporting_period}
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div className="tabular-nums" style={{ fontSize: '18px', fontWeight: 700 }}>
                        {prof.latest_price != null ? `₹${Number(prof.latest_price).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : 'No Price'}
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                        {prof.latest_trading_date || 'No EOD Date'} • {prof.price_sessions_count} sessions
                      </div>
                    </div>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '6px', marginTop: '10px', fontSize: '11.5px' }}>
                    <div>Fundamental: <strong>{prof.classifications?.FUNDAMENTAL}</strong></div>
                    <div>Technical: <strong>{prof.classifications?.TECHNICAL}</strong></div>
                    <div>Sentiment: <strong>{prof.classifications?.NEWS_SENTIMENT}</strong></div>
                    <div>Risk: <strong>{prof.classifications?.RISK}</strong></div>
                  </div>

                  {prof.missing_research_notice && (
                    <div style={{ marginTop: '10px', paddingTop: '8px', borderTop: '1px solid var(--color-border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)', flex: 1 }}>
                        {prof.missing_research_notice}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleOpenRunResearch(prof)}
                        className="btn btn-secondary"
                        style={{ fontSize: '11px', padding: '3px 9px' }}
                      >
                        Run Research <ArrowRight size={11} />
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>

            {/* Section 9 & 13: Normalized Price Performance & Benchmark-Relative Returns */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <TrendingUp size={16} color="var(--color-primary)" />
                  <span>Normalized Price Performance (Base 100 on {pp?.start_date || 't0'})</span>
                </div>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Price Difference"
                    metricLabel="Price Performance Comparison"
                    prompt={`Explain the normalized price return difference between ${ca?.ticker} and ${cb?.ticker} over ${pp?.start_date || ''} to ${pp?.end_date || ''} (${period.toUpperCase()}) using only aligned observations.`}
                    contextOverrides={{ ...copilotContextOverrides, metricId: 'price_performance_diff' }}
                    compact
                  />
                  <AskCopilotButton
                    label="Explain Benchmark Relative"
                    metricLabel="NIFTY 50 Benchmark Comparison"
                    prompt={`Explain how ${ca?.ticker} and ${cb?.ticker} performed relative to NIFTY 50 over compatible sessions during the ${period.toUpperCase()} period.`}
                    contextOverrides={{ ...copilotContextOverrides, metricId: 'benchmark_performance' }}
                    compact
                  />
                </div>
              </div>

              {pp?.status === 'AVAILABLE' ? (
                <>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '10px', marginBottom: '12px' }}>
                    <div style={{ padding: '9px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', borderLeft: `3px solid ${COLOR_A}` }}>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>{ca?.ticker} Period Return</div>
                      <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, marginTop: '2px' }}>
                        {pp.performance_summary.company_a_return_pct > 0 ? '+' : ''}{pp.performance_summary.company_a_return_pct}%
                      </div>
                    </div>
                    <div style={{ padding: '9px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', borderLeft: `3px solid ${COLOR_B}` }}>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>{cb?.ticker} Period Return</div>
                      <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, marginTop: '2px' }}>
                        {pp.performance_summary.company_b_return_pct > 0 ? '+' : ''}{pp.performance_summary.company_b_return_pct}%
                      </div>
                    </div>
                    <div style={{ padding: '9px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>Return Spread (A − B)</div>
                      <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, marginTop: '2px' }}>
                        {pp.performance_summary.difference_pp > 0 ? '+' : ''}{pp.performance_summary.difference_pp} pp
                      </div>
                    </div>
                    <div style={{ padding: '9px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>vs NIFTY 50 Benchmark</div>
                      {bench?.available ? (
                        <div className="tabular-nums" style={{ fontSize: '12px', fontWeight: 600, marginTop: '4px' }}>
                          <div>NIFTY 50: {bench.benchmark_return_pct > 0 ? '+' : ''}{bench.benchmark_return_pct}%</div>
                          <div>{ca?.ticker}: {bench.company_a_relative_pp > 0 ? '+' : ''}{bench.company_a_relative_pp} pp</div>
                          <div>{cb?.ticker}: {bench.company_b_relative_pp > 0 ? '+' : ''}{bench.company_b_relative_pp} pp</div>
                        </div>
                      ) : (
                        <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                          Unavailable ({bench?.reason || 'Insufficient NIFTY 50 sessions'})
                        </div>
                      )}
                    </div>
                  </div>

                  <ComparisonLineChart
                    data={pp.series}
                    mode="normalized"
                    tickerA={ca?.ticker}
                    tickerB={cb?.ticker}
                    showBenchmark={Boolean(includeBenchmark && bench?.available)}
                    height={320}
                  />

                  <div style={{ marginTop: '8px', fontSize: '11px', color: 'var(--color-text-secondary)', lineHeight: 1.5 }}>
                    <div><strong>Aligned Window:</strong> {pp.start_date} to {pp.end_date} ({pp.common_sessions} common trading dates) • Basis: <code>{pp.price_basis}</code></div>
                    <div>{pp.basis_disclosure}</div>
                    {bench?.available && <div>{bench.basis_disclosure}</div>}
                  </div>
                </>
              ) : (
                <div style={{ padding: '28px', textAlign: 'center', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
                  {pp?.basis_disclosure || 'Insufficient overlapping trading dates to compute normalized performance.'}
                </div>
              )}
            </div>

            {/* Section 12: Comparative Drawdown & Risk Metrics */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <ShieldAlert size={16} color="var(--color-primary)" />
                  <span>Drawdown &amp; Historical Risk Comparison</span>
                </div>
                <AskCopilotButton
                  label="Explain Risk Differences"
                  metricLabel="Risk & Drawdown Comparison"
                  prompt={`Compare the historical annualized volatility, maximum drawdown, daily 95% VaR, and composite risk contributors of ${ca?.ticker} and ${cb?.ticker}.`}
                  contextOverrides={{ ...copilotContextOverrides, metricId: 'risk_diff' }}
                  compact
                />
              </div>

              {(pp?.drawdown_series || []).length >= 2 && (
                <ComparisonLineChart
                  data={pp.drawdown_series}
                  mode="drawdown"
                  tickerA={ca?.ticker}
                  tickerB={cb?.ticker}
                  showBenchmark={false}
                  height={240}
                />
              )}

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '10px', marginTop: '12px' }}>
                {riskRows.map((rm) => (
                  <div key={rm.metric_key} style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                    <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>{rm.label}</div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '5px', fontSize: '12.5px' }}>
                      <span><strong style={{ color: COLOR_A }}>{ca?.ticker}:</strong> <span className="tabular-nums">{rm.company_a_formatted}</span></span>
                      <span><strong style={{ color: COLOR_B }}>{cb?.ticker}:</strong> <span className="tabular-nums">{rm.company_b_formatted}</span></span>
                    </div>
                  </div>
                ))}
              </div>
              <div style={{ marginTop: '8px', fontSize: '11px', color: 'var(--color-text-muted)' }}>
                {comparison.risk_contributors?.disclosure}
              </div>
            </div>

            {/* Section 10: Unit-Separated Grouped Bar Charts */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
              <UnitGroupedBarChart
                title="Profitability & Growth (%)"
                unitSuffix="%"
                rows={pctMetrics}
                tickerA={ca?.ticker}
                tickerB={cb?.ticker}
              />
              <UnitGroupedBarChart
                title="Stability & Valuation Multiples (x)"
                unitSuffix="x"
                rows={ratioMultiples}
                tickerA={ca?.ticker}
                tickerB={cb?.ticker}
              />
            </div>

            <UnitGroupedBarChart
              title="Deterministic Assessment Scores (0–100 Scale)"
              rows={boundedScores}
              tickerA={ca?.ticker}
              tickerB={cb?.ticker}
              fixedMax={100}
            />

            {/* Exact Value Financial & Risk Compatibility Matrix */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <Info size={16} color="var(--color-primary)" />
                  <span>Full Financial &amp; Risk Metric Matrix</span>
                </div>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Profitability Differences"
                    metricLabel="Profitability Comparison"
                    prompt={`Compare the profitability margins and capital return ratios (ROE, ROA) of ${ca?.ticker} and ${cb?.ticker} cleanly across their disclosed reporting periods.`}
                    contextOverrides={{ ...copilotContextOverrides, metricId: 'profitability_diff' }}
                    compact
                  />
                  <AskCopilotButton
                    label="Explain Missing Metrics"
                    metricLabel="Missing / Incompatible Metrics"
                    prompt={`Explain why any financial or valuation metrics are marked unavailable or non-comparable between ${ca?.ticker} and ${cb?.ticker}.`}
                    contextOverrides={{ ...copilotContextOverrides, metricId: 'missing_comparison_metrics' }}
                    compact
                  />
                </div>
              </div>

              <div style={{ overflowX: 'auto' }}>
                <table className="enterprise-table" style={{ fontSize: '12px' }}>
                  <thead>
                    <tr>
                      <th>Group</th>
                      <th>Metric</th>
                      <th>Unit</th>
                      <th>{ca?.ticker}</th>
                      <th>{cb?.ticker}</th>
                      <th>Compatibility Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(comparison.financial_metrics || []).map((row) => (
                      <tr key={row.metric_key}>
                        <td><span className="badge badge-neutral" style={{ fontSize: '10px' }}>{row.category}</span></td>
                        <td style={{ fontWeight: 600 }}>{row.label}</td>
                        <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{row.unit_group}</td>
                        <td className="tabular-nums">{row.company_a_formatted}</td>
                        <td className="tabular-nums">{row.company_b_formatted}</td>
                        <td>
                          <span
                            className={`badge ${
                              row.status === 'COMPARABLE'
                                ? 'badge-success'
                                : row.status === 'COMPARABLE_WITH_CAVEATS'
                                ? 'badge-warning'
                                : 'badge-neutral'
                            }`}
                            style={{ fontSize: '10px' }}
                            title={row.note || ''}
                          >
                            {row.status.replace(/_/g, ' ')}
                          </span>
                          {row.note && (
                            <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>{row.note}</div>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div style={{ marginTop: '10px', fontSize: '11.5px', color: 'var(--color-text-secondary)', fontStyle: 'italic' }}>
                {comparison.advisory_disclaimer}
              </div>
            </div>
          </>
        )}
      </div>
    </ErrorBoundary>
  );
}

export default CompareStocks;
