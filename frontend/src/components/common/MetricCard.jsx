import React, { useId, useState } from 'react';
import { ChevronDown, ChevronUp, HelpCircle, Sparkles } from 'lucide-react';
import { useCopilotContext } from '../../context/CopilotContext';
import { EDUCATION_TOPICS } from '../../data/financialEducation';

const METRIC_TOPIC_ALIASES = {
  operating_margin: 'operating_margin',
  net_profit_margin: 'net_profit_margin',
  gross_profit_margin: 'gross_margin',
  roe: 'roe',
  roa: 'roa',
  debt_to_equity: 'debt_to_equity',
  current_ratio: 'current_ratio',
  revenue_growth: 'yoy_growth',
  net_income_growth: 'net_income_growth',
  pe_ratio: 'pe_ratio',
  pb_ratio: 'pb_ratio',
  rsi_14: 'rsi',
  macd: 'macd',
  volatility_20d: 'volatility',
  sma_20: 'sma',
  sma_50: 'sma',
  sma_200: 'sma',
  support_50d: 'support_resistance',
  sentiment_score: 'sentiment_score',
  news_sentiment_breakdown: 'news_sentiment_breakdown',
  risk_score: 'risk_classification',
  max_drawdown: 'max_drawdown',
  drawdown_52w: 'drawdown_52w',
  var_95_daily: 'var_95',
};

export function MetricCard({
  label,
  value,
  formatted,
  formula,
  method,
  unavailableReason,
  variant = 'neutral', // neutral, positive, negative, warning
  copilotPrompt = null,
  copilotMetricId = null,
  topicId = null,
  plainSummary = null,
  interpretationNote = null,
  limitations = null,
}) {
  const [showDetails, setShowDetails] = useState(false);
  const detailsId = useId();
  const { openCopilotWithPrompt } = useCopilotContext();

  const isAvailable = formatted !== null && formatted !== undefined && value !== null && value !== undefined;
  const resolvedTopicKey = topicId || (copilotMetricId ? METRIC_TOPIC_ALIASES[copilotMetricId] || copilotMetricId : null);
  const topic = resolvedTopicKey ? EDUCATION_TOPICS[resolvedTopicKey] || null : null;

  const visibleExplanation = plainSummary || topic?.level1PlainEnglish || formula || 'Stored financial measurement.';
  const detailInterpretation = interpretationNote || topic?.level2WhyItMatters || null;
  const detailFormula = formula || topic?.level3Formula || 'N/A';
  const detailLimitations = limitations || topic?.limitations || null;

  return (
    <div
      style={{
        backgroundColor: '#FFFFFF',
        border: '1px solid #DCE3EB',
        borderRadius: '4px',
        padding: '14px 16px',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        position: 'relative',
        minHeight: '118px',
        minWidth: 0,
        overflowWrap: 'anywhere',
        boxShadow: '0 1px 2px rgba(0, 0, 0, 0.03)',
      }}
    >
      {/* Top Level 1 Header & Accessible Actions */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px', gap: '6px', flexWrap: 'wrap' }}>
        <span style={{ fontSize: '12px', fontWeight: 600, color: '#486581', letterSpacing: '0.01em', minWidth: 0 }}>
          {label}
        </span>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', flexShrink: 0 }}>
          {copilotPrompt && (
            <button
              type="button"
              onClick={() =>
                openCopilotWithPrompt({
                  prompt: copilotPrompt,
                  metricLabel: label,
                  contextOverrides: copilotMetricId ? { metricId: copilotMetricId } : {},
                })
              }
              title={`Ask Copilot about ${label}`}
              aria-label={`Ask Copilot about ${label}`}
              style={{
                background: '#F8FAFC',
                border: '1px solid #DCE3EB',
                borderRadius: '3px',
                padding: '1px 5px',
                cursor: 'pointer',
                color: '#285B9E',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '3px',
                fontSize: '10px',
                fontWeight: 600,
              }}
            >
              <Sparkles size={10} />
              <span>Ask</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowDetails((prev) => !prev)}
            aria-expanded={showDetails}
            aria-controls={detailsId}
            aria-label={showDetails ? `Hide details for ${label}` : `Show formula and details for ${label}`}
            style={{
              background: showDetails ? '#EFF6FF' : '#F8FAFC',
              border: '1px solid #DCE3EB',
              borderRadius: '3px',
              padding: '1px 6px',
              cursor: 'pointer',
              color: showDetails ? '#1E467B' : '#486581',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '10px',
              fontWeight: 600,
            }}
          >
            <HelpCircle size={11} />
            <span>Details</span>
            {showDetails ? <ChevronUp size={10} /> : <ChevronDown size={10} />}
          </button>
        </div>
      </div>

      {/* Level 1 Numerical Value (Never display unavailable as 0) */}
      <div style={{ margin: '2px 0 6px' }}>
        {isAvailable ? (
          <div
            className="tabular-nums"
            style={{
              fontSize: '20px',
              fontWeight: 700,
              color: variant === 'positive' ? '#21865B' : variant === 'negative' ? '#C43D3D' : '#172B45',
              letterSpacing: '-0.02em',
            }}
          >
            {formatted}
          </div>
        ) : (
          <div style={{ fontSize: '13px', fontWeight: 600, color: '#829AB1', fontStyle: 'italic' }}>
            Not Available
          </div>
        )}
      </div>

      {/* Level 2 Concise Visible Plain-English Explanation (Never hover-only) */}
      <div
        data-testid="metric-plain-explanation"
        style={{
          fontSize: '11.5px',
          color: '#475569',
          lineHeight: 1.45,
          marginBottom: showDetails ? '8px' : 0,
        }}
      >
        {isAvailable ? (
          visibleExplanation
        ) : (
          <>
            <span>{visibleExplanation}</span>
            <span style={{ display: 'block', color: '#C43D3D', marginTop: '3px', fontSize: '11px' }}>
              {unavailableReason || 'Required reporting items not disclosed'}
            </span>
          </>
        )}
      </div>

      {/* Level 3 Keyboard-Operable Expandable Formula, Context, Method & Limitations */}
      {showDetails && (
        <div
          id={detailsId}
          style={{
            marginTop: '4px',
            padding: '10px',
            backgroundColor: '#F8FAFC',
            border: '1px solid #E2E8F0',
            borderRadius: '4px',
            fontSize: '11px',
            lineHeight: '1.5',
            color: '#334155',
            display: 'flex',
            flexDirection: 'column',
            gap: '5px',
          }}
        >
          {detailInterpretation && (
            <div>
              <strong>Why it matters:</strong> {detailInterpretation}
            </div>
          )}
          <div>
            <strong>Formula:</strong> {detailFormula}
          </div>
          {method && (
            <div>
              <strong>Method / Basis:</strong> {method}
            </div>
          )}
          {detailLimitations && (
            <div style={{ color: '#475569' }}>
              <strong>Limitations:</strong> {detailLimitations}
            </div>
          )}
          {unavailableReason && !isAvailable && (
            <div style={{ color: '#C43D3D' }}>
              <strong>Why unavailable:</strong> {unavailableReason}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default MetricCard;
