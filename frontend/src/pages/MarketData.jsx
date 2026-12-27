import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  TrendingUp,
  Calendar,
  Database,
  ArrowUpDown,
  Download,
  AlertCircle,
  RefreshCw,
  Info,
  ArrowUpRight,
  ArrowDownRight,
  Building2
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';
import { ChartContainer } from '../components/common/ChartContainer';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { EmptyState } from '../components/common/EmptyState';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

const PERIODS = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
  { label: '2Y', value: '2y' },
  { label: '5Y', value: '5y' }
];

export function MarketData() {
  const { selectedStock } = useStock();
  const { syncPageContext } = useCopilotContext();
  const [period, setPeriod] = useState('1y');
  const [marketData, setMarketData] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const [isSyncing, setIsSyncing] = useState(false);
  const reqSeqRef = useRef(0);

  // Table sorting & pagination
  const [sortOrder, setSortOrder] = useState('desc'); // 'asc' or 'desc'
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 15;

  const fetchHistoricalPrices = useCallback(async () => {
    if (!selectedStock) {
      setMarketData(null);
      return;
    }
    const reqId = ++reqSeqRef.current;
    setIsLoading(true);
    setMarketData(null);
    setError(null);
    try {
      const data = await api.getMarketData(selectedStock.id, period);
      if (reqId === reqSeqRef.current) {
        setMarketData(data);
        setCurrentPage(1);
      }
    } catch (err) {
      if (reqId === reqSeqRef.current) {
        setError(err.message || 'Failed to load market data for selected security.');
      }
    } finally {
      if (reqId === reqSeqRef.current) {
        setIsLoading(false);
      }
    }
  }, [selectedStock?.id, period]);

  const handleManualSync = async () => {
    if (!selectedStock) return;
    setIsSyncing(true);
    setError(null);
    try {
      await api.triggerRefresh(selectedStock.id, {
        refreshMarketData: true,
        refreshNews: false,
        refreshDocuments: false,
        historicalPeriod: period,
      });
      await fetchHistoricalPrices();
    } catch (err) {
      setError(err.message || 'Unable to sync market prices from data provider.');
    } finally {
      setIsSyncing(false);
    }
  };

  useEffect(() => {
    fetchHistoricalPrices();
  }, [fetchHistoricalPrices]);

  useEffect(() => {
    syncPageContext({
      stockId: selectedStock?.id ?? null,
      stockTicker: selectedStock?.ticker ?? null,
      stockExchange: selectedStock?.exchange ?? null,
      analysisPeriod: period,
      workflowId: null,
      resultId: null,
      isHistorical: false,
    });
  }, [selectedStock?.id, selectedStock?.ticker, selectedStock?.exchange, period, syncPageContext]);

  if (!selectedStock) {
    return (
      <EmptyState
        icon={TrendingUp}
        title="No Company Selected"
        description="Select a stock in Stock Explorer or choose an equity from the workspace to view historical OHLCV market data."
      />
    );
  }

  const rawPrices = marketData?.prices || [];
  const summary = marketData?.summary || {};

  // Sort prices for data table
  const sortedPrices = [...rawPrices].sort((a, b) => {
    const timeA = new Date(a.date).getTime();
    const timeB = new Date(b.date).getTime();
    return sortOrder === 'desc' ? timeB - timeA : timeA - timeB;
  });

  const totalPages = Math.ceil(sortedPrices.length / pageSize) || 1;
  const paginatedPrices = sortedPrices.slice(
    (currentPage - 1) * pageSize,
    currentPage * pageSize
  );

  const isPositive = summary?.change != null && summary.change >= 0;

  // Latest trading bar metrics
  const latestPrice = summary.latest_price;
  const dayHigh = summary.day_high;
  const dayLow = summary.day_low;
  const dayVolume = summary.latest_volume;
  const prevClose = summary.previous_close;
  const tradingDate = summary.latest_trading_date ? String(summary.latest_trading_date) : null;

  return (
    <ErrorBoundary fallbackTitle="Market Data Visualizer Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Company Header & Controls Banner */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '16px',
            marginBottom: 0
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                {selectedStock.name}
              </h1>
              <Badge variant={selectedStock.exchange === 'NSE' ? 'primary' : 'neutral'}>
                {selectedStock.exchange}: {selectedStock.ticker}
              </Badge>
              {marketData?.is_synthetic_demo && (
                <Badge variant="warning">
                  Synthetic Demo Data
                </Badge>
              )}
              {selectedStock.provider_symbol && (
                <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                  Provider: <code>{selectedStock.provider_symbol}</code>
                </span>
              )}
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Info size={13} color="var(--color-text-muted)" />
              <span>Historical Daily Prices • Latest Available Closing Records</span>
            </div>
          </div>

          {/* Period Selector Tabs */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <div style={{ display: 'flex', gap: '3px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: 'var(--radius-xs)' }}>
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setPeriod(p.value)}
                  style={{
                    padding: '5px 12px',
                    fontSize: '12px',
                    fontWeight: 600,
                    border: 'none',
                    borderRadius: '3px',
                    cursor: 'pointer',
                    backgroundColor: period === p.value ? '#FFFFFF' : 'transparent',
                    color: period === p.value ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                    boxShadow: period === p.value ? '0 1px 2px rgba(0,0,0,0.06)' : 'none',
                    transition: 'all 0.1s ease'
                  }}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={handleManualSync}
              disabled={isLoading || isSyncing}
              className="btn btn-secondary"
              style={{ padding: '6px 10px', fontSize: '12px' }}
              title="Sync Latest Market Data for Selected Period"
            >
              <RefreshCw size={13} className={(isLoading || isSyncing) ? 'spin-animation' : ''} />
            </button>
          </div>
        </div>

        {/* Progressive Chart Education */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.market_data} compact />
          <TopicExplorerStrip topicIds={['ohlcv', 'candlestick', 'sma', 'adjusted_prices']} heading="Chart Terms Explained" />
        </div>

        {/* Primary Price Statistics Bar */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '14px' }}>
          {/* Latest Closing Price */}
          <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
              Latest Closing Price
            </div>
            {isLoading ? (
              <Skeleton height="32px" />
            ) : latestPrice != null ? (
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
                <span className="tabular-nums" style={{ fontSize: '24px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                  ₹{latestPrice.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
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
              <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>Pending Market Sync</div>
            )}
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Date: {tradingDate || 'Historical Archive'}
            </div>
          </div>

          {/* Day High / Low Range */}
          <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
              Day Range (Low — High)
            </div>
            {isLoading ? (
              <Skeleton height="32px" />
            ) : dayLow != null && dayHigh != null ? (
              <div className="tabular-nums" style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                ₹{dayLow.toFixed(2)} — ₹{dayHigh.toFixed(2)}
              </div>
            ) : (
              <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>N/A</div>
            )}
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Previous Close: {prevClose != null ? `₹${prevClose.toFixed(2)}` : 'N/A'}
            </div>
          </div>

          {/* Trading Volume */}
          <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
              Traded Volume (Shares)
            </div>
            {isLoading ? (
              <Skeleton height="32px" />
            ) : dayVolume != null ? (
              <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                {dayVolume.toLocaleString('en-IN')}
              </div>
            ) : (
              <div style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>N/A</div>
            )}
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Session transaction volume
            </div>
          </div>

          {/* Historical Data Coverage */}
          <div className="enterprise-card" style={{ marginBottom: 0, padding: '16px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '4px' }}>
              Period Coverage & Freshness
            </div>
            {isLoading ? (
              <Skeleton height="32px" />
            ) : (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                  {rawPrices.length} / {marketData?.total_stored_sessions ?? rawPrices.length}
                </span>
                <Badge variant={marketData?.is_stale ? 'warning' : 'success'}>
                  {marketData?.freshness_status || 'CURRENT_EOD'}
                </Badge>
              </div>
            )}
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              {marketData?.available_start_date && marketData?.available_end_date
                ? `DB Span: ${marketData.available_start_date} to ${marketData.available_end_date}`
                : `Source: ${summary.source || 'yfinance'}`}
            </div>
          </div>
        </div>

        {/* Data Verification & Freshness / Incomplete Coverage Notice */}
        <div
          style={{
            padding: '10px 14px',
            backgroundColor: (marketData?.incomplete_coverage || marketData?.is_stale || marketData?.provider_warning || marketData?.is_synthetic_demo) ? '#FFFBEB' : '#F8FAFC',
            border: `1px solid ${(marketData?.incomplete_coverage || marketData?.is_stale || marketData?.provider_warning || marketData?.is_synthetic_demo) ? '#FDE68A' : 'var(--color-border)'}`,
            borderRadius: 'var(--radius-xs)',
            fontSize: '12px',
            color: 'var(--color-text-secondary)',
            display: 'flex',
            flexDirection: 'column',
            gap: '4px'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Info size={14} color="var(--color-primary)" style={{ flexShrink: 0 }} />
            <span>
              <strong>EOD Market Verification:</strong>{' '}
              {marketData?.freshness_note || 'Market data comprises validated end-of-day (EOD) closing records; real-time intraday tick streaming is not enabled.'}{' '}
              {marketData?.retrieved_at && `Last synced: ${new Date(marketData.retrieved_at).toLocaleString('en-IN')}.`}
            </span>
          </div>
          {marketData?.source_disclosure && (
            <div style={{ paddingLeft: '22px', fontSize: '11.5px', color: '#92400E', fontWeight: 500 }}>
              <strong>Data Provenance:</strong> {marketData.source_disclosure}
            </div>
          )}
          {marketData?.coverage_note && (
            <div style={{ paddingLeft: '22px', fontSize: '11.5px' }}>
              <strong>Coverage ({period.toUpperCase()}):</strong> {marketData.coverage_note}
            </div>
          )}
          {marketData?.provider_warning && (
            <div style={{ paddingLeft: '22px', fontSize: '11.5px', color: '#92400E' }}>
              <strong>Provider Warning:</strong> {marketData.provider_warning}
            </div>
          )}
        </div>

        {/* Interactive Chart Section */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <TrendingUp size={16} color="var(--color-primary)" />
              <span>Interactive Price & Volume Chart</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
              <AskCopilotButton
                label="Explain Chart Trend"
                metricLabel={`${period.toUpperCase()} Price & Indicators`}
                prompt={`Explain ${selectedStock.ticker}'s ${period.toUpperCase()} market price trend, SMA positioning, and momentum using the stored indicators and ${rawPrices.length} rendered historical EOD sessions.`}
                contextOverrides={{ metricId: 'chart_trend', analysisPeriod: period }}
                disabled={rawPrices.length === 0}
                compact
              />
              <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                Period: <strong>{period.toUpperCase()}</strong> | Points Rendered: <strong>{rawPrices.length}</strong>
              </div>
            </div>
          </div>

          {isLoading ? (
            <Skeleton height="440px" />
          ) : error ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-negative)' }}>
              <AlertCircle size={28} style={{ margin: '0 auto 10px' }} />
              <div style={{ fontWeight: 600, marginBottom: '6px' }}>Unable to Render Market Chart</div>
              <div style={{ fontSize: '13px', color: 'var(--color-text-secondary)', marginBottom: '14px' }}>{error}</div>
              <button
                type="button"
                onClick={fetchHistoricalPrices}
                className="btn btn-primary"
                style={{ fontSize: '12px' }}
              >
                <RefreshCw size={12} /> Retry Request
              </button>
            </div>
          ) : rawPrices.length > 0 ? (
            <ChartContainer prices={rawPrices} currency={selectedStock.currency || 'INR'} height={440} />
          ) : (
            <div style={{ padding: '50px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              <Calendar size={32} style={{ margin: '0 auto 12px', opacity: 0.5 }} />
              <div style={{ fontWeight: 600, marginBottom: '4px' }}>No OHLCV Records Found</div>
              <p style={{ fontSize: '13px' }}>
                No historical market records are available for the selected period ({period}).
              </p>
            </div>
          )}
        </div>

        {/* Historical OHLCV Data Table Section */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Calendar size={16} color="var(--color-primary)" />
              <span>Daily OHLCV Records ({sortedPrices.length} verified trading sessions)</span>
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                onClick={() => setSortOrder(sortOrder === 'desc' ? 'asc' : 'desc')}
                className="btn btn-secondary"
                style={{ fontSize: '12px', padding: '4px 10px' }}
              >
                <ArrowUpDown size={12} /> Date Order: {sortOrder.toUpperCase()}
              </button>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table className="enterprise-table">
              <thead>
                <tr>
                  <th>Trading Date</th>
                  <th style={{ textAlign: 'right' }}>Open (₹)</th>
                  <th style={{ textAlign: 'right' }}>High (₹)</th>
                  <th style={{ textAlign: 'right' }}>Low (₹)</th>
                  <th style={{ textAlign: 'right' }}>Close (₹)</th>
                  <th style={{ textAlign: 'right' }}>Adj Close (₹)</th>
                  <th style={{ textAlign: 'right' }}>Volume</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {paginatedPrices.map((row) => (
                  <tr key={String(row.date)}>
                    <td style={{ fontWeight: 600 }}>{String(row.date)}</td>
                    <td className="tabular-nums" style={{ textAlign: 'right' }}>
                      {Number(row.open).toFixed(2)}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right', color: 'var(--color-positive)' }}>
                      {Number(row.high).toFixed(2)}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right', color: 'var(--color-negative)' }}>
                      {Number(row.low).toFixed(2)}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>
                      {Number(row.close).toFixed(2)}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right', color: 'var(--color-text-secondary)' }}>
                      {row.adj_close != null ? Number(row.adj_close).toFixed(2) : '—'}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right' }}>
                      {Number(row.volume || 0).toLocaleString('en-IN')}
                    </td>
                    <td>
                      <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                        {row.source || 'yfinance'}
                      </span>
                    </td>
                  </tr>
                ))}
                {paginatedPrices.length === 0 && !isLoading && (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: '24px', color: 'var(--color-text-muted)' }}>
                      No market records found for display.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination controls */}
          {totalPages > 1 && (
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginTop: '16px',
                paddingTop: '12px',
                borderTop: '1px solid var(--color-border-subtle)',
                fontSize: '13px'
              }}
            >
              <span style={{ color: 'var(--color-text-secondary)' }}>
                Page <strong>{currentPage}</strong> of <strong>{totalPages}</strong> ({sortedPrices.length} total entries)
              </span>
              <div style={{ display: 'flex', gap: '6px' }}>
                <button
                  type="button"
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  disabled={currentPage === 1}
                  className="btn btn-secondary"
                  style={{ padding: '4px 10px', fontSize: '12px' }}
                >
                  Previous
                </button>
                <button
                  type="button"
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  disabled={currentPage === totalPages}
                  className="btn btn-secondary"
                  style={{ padding: '4px 10px', fontSize: '12px' }}
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </ErrorBoundary>
  );
}

export default MarketData;
