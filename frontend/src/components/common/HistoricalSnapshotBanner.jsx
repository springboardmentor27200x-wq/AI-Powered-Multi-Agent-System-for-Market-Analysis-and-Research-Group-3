import React, { useState } from 'react';
import { History, RefreshCw, ChevronDown, ChevronUp, Info } from 'lucide-react';

export function HistoricalSnapshotBanner({
  data,
  resultId,
  onRunFreshAnalysis,
  isRunningFresh = false,
}) {
  const [showMeta, setShowMeta] = useState(false);

  if (!data) return null;

  const isHistorical = Boolean(resultId || data.is_historical_snapshot);
  const contract = data.agent_contract || {};
  const persistedDate = data.persisted_at
    ? new Date(data.persisted_at).toLocaleString('en-IN')
    : 'Original execution date unavailable';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      {isHistorical && (
        <div
          style={{
            padding: '10px 14px',
            backgroundColor: '#F8FAFC',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-xs)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '12px'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <History size={16} color="var(--color-primary)" style={{ flexShrink: 0 }} />
            <div>
              <div style={{ fontSize: '12.5px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Historical Research Snapshot {resultId ? `(Result #${resultId})` : ''}
              </div>
              <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                Original Analysis Date: <strong>{persistedDate}</strong>
                {data.analysis_period ? ` • Period: ${String(data.analysis_period).toUpperCase()}` : ''}
                {data.methodology_version ? ` • Methodology: ${data.methodology_version}` : ' • Methodology: Legacy Pre-Versioned Snapshot'}
              </div>
            </div>
          </div>

          {onRunFreshAnalysis && (
            <button
              type="button"
              onClick={onRunFreshAnalysis}
              disabled={isRunningFresh}
              className="btn btn-primary"
              style={{ fontSize: '12px', padding: '6px 12px' }}
            >
              <RefreshCw size={12} className={isRunningFresh ? 'spin-animation' : ''} />
              <span>Run Fresh Analysis</span>
            </button>
          )}
        </div>
      )}

      {/* Expandable Technical Execution Metadata */}
      <div
        style={{
          backgroundColor: '#F8FAFC',
          border: '1px solid var(--color-border-subtle)',
          borderRadius: 'var(--radius-xs)',
          padding: '8px 14px',
          fontSize: '12px'
        }}
      >
        <button
          type="button"
          onClick={() => setShowMeta(!showMeta)}
          style={{
            width: '100%',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            background: 'none',
            border: 'none',
            padding: 0,
            cursor: 'pointer',
            color: 'var(--color-text-secondary)',
            fontWeight: 600,
            fontSize: '12px'
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
            <Info size={13} color="var(--color-primary)" />
            Analysis Details & Snapshot Metadata
          </span>
          {showMeta ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>

        {showMeta && (
          <div
            style={{
              marginTop: '8px',
              paddingTop: '8px',
              borderTop: '1px solid var(--color-border-subtle)',
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: '8px',
              fontSize: '11.5px',
              color: 'var(--color-text-secondary)'
            }}
          >
            <div>
              <strong>Execution Mode:</strong>{' '}
              {isHistorical ? 'Immutable Historical Snapshot' : data.is_persisted_result ? 'Freshness-Validated Cache' : 'Live Computed Execution'}
            </div>
            <div>
              <strong>Analysis Period:</strong>{' '}
              {data.analysis_period || contract.analysis_period || 'N/A'}
            </div>
            <div>
              <strong>Methodology Version:</strong>{' '}
              <code>{data.methodology_version || contract.methodology_version || 'Legacy / Unversioned'}</code>
            </div>
            <div>
              <strong>Input Snapshot ID:</strong>{' '}
              <code>{data.input_version ? `${String(data.input_version).slice(0, 12)}...` : 'Legacy / Unrecorded'}</code>
            </div>
            <div>
              <strong>Contract Status:</strong>{' '}
              {contract.execution_status || (data.is_historical_snapshot ? 'HISTORICAL' : 'COMPLETED')}
            </div>
            <div>
              <strong>Saved Timestamp:</strong>{' '}
              {persistedDate}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default HistoricalSnapshotBanner;
