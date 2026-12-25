import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  History,
  Search,
  Calendar,
  Trash2,
  ExternalLink,
  Filter,
  CheckCircle2,
  AlertCircle,
  Building2
} from 'lucide-react';
import { api } from '../services/api';
import { useStock } from '../context/StockContext';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBoundary } from '../components/common/ErrorBoundary';

export function SearchHistory() {
  const { selectStock } = useStock();
  const navigate = useNavigate();

  const [historyItems, setHistoryItems] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  // Filters & Pagination
  const [companyFilter, setCompanyFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 15;

  const loadHistory = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await api.getSearchHistory({
        limit: pageSize,
        offset: (currentPage - 1) * pageSize,
        company: companyFilter.trim() || null,
        dateFrom: dateFrom || null,
        dateTo: dateTo || null
      });
      setHistoryItems(res.items || []);
      setTotalCount(res.total_count || 0);
    } catch (err) {
      setError(err.message || 'Failed to load search history');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, [currentPage, dateFrom, dateTo]);

  const handleFilterSubmit = (e) => {
    e.preventDefault();
    setCurrentPage(1);
    loadHistory();
  };

  const handleReopen = async (item) => {
    if (item.stock_ticker) {
      await selectStock(item.stock_ticker, item.exchange || 'NSE', null, null, null, 'SEARCH_HISTORY_REOPEN');
      navigate('/app/stock-explorer');
    } else {
      navigate(`/app/stock-explorer?q=${encodeURIComponent(item.search_query)}`);
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.deleteSearchHistory(id);
      loadHistory();
    } catch (e) {
      console.error('Failed to delete history item:', e);
    }
  };

  const totalPages = Math.ceil(totalCount / pageSize) || 1;

  const getStatusBadgeVariant = (status) => {
    switch (status) {
      case 'SELECTED':
        return 'primary';
      case 'FOUND':
        return 'positive';
      case 'NOT_FOUND':
        return 'warning';
      case 'FAILED':
        return 'negative';
      default:
        return 'neutral';
    }
  };

  return (
    <ErrorBoundary fallbackTitle="Search History Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Header */}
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
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Search & Selection History
              </h1>
              <span className="badge badge-neutral">{totalCount} Search Events</span>
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Chronological log of equity queries, result counts, and verified company selections.
            </p>
          </div>
        </div>

      {/* Filter Toolbar */}
      <div className="enterprise-card" style={{ padding: '14px 20px' }}>
        <form onSubmit={handleFilterSubmit} style={{ display: 'flex', gap: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flex: 1, minWidth: '220px' }}>
            <Search size={15} color="var(--color-text-secondary)" />
            <input
              type="text"
              value={companyFilter}
              onChange={(e) => setCompanyFilter(e.target.value)}
              placeholder="Filter by keyword or company name..."
              style={{
                width: '100%',
                padding: '6px 10px',
                fontSize: '12px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)'
              }}
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <Calendar size={14} color="var(--color-text-secondary)" />
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>From:</span>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => { setDateFrom(e.target.value); setCurrentPage(1); }}
              style={{
                padding: '5px 8px',
                fontSize: '12px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)'
              }}
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>To:</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => { setDateTo(e.target.value); setCurrentPage(1); }}
              style={{
                padding: '5px 8px',
                fontSize: '12px',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)'
              }}
            />
          </div>

          <button type="submit" className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '12px' }}>
            <Filter size={13} /> Apply Filter
          </button>
        </form>
      </div>

      {/* History Table */}
      <div className="enterprise-card">
        <div className="card-header">
          <div className="card-title">
            <History size={16} color="var(--color-primary)" />
            <span>Recorded Search Events ({totalCount})</span>
          </div>
        </div>

        {isLoading ? (
          <div style={{ padding: '16px 0' }}>
            <Skeleton height="36px" style={{ marginBottom: '8px' }} />
            <Skeleton height="36px" style={{ marginBottom: '8px' }} />
            <Skeleton height="36px" />
          </div>
        ) : error ? (
          <div style={{ padding: '30px', textAlign: 'center', color: 'var(--color-negative)' }}>
            {error}
          </div>
        ) : historyItems.length > 0 ? (
          <div style={{ overflowX: 'auto' }}>
            <table className="enterprise-table">
              <thead>
                <tr>
                  <th>Search Keyword</th>
                  <th>Identified Security</th>
                  <th>Exchange</th>
                  <th>Results</th>
                  <th>Event Status</th>
                  <th>Search Timestamp</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {historyItems.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong style={{ color: 'var(--color-primary)' }}>"{item.search_query}"</strong>
                    </td>
                    <td>
                      {item.stock_name ? (
                        <div>
                          <div style={{ fontWeight: 600 }}>{item.stock_name}</div>
                          <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                            {item.stock_ticker}
                          </span>
                        </div>
                      ) : (
                        <span style={{ color: 'var(--color-text-muted)' }}>—</span>
                      )}
                    </td>
                    <td>{item.exchange || '—'}</td>
                    <td className="tabular-nums">{item.result_count}</td>
                    <td>
                      <Badge variant={getStatusBadgeVariant(item.status)}>
                        {item.status}
                      </Badge>
                    </td>
                    <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                      {new Date(item.searched_at).toLocaleString('en-IN')}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', gap: '6px' }}>
                        <button
                          onClick={() => handleReopen(item)}
                          className="btn btn-secondary"
                          style={{ padding: '3px 8px', fontSize: '11px' }}
                          title="Reopen in research workspace"
                        >
                          Reopen <ExternalLink size={11} />
                        </button>
                        <button
                          onClick={() => handleDelete(item.id)}
                          className="btn btn-secondary"
                          style={{ padding: '3px 6px', fontSize: '11px', color: 'var(--color-negative)' }}
                          title="Delete history entry"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            icon={History}
            title="No Search History Found"
            description="Searches performed on the Stock Explorer page will be automatically saved here for quick reference."
          />
        )}

        {/* Pagination */}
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
              Page {currentPage} of {totalPages} ({totalCount} total entries)
            </span>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                disabled={currentPage === 1}
                className="btn btn-secondary"
                style={{ padding: '4px 10px', fontSize: '12px' }}
              >
                Previous
              </button>
              <button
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

        {/* Session Note */}
        <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', textAlign: 'right', marginTop: '8px' }}>
          Search history is securely isolated to your current browser session identifier.
        </div>
      </div>
    </ErrorBoundary>
  );
}
