import React, { useState, useEffect } from 'react';
import {
  Database,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  ExternalLink,
  ShieldCheck,
  Server
} from 'lucide-react';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';

export function DataSources() {
  const [sources, setSources] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadSources = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await api.getDataSources();
      setSources(data.sources || []);
    } catch (err) {
      setError(err.message || 'Failed to fetch data sources');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadSources();
  }, []);

  return (
    <ErrorBoundary fallbackTitle="Data Sources & Health Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Header */}
        <div
        className="enterprise-card"
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '16px'
        }}
      >
        <div>
          <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
            Data Pipeline & Source Provenance Monitor
          </h1>
          <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
            Transparent monitoring of external APIs, official feeds, and persistent database ingestion states.
          </p>
        </div>
        <button
          onClick={loadSources}
          disabled={isLoading}
          className="btn btn-secondary"
        >
          <RefreshCw size={13} className={isLoading ? 'spin-animation' : ''} />
          Check Health
        </button>
      </div>

      {/* Sources Grid / Table */}
      <div className="enterprise-card">
        <div className="card-header">
          <div className="card-title">
            <Server size={16} color="var(--color-primary)" />
            <span>Monitored Ingestion Adapters ({sources.length})</span>
          </div>
        </div>

        {isLoading ? (
          <div style={{ padding: '16px 0' }}>
            <Skeleton height="40px" style={{ marginBottom: '8px' }} />
            <Skeleton height="40px" style={{ marginBottom: '8px' }} />
            <Skeleton height="40px" />
          </div>
        ) : error ? (
          <div style={{ padding: '30px', textAlign: 'center', color: 'var(--color-negative)' }}>
            {error}
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="enterprise-table">
              <thead>
                <tr>
                  <th>Adapter / Source</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>Last Successful Retrieval</th>
                  <th style={{ textAlign: 'right' }}>Records Stored</th>
                  <th>Provenance & Compliance Notes</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((src) => (
                  <tr key={src.id}>
                    <td>
                      <strong>{src.name}</strong>
                    </td>
                    <td>
                      <Badge variant="neutral">{src.category}</Badge>
                    </td>
                    <td>
                      <Badge
                        variant={
                          src.status === 'AVAILABLE'
                            ? 'positive'
                            : src.status === 'RESTRICTED'
                            ? 'warning'
                            : src.status === 'STALE'
                            ? 'warning'
                            : 'negative'
                        }
                      >
                        {src.status}
                      </Badge>
                    </td>
                    <td>
                      {src.last_successful_retrieval
                        ? new Date(src.last_successful_retrieval).toLocaleString('en-IN')
                        : 'Pending Ingestion'}
                    </td>
                    <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>
                      {src.record_count.toLocaleString('en-IN')}
                    </td>
                    <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)', maxWidth: '300px' }}>
                      {src.error_message || 'Stored provider metadata recorded cleanly; inspect status for feed permissions'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Legal & Architectural Transparency Card */}
      <div className="enterprise-card">
        <h3 style={{ fontSize: '13px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '8px', textTransform: 'uppercase' }}>
          Data Integrity & Provenance Guarantee
        </h3>
        <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: 1.6 }}>
          Stored records preserve explicit provider provenance (including yfinance, Google News RSS, corporate IR archives,
          or clearly labelled synthetic demonstration fixtures when external feeds are disabled). Records lacking recorded provenance
          explicitly display Source unavailable, and restricted disclosures remain transparently tagged.
        </p>
      </div>
    </div>
    </ErrorBoundary>
  );
}
