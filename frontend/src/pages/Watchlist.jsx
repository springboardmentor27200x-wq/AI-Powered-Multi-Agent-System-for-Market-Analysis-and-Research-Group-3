import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Bookmark,
  Plus,
  Trash2,
  ArrowRight,
  RefreshCw,
  AlertCircle,
  Search,
  Building2,
  ArrowUpRight,
  ArrowDownRight,
  Clock
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

function freshnessBadgeVariant(status) {
  if (status === 'CURRENT_EOD' || status === 'RECENT_TRADING_DAY') return 'positive';
  if (status === 'DELAYED' || status === 'STALE') return 'warning';
  return 'neutral';
}

function formatFreshnessLabel(status) {
  if (status === 'CURRENT_EOD') return 'Current EOD';
  if (status === 'RECENT_TRADING_DAY') return 'Recent Trading Day';
  if (status === 'DELAYED') return 'Delayed EOD';
  if (status === 'STALE') return 'Stale Data';
  if (status === 'NO_DATA') return 'Not Available';
  return 'Not Available';
}

function formatTimestamp(isoStr) {
  if (!isoStr) return 'Not Available';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return 'Not Available';
  return d.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function Watchlist() {
  const { selectedStock, selectStock } = useStock();
  const navigate = useNavigate();

  const [items, setItems] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const [tickerInput, setTickerInput] = useState('');
  const [exchangeInput, setExchangeInput] = useState('NSE');
  const [isAdding, setIsAdding] = useState(false);
  const [actionMsg, setActionMsg] = useState(null);
  const [removingId, setRemovingId] = useState(null);
  const [openingId, setOpeningId] = useState(null);

  const loadWatchlist = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await api.getWatchlist();
      setItems(Array.isArray(res?.items) ? res.items : []);
    } catch (err) {
      setError(err?.message || 'Unable to load your personal stock watchlist.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWatchlist();
  }, [loadWatchlist]);

  const handleAddTicker = async (e) => {
    e.preventDefault();
    const cleaned = tickerInput.trim().toUpperCase();
    if (!cleaned) return;
    setIsAdding(true);
    setActionMsg(null);
    try {
      const res = await api.addToWatchlist({ ticker: cleaned, exchange: exchangeInput });
      if (res?.item) {
        setItems((prev) => {
          const exists = prev.some((it) => it.stock_id === res.item.stock_id);
          return exists ? prev : [res.item, ...prev];
        });
        setActionMsg({
          type: 'info',
          text: res.already_existed
            ? `${res.item.ticker} (${res.item.exchange}) is already in your watchlist.`
            : `Added ${res.item.company_name} (${res.item.ticker}) to your watchlist.`,
        });
      }
      setTickerInput('');
    } catch (err) {
      setActionMsg({
        type: 'error',
        text: err?.message || 'Failed to validate and add stock to watchlist.',
      });
    } finally {
      setIsAdding(false);
    }
  };

  const handleRemove = async (item) => {
    setRemovingId(item.stock_id);
    setActionMsg(null);
    try {
      await api.removeFromWatchlist(item.stock_id);
      setItems((prev) => prev.filter((it) => it.stock_id !== item.stock_id));
      setActionMsg({
        type: 'info',
        text: `Removed ${item.ticker} (${item.exchange}) from your watchlist.`,
      });
    } catch (err) {
      setActionMsg({
        type: 'error',
        text: err?.message || `Failed to remove ${item.ticker} from watchlist.`,
      });
    } finally {
      setRemovingId(null);
    }
  };

  const handleOpenWorkspace = async (item) => {
    setOpeningId(item.stock_id);
    try {
      const ok = await selectStock(
        item.ticker,
        item.exchange,
        null,
        null,
        null,
        'WATCHLIST'
      );
      if (ok) {
        navigate('/app/overview');
      }
    } finally {
      setOpeningId(null);
    }
  };

  return (
    <ErrorBoundary fallbackTitle="Watchlist Workspace Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Header Card */}
        <div
          className="enterprise-card"
          style={{
            marginBottom: 0,
            borderLeft: '4px solid var(--color-primary)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '16px',
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
              <Bookmark size={18} color="var(--color-primary)" />
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)', margin: 0 }}>
                Personal Stock Watchlist
              </h1>
            </div>
            <p style={{ fontSize: '13px', color: 'var(--color-text-secondary)', margin: 0, maxWidth: '720px' }}>
              Monitor validated NSE and BSE equities with stored end-of-day market snapshots and freshness status. Selecting a company opens its research workspace without triggering automated agent runs.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <button
              type="button"
              onClick={loadWatchlist}
              disabled={isLoading}
              className="btn btn-secondary"
              style={{ fontSize: '12px' }}
            >
              <RefreshCw size={13} className={isLoading ? 'spin-animation' : ''} /> Refresh
            </button>
            <Link to="/app/stock-explorer" className="btn btn-primary" style={{ textDecoration: 'none', fontSize: '12px' }}>
              <Search size={13} /> Stock Explorer
            </Link>
          </div>
        </div>

        {/* Progressive Beginner Guidance */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.watchlist} compact />
          <TopicExplorerStrip topicIds={['freshness_coverage', 'nse_bse']} heading="Watchlist Basics" />
        </div>

        {/* Add Validated NSE/BSE Stock Bar */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Plus size={15} color="var(--color-primary)" />
              <span>Add Security by Validated Ticker</span>
            </div>
            <span style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
              Persisted per account in PostgreSQL
            </span>
          </div>

          <form
            onSubmit={handleAddTicker}
            style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'center' }}
          >
            <input
              type="text"
              value={tickerInput}
              onChange={(e) => setTickerInput(e.target.value)}
              placeholder="Enter NSE/BSE ticker (e.g. RELIANCE, TCS, INFY)..."
              aria-label="Stock ticker to add to watchlist"
              style={{
                flex: '1 1 260px',
                maxWidth: '400px',
                padding: '9px 12px',
                fontSize: '13px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)',
                backgroundColor: '#FFFFFF',
              }}
            />
            <select
              value={exchangeInput}
              onChange={(e) => setExchangeInput(e.target.value)}
              aria-label="Exchange filter"
              style={{
                padding: '9px 12px',
                fontSize: '13px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)',
                backgroundColor: '#FFFFFF',
                color: 'var(--color-text-primary)',
              }}
            >
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
            </select>
            <button
              type="submit"
              disabled={isAdding || !tickerInput.trim()}
              className="btn btn-primary"
              style={{ padding: '9px 16px' }}
            >
              <Plus size={14} /> {isAdding ? 'Adding...' : 'Add to Watchlist'}
            </button>
          </form>

          {actionMsg && (
            <div
              role="status"
              style={{
                marginTop: '12px',
                padding: '9px 12px',
                borderRadius: '4px',
                fontSize: '12.5px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                backgroundColor: actionMsg.type === 'error' ? '#FEF2F2' : '#EFF6FF',
                color: actionMsg.type === 'error' ? 'var(--color-negative)' : '#1E40AF',
                border: `1px solid ${actionMsg.type === 'error' ? '#FECACA' : '#BFDBFE'}`,
              }}
            >
              <AlertCircle size={14} />
              <span>{actionMsg.text}</span>
            </div>
          )}
        </div>

        {/* Watchlist Table / Empty / Error / Loading */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Building2 size={15} color="var(--color-primary)" />
              <span>Tracked Securities ({items.length})</span>
            </div>
            {selectedStock && (
              <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                Active Workspace: <strong>{selectedStock.ticker}</strong>
              </span>
            )}
          </div>

          {error ? (
            <div
              role="alert"
              style={{
                padding: '16px',
                backgroundColor: '#FEF2F2',
                border: '1px solid #FECACA',
                borderRadius: '6px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '12px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--color-negative)', fontSize: '13px' }}>
                <AlertCircle size={16} />
                <span>{error}</span>
              </div>
              <button type="button" onClick={loadWatchlist} className="btn btn-secondary" style={{ fontSize: '12px' }}>
                Retry
              </button>
            </div>
          ) : isLoading ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <Skeleton height="44px" />
              <Skeleton height="44px" />
              <Skeleton height="44px" />
            </div>
          ) : items.length === 0 ? (
            <EmptyState
              icon={Bookmark}
              title="Your watchlist is empty"
              description="Add validated NSE or BSE equities above, or use the Watchlist toggle from Stock Explorer or the active company overview."
              action={
                <Link to="/app/stock-explorer" className="btn btn-primary" style={{ textDecoration: 'none' }}>
                  <Search size={14} /> Explore Covered Companies
                </Link>
              }
            />
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left' }}>Company</th>
                    <th style={{ textAlign: 'left' }}>Exchange / Sector</th>
                    <th style={{ textAlign: 'right' }}>Latest Close (EOD)</th>
                    <th style={{ textAlign: 'right' }}>Daily Change</th>
                    <th style={{ textAlign: 'left' }}>Data Freshness</th>
                    <th style={{ textAlign: 'left' }}>Added</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => {
                    const isActive = selectedStock?.id === item.stock_id;
                    const hasPrice = item.latest_price !== null && item.latest_price !== undefined;
                    const hasChange = item.change !== null && item.change !== undefined;
                    const isUp = hasChange && item.change >= 0;

                    return (
                      <tr
                        key={item.stock_id}
                        style={{
                          backgroundColor: isActive ? '#F8FAFC' : 'transparent',
                        }}
                      >
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                            <strong style={{ fontSize: '13.5px', color: 'var(--color-text-primary)' }}>
                              {item.ticker}
                            </strong>
                            {isActive && <Badge variant="primary">Active</Badge>}
                          </div>
                          <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                            {item.company_name}
                          </div>
                        </td>

                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '2px' }}>
                            <Badge variant={item.exchange === 'NSE' ? 'primary' : 'neutral'}>
                              {item.exchange}
                            </Badge>
                          </div>
                          <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                            {item.sector || 'Sector Not Available'}
                          </div>
                        </td>

                        <td style={{ textAlign: 'right' }}>
                          {hasPrice ? (
                            <>
                              <div className="tabular-nums" style={{ fontSize: '13.5px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                                ₹{Number(item.latest_price).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                              </div>
                              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                                {item.latest_trading_date ? String(item.latest_trading_date) : 'Stored Close'}
                              </div>
                            </>
                          ) : (
                            <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                              Not Available
                            </span>
                          )}
                        </td>

                        <td style={{ textAlign: 'right' }}>
                          {hasChange ? (
                            <span
                              className="tabular-nums"
                              style={{
                                fontSize: '12.5px',
                                fontWeight: 600,
                                color: isUp ? 'var(--color-positive)' : 'var(--color-negative)',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '2px',
                              }}
                            >
                              {isUp ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}
                              {item.change > 0 ? `+${Number(item.change).toFixed(2)}` : Number(item.change).toFixed(2)}
                              {item.change_percent != null ? ` (${Number(item.change_percent).toFixed(2)}%)` : ''}
                            </span>
                          ) : (
                            <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                              Not Available
                            </span>
                          )}
                        </td>

                        <td>
                          <Badge variant={freshnessBadgeVariant(item.freshness_status)}>
                            {formatFreshnessLabel(item.freshness_status)}
                          </Badge>
                          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '3px', maxWidth: '220px' }}>
                            {item.freshness_note || 'Not Available'}
                          </div>
                        </td>

                        <td>
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                            <Clock size={12} />
                            <span>{formatTimestamp(item.created_at)}</span>
                          </div>
                        </td>

                        <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <div style={{ display: 'inline-flex', gap: '6px' }}>
                            <button
                              type="button"
                              onClick={() => handleOpenWorkspace(item)}
                              disabled={openingId === item.stock_id}
                              className="btn btn-primary"
                              style={{ fontSize: '11.5px', padding: '5px 10px' }}
                            >
                              {openingId === item.stock_id ? 'Opening...' : 'Open Workspace'} <ArrowRight size={12} />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRemove(item)}
                              disabled={removingId === item.stock_id}
                              className="btn btn-secondary"
                              title={`Remove ${item.ticker} from watchlist`}
                              aria-label={`Remove ${item.ticker} from watchlist`}
                              style={{ fontSize: '11.5px', padding: '5px 8px', color: 'var(--color-negative)' }}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </ErrorBoundary>
  );
}
