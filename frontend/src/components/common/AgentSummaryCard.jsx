import React from 'react';
import {
  CheckCircle2,
  AlertCircle,
  Clock,
  AlertTriangle,
  RotateCw
} from 'lucide-react';

export function AgentSummaryCard({
  interpretation = {},
  onRerun = null,
  isRerunning = false,
  isPersisted = false,
  persistedAt = null
}) {
  const isAi = interpretation.ai_available === true;
  const isFallback = interpretation.analysis_mode === 'DETERMINISTIC_FALLBACK';

  const rawDate = interpretation.generated_at || persistedAt;
  const formattedDate = rawDate
    ? new Date(rawDate).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
    : 'Recent';

  return (
    <div
      className="enterprise-card"
      style={{
        backgroundColor: '#FFFFFF',
        border: '1px solid var(--color-border)',
        borderRadius: 'var(--radius-sm)',
        padding: '22px'
      }}
    >
      {/* Header with User-Friendly Labels */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          borderBottom: '1px solid var(--color-border-subtle)',
          paddingBottom: '14px',
          marginBottom: '16px'
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <span
            style={{
              fontSize: '15px',
              fontWeight: 700,
              color: 'var(--color-text-primary)',
              letterSpacing: '-0.01em'
            }}
          >
            {isAi ? 'AI Research Summary' : 'Deterministic Analysis'}
          </span>

          {isAi && (
            <span className="badge badge-primary" style={{ fontSize: '11px' }}>
              Gemini AI{interpretation.model_name && interpretation.model_name !== 'None' ? ` • ${interpretation.model_name}` : ''}
            </span>
          )}

          {isPersisted && (
            <span
              style={{
                fontSize: '12px',
                color: 'var(--color-text-secondary)',
                backgroundColor: '#F1F5F9',
                padding: '3px 8px',
                borderRadius: '4px',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '4px'
              }}
            >
              <Clock size={11} /> Saved analysis • Last analyzed: {formattedDate}
            </span>
          )}

          {interpretation.overall_fundamental_verdict && (
            <span
              className={`badge ${
                interpretation.overall_fundamental_verdict === 'STRONG'
                  ? 'badge-success'
                  : interpretation.overall_fundamental_verdict === 'INSUFFICIENT_DATA'
                  ? 'badge-neutral'
                  : 'badge-warning'
              }`}
            >
              {interpretation.overall_fundamental_verdict} FUNDAMENTALS
            </span>
          )}

          {interpretation.overall_technical_bias && (
            <span
              className={`badge ${
                interpretation.overall_technical_bias === 'BULLISH'
                  ? 'badge-success'
                  : interpretation.overall_technical_bias === 'BEARISH'
                  ? 'badge-danger'
                  : 'badge-neutral'
              }`}
            >
              {interpretation.overall_technical_bias} BIAS
            </span>
          )}

          {interpretation.overall_sentiment && (
            <span
              className={`badge ${
                interpretation.overall_sentiment === 'BULLISH'
                  ? 'badge-success'
                  : interpretation.overall_sentiment === 'BEARISH'
                  ? 'badge-danger'
                  : 'badge-neutral'
              }`}
            >
              {interpretation.overall_sentiment} SENTIMENT
            </span>
          )}

          {interpretation.risk_level && (
            <span
              className={`badge ${
                interpretation.risk_level === 'LOW'
                  ? 'badge-success'
                  : interpretation.risk_level === 'HIGH'
                  ? 'badge-danger'
                  : 'badge-warning'
              }`}
            >
              {interpretation.risk_level} RISK
            </span>
          )}
        </div>

        {onRerun && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onRerun}
            disabled={isRerunning}
            style={{ fontSize: '12px', padding: '5px 12px', display: 'flex', alignItems: 'center', gap: '6px' }}
          >
            <RotateCw size={12} className={isRerunning ? 'spin-animation' : ''} />
            <span>{isRerunning ? 'Updating...' : 'Update Analysis'}</span>
          </button>
        )}
      </div>

      {/* Preserve transparent warning if AI synthesis is unavailable */}
      {isFallback && (
        <div
          style={{
            padding: '10px 14px',
            backgroundColor: '#FFFBEB',
            border: '1px solid #FDE68A',
            borderRadius: '4px',
            marginBottom: '16px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            fontSize: '12px',
            color: '#92400E'
          }}
        >
          <AlertTriangle size={15} color="#D97706" style={{ flexShrink: 0 }} />
          <span>
            <strong>Deterministic Analysis:</strong> Narrative synthesis generated via rule-based logic because live AI interpretation is temporarily unavailable. Quantitative ratios and technical metrics remain exact.
          </span>
        </div>
      )}

      {/* Concise Research Summary */}
      <div style={{ marginBottom: '20px' }}>
        <p style={{ fontSize: '14px', lineHeight: '1.65', color: '#182B42', margin: 0, fontWeight: 450 }}>
          {interpretation.summary || 'Analytical research synthesis currently compiling from verified records.'}
        </p>
      </div>

      {/* Evidence-Based Key Findings */}
      {interpretation.key_findings && interpretation.key_findings.length > 0 && (
        <div
          style={{
            marginBottom: '20px',
            backgroundColor: '#F8FAFC',
            padding: '14px 18px',
            borderRadius: '4px',
            border: '1px solid var(--color-border-subtle)'
          }}
        >
          <div
            style={{
              fontSize: '12px',
              fontWeight: 700,
              color: 'var(--color-text-secondary)',
              textTransform: 'uppercase',
              letterSpacing: '0.03em',
              marginBottom: '10px'
            }}
          >
            Key Findings
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {interpretation.key_findings.map((finding, idx) => (
              <div
                key={idx}
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '10px',
                  fontSize: '13px',
                  color: 'var(--color-text-primary)',
                  lineHeight: '1.5'
                }}
              >
                <CheckCircle2 size={15} color="var(--color-positive)" style={{ marginTop: '2px', flexShrink: 0 }} />
                <span>{finding}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Positive Factors vs Concerns Grid */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))',
          gap: '14px',
          marginBottom: '16px'
        }}
      >
        <div
          style={{
            padding: '14px',
            backgroundColor: '#FAFCFE',
            border: '1px solid var(--color-border-subtle)',
            borderRadius: '4px'
          }}
        >
          <div
            style={{
              fontSize: '12px',
              fontWeight: 700,
              color: 'var(--color-positive)',
              textTransform: 'uppercase',
              marginBottom: '8px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            <CheckCircle2 size={14} /> Positive Factors
          </div>
          <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#243B53', lineHeight: '1.6' }}>
            {(interpretation.positive_factors || []).length > 0 ? (
              interpretation.positive_factors.map((pos, idx) => (
                <li key={idx} style={{ marginBottom: '4px' }}>{pos}</li>
              ))
            ) : (
              <li style={{ color: 'var(--color-text-muted)' }}>Established market position and operating history.</li>
            )}
          </ul>
        </div>

        <div
          style={{
            padding: '14px',
            backgroundColor: '#FFFDFD',
            border: '1px solid #F5E0E0',
            borderRadius: '4px'
          }}
        >
          <div
            style={{
              fontSize: '12px',
              fontWeight: 700,
              color: 'var(--color-negative)',
              textTransform: 'uppercase',
              marginBottom: '8px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            <AlertCircle size={14} /> Concerns & Headwinds
          </div>
          <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '12px', color: '#243B53', lineHeight: '1.6' }}>
            {(interpretation.concerns || []).length > 0 ? (
              interpretation.concerns.map((con, idx) => (
                <li key={idx} style={{ marginBottom: '4px' }}>{con}</li>
              ))
            ) : (
              <li style={{ color: 'var(--color-text-muted)' }}>Subject to broader market and macroeconomic sensitivity.</li>
            )}
          </ul>
        </div>
      </div>

      {/* Sources & Limitations */}
      {(interpretation.source_references?.length > 0 || interpretation.sources?.length > 0 || interpretation.limitations?.length > 0) && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))',
            gap: '12px',
            padding: '12px 14px',
            backgroundColor: '#F8FAFC',
            borderRadius: '4px',
            border: '1px solid var(--color-border-subtle)',
            fontSize: '12px',
            color: 'var(--color-text-secondary)',
            overflowWrap: 'anywhere'
          }}
        >
          {(interpretation.source_references?.length > 0 || interpretation.sources?.length > 0) && (
            <div>
              <strong style={{ color: 'var(--color-text-primary)' }}>Sources Referenced:</strong>{' '}
              {(interpretation.source_references || interpretation.sources).join(' • ')}
            </div>
          )}
          {interpretation.limitations?.length > 0 && (
            <div>
              <strong style={{ color: 'var(--color-text-primary)' }}>Analytical Limitations:</strong>{' '}
              {interpretation.limitations.join(' • ')}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default AgentSummaryCard;
