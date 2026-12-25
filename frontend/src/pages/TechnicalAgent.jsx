import React from 'react';
import { api } from '../services/api';
import { useAgentSnapshotLoader } from '../hooks/useAgentSnapshotLoader';
import { AgentSummaryCard } from '../components/common/AgentSummaryCard';
import { HistoricalSnapshotBanner } from '../components/common/HistoricalSnapshotBanner';
import { MetricCard } from '../components/common/MetricCard';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';
import {
  Activity,
  Sliders,
  AlertCircle,
  RefreshCw,
  Info,
  TrendingUp,
  Compass
} from 'lucide-react';

export function TechnicalAgent() {
  const {
    activeStock,
    resultId,
    data,
    error,
    loading,
    isRerunning,
    runFreshAnalysis,
  } = useAgentSnapshotLoader(api.getTechnicalAnalysis, 'Failed to execute Technical Analysis');

  if (!resultId && !activeStock) {
    return (
      <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center' }}>
        <Activity size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px' }} />
        <h3 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
          No Company Selected
        </h3>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px' }}>
          Select an equity from the Stock Explorer or workspace to initiate the Technical Analysis Agent.
        </p>
      </div>
    );
  }

  const indicators = data?.latest_indicators || {};
  const conditions = data?.conditions || {};
  const interp = data?.interpretation || {};

  return (
    <ErrorBoundary fallbackTitle="Technical Agent Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* 1 & 2. Company Title & Agent Status Bar */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '12px',
            marginBottom: 0
          }}
        >
          <div style={{ minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                {activeStock?.name || 'Historical Snapshot'}
              </h1>
              {activeStock?.ticker && (
                <span className="badge badge-primary">
                  {activeStock.exchange}: {activeStock.ticker}
                </span>
              )}
              {indicators.close != null && (
                <span className="tabular-nums" style={{ fontSize: '15px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                  Verified Close: ₹{Number(indicators.close).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
              )}
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Technical Analysis Agent • Moving Average Alignment, Wilder's RSI 14, MACD Vectors & Volatility
            </p>
          </div>

          <button
            type="button"
            onClick={runFreshAnalysis}
            disabled={isRerunning || loading || !activeStock?.id}
            className="btn btn-secondary"
            style={{ fontSize: '12px' }}
          >
            <RefreshCw size={12} className={isRerunning ? 'spin-animation' : ''} />
            <span>{isRerunning ? 'Updating...' : resultId ? 'Run Fresh Analysis' : 'Update Analysis'}</span>
          </button>
        </div>

        {error && (
          <div
            style={{
              padding: '12px 16px',
              backgroundColor: 'var(--color-negative-bg)',
              border: '1px solid var(--color-negative-subtle)',
              borderRadius: 'var(--radius-xs)',
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              color: 'var(--color-negative)',
              fontSize: '13px'
            }}
          >
            <AlertCircle size={16} />
            <span>Notice: {error}</span>
          </div>
        )}

        {loading ? (
          <div className="enterprise-card" style={{ padding: '50px', textAlign: 'center', marginBottom: 0 }}>
            <div className="spin-animation" style={{ display: 'inline-block', marginBottom: '12px' }}>
              <RefreshCw size={28} color="var(--color-primary)" />
            </div>
            <div style={{ fontSize: '15px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
              Computing Quantitative Technical Indicators...
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Calculating Wilder's RSI, moving average convergences, and rolling volatility
            </div>
          </div>
        ) : data ? (
          <>
            <HistoricalSnapshotBanner
              data={data}
              resultId={resultId}
              onRunFreshAnalysis={runFreshAnalysis}
              isRunningFresh={isRerunning}
            />

            {/* 3. AI Research Summary (Prominently placed directly below company header) */}
            <AgentSummaryCard
              interpretation={interp}
              agentTitle="Technical Analysis Agent"
              onRerun={runFreshAnalysis}
              isRerunning={isRerunning}
              isPersisted={data.is_persisted_result}
              persistedAt={data.persisted_at}
            />

            {/* Beginner Technical Indicator Guide */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.technical} compact />
              <TopicExplorerStrip
                topicIds={['rsi', 'macd', 'sma', 'ema', 'support_resistance', 'volatility']}
                heading="Technical Indicators Explained"
              />
            </div>

            {/* 4. Indicator Metric Cards Matrix */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
                <div className="card-title">
                  <Sliders size={16} color="var(--color-primary)" />
                  <span>Verified Quantitative Indicator Matrix</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Technical Classification"
                    metricLabel="Technical Bias & Signals"
                    prompt={`Explain why ${activeStock?.ticker || 'this company'} has technical classification ${data.trend_signal || data.bias || 'N/A'} across ${data.records_analyzed || 0} sessions and summarize moving-average & momentum alignment.`}
                    contextOverrides={{ metricId: 'technical_bias' }}
                    compact
                  />
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Evaluated Across {data.records_analyzed || 0} Trading Sessions ({indicators.price_basis || 'ADJUSTED_CLOSE'})
                  </span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', gap: '14px' }}>
                <MetricCard
                  label="Verified Market Quote"
                  value={indicators.raw_close ?? indicators.close}
                  formatted={indicators.close != null ? `₹${Number(indicators.close).toFixed(2)}` : null}
                  formula="Closing Price (NSE)"
                  copilotMetricId="close_price"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s latest EOD close (₹${indicators.close ?? 'N/A'}) relative to its 20/50/200 moving averages.`}
                  method={
                    indicators.adjusted_close != null
                      ? `Indicator Adjusted Basis: ₹${Number(indicators.adjusted_close).toFixed(2)} (${indicators.price_basis || 'ADJUSTED_CLOSE'})`
                      : 'Latest end-of-day market settlement'
                  }
                />

                <MetricCard
                  label="RSI (14, Wilder's)"
                  value={indicators.rsi_14}
                  formatted={indicators.rsi_14 != null ? `${indicators.rsi_14}` : null}
                  formula="J. Welles Wilder 14-period smoothing"
                  method={`Status: ${conditions.rsi_state || 'Neutral'}`}
                  variant={
                    indicators.rsi_14 == null
                      ? 'neutral'
                      : indicators.rsi_14 > 70
                      ? 'negative'
                      : indicators.rsi_14 < 30
                      ? 'positive'
                      : 'neutral'
                  }
                  copilotMetricId="rsi_14"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s RSI(14) reading (${indicators.rsi_14 ?? 'N/A'}) and momentum classification (${data.trend_signal || data.bias || 'N/A'}).`}
                />

                <MetricCard
                  label="MACD Histogram"
                  value={indicators.macd_hist}
                  formatted={indicators.macd_hist != null ? `${indicators.macd_hist}` : null}
                  formula="MACD Line (12-26) - Signal Line (9)"
                  method={`Momentum: ${conditions.macd_state || 'Neutral'}`}
                  variant={
                    indicators.macd_hist == null
                      ? 'neutral'
                      : indicators.macd_hist > 0
                      ? 'positive'
                      : indicators.macd_hist < 0
                      ? 'negative'
                      : 'neutral'
                  }
                  copilotMetricId="macd"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s MACD histogram (${indicators.macd_hist ?? 'N/A'}, state: ${conditions.macd_state || 'Neutral'}).`}
                />

                <MetricCard
                  label="20-Day Rolling Volatility"
                  value={indicators.volatility_20d}
                  formatted={indicators.volatility_20d != null ? `${indicators.volatility_20d}%` : null}
                  formula="StdDev(20 Daily Adj Returns) * sqrt(252)"
                  method="Annualized rolling 20-return standard deviation"
                  copilotMetricId="volatility_20d"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s 20-day annualized volatility (${indicators.volatility_20d ?? 'N/A'}%).`}
                />

                <MetricCard
                  label="SMA 20 (Short-Term)"
                  value={indicators.sma_20}
                  formatted={indicators.sma_20 != null ? `₹${indicators.sma_20}` : null}
                  formula="20-Day Adjusted SMA"
                  method={indicators.sma_20 != null ? `Adjusted close is ${conditions.price_above_sma20 ? 'above' : 'below'} 20-day SMA` : 'Requires >= 20 sessions'}
                  copilotMetricId="sma_20"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s SMA(20), SMA(50), and SMA(200) alignment relative to close.`}
                />

                <MetricCard
                  label="SMA 50 (Medium-Term)"
                  value={indicators.sma_50}
                  formatted={indicators.sma_50 != null ? `₹${indicators.sma_50}` : null}
                  formula="50-Day Adjusted SMA"
                  method={
                    indicators.sma_50 != null
                      ? `Adjusted close is ${conditions.price_above_sma50 ? 'above' : 'below'} 50-day SMA${conditions.golden_cross ? ' • Golden Cross' : conditions.death_cross ? ' • Death Cross' : ''}`
                      : 'Requires >= 50 sessions'
                  }
                  variant={conditions.price_above_sma50 ? 'positive' : 'neutral'}
                  copilotMetricId="sma_50"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s SMA(50) (${indicators.sma_50 ?? 'N/A'}) and crossover status.`}
                />

                <MetricCard
                  label="SMA 200 (Long-Term)"
                  value={indicators.sma_200}
                  formatted={indicators.sma_200 != null ? `₹${indicators.sma_200}` : null}
                  formula="200-Day Adjusted SMA"
                  method={
                    indicators.sma_200 != null
                      ? `Adjusted close is ${conditions.price_above_sma200 ? 'above' : 'below'} 200-day SMA (${conditions.sma_alignment || ''})`
                      : 'Requires >= 200 sessions'
                  }
                  variant={conditions.price_above_sma200 ? 'positive' : 'neutral'}
                  copilotMetricId="sma_200"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s long-term SMA(200) (${indicators.sma_200 ?? 'N/A'}) trend structure.`}
                />

                <MetricCard
                  label="50-Day Range (Support — Resistance)"
                  value={indicators.support_50d}
                  formatted={
                    indicators.support_50d != null && indicators.resistance_50d != null
                      ? `₹${indicators.support_50d} — ₹${indicators.resistance_50d}`
                      : null
                  }
                  formula="50-Day Adjusted Intraday Low to High"
                  copilotMetricId="support_50d"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s 50-day support (${indicators.support_50d ?? 'N/A'}) and resistance (${indicators.resistance_50d ?? 'N/A'}) levels.`}
                  method={
                    indicators.pivot_point != null
                      ? `Pivot: ₹${indicators.pivot_point} (S1: ₹${indicators.pivot_s1}, R1: ₹${indicators.pivot_r1})`
                      : 'Support zone to resistance zone bounds'
                  }
                />
              </div>
            </div>

            {/* 5. Qualitative Structure Breakdown */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '14px' }}>
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Trend & Moving Average Alignment
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.trend_summary || 'Moving average trajectory and trend direction evaluated across historical sessions.'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Momentum & Oscillators
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.momentum_assessment || 'RSI and MACD velocity evaluated relative to historical oscillation bands.'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Support & Resistance Structure
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.support_resistance_zones || 'Price support and resistance levels mapped from rolling 50-day extrema.'}
                </div>
              </div>
            </div>

            {/* Methodology Notice */}
            <div
              style={{
                padding: '10px 14px',
                backgroundColor: '#F8FAFC',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)',
                fontSize: '12px',
                color: 'var(--color-text-secondary)',
                display: 'flex',
                alignItems: 'center',
                gap: '8px'
              }}
            >
              <Info size={14} color="var(--color-primary)" style={{ flexShrink: 0 }} />
              <span>
                <strong>Methodology Disclaimer:</strong> Technical indicators reflect mathematical aggregations of historical price movements. They do not constitute guaranteed price forecasts or financial advisory solicitations.
              </span>
            </div>
          </>
        ) : null}
      </div>
    </ErrorBoundary>
  );
}

export default TechnicalAgent;
