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
import { computeHypotheticalDrawdownExample } from '../utils/riskDrawdownIllustration';
import {
  ShieldAlert,
  AlertTriangle,
  Scale,
  Activity,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Info
} from 'lucide-react';

export function RiskAgent() {
  const {
    activeStock,
    resultId,
    data,
    error,
    loading,
    isRerunning,
    runFreshAnalysis,
  } = useAgentSnapshotLoader(api.getRiskAnalysis, 'Failed to execute Risk Analysis');

  if (!resultId && !activeStock) {
    return (
      <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center' }}>
        <ShieldAlert size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px' }} />
        <h3 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
          No Company Selected
        </h3>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px' }}>
          Select an equity from the Stock Explorer or workspace to initiate the Risk Analysis Agent.
        </p>
      </div>
    );
  }

  const quant = data?.quantitative_risk || {};
  const report = data?.risk_report || {};
  const divergences = data?.detected_divergences || [];

  return (
    <ErrorBoundary fallbackTitle="Risk Analysis Agent Notice">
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
              {report.risk_score != null && (
                <span
                  className={`badge ${
                    (report.risk_score || 0) > 60
                      ? 'badge-danger'
                      : (report.risk_score || 0) < 35
                      ? 'badge-success'
                      : 'badge-warning'
                  }`}
                  style={{ fontSize: '12px', fontWeight: 600 }}
                >
                  Composite Risk: {report.risk_score} / 100
                </span>
              )}
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Risk Analysis Agent • Quantitative Drawdowns, 95% Parametric VaR & Cross-Agent Signal Auditing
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
              Executing Cross-Agent Risk Stress Testing...
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Evaluating tail risk drawdowns, 95% Daily VaR, and signal reconciliation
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
              interpretation={report}
              agentTitle="Risk Analysis Agent"
              onRerun={runFreshAnalysis}
              isRerunning={isRerunning}
              isPersisted={data.is_persisted_result}
              persistedAt={data.persisted_at}
            />

            {/* Collapsible Downside Risk Guide & Statistical Orientation */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.risk} compact />
              <TopicExplorerStrip
                topicIds={['risk_classification', 'max_drawdown', 'var_95', 'volatility']}
                heading="Understanding Downside Risk"
              />
            </div>

            {(() => {
              const mddCalc = computeHypotheticalDrawdownExample(quant.max_drawdown_pct, 10000);
              return (
                <details
                  className="enterprise-card"
                  style={{ marginBottom: 0, backgroundColor: '#FAFCFE', borderLeft: '4px solid var(--color-primary)', padding: '9px 14px' }}
                >
                  <summary style={{ cursor: 'pointer', fontSize: '12px', fontWeight: 600, color: '#182B42', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                      <Info size={14} color="var(--color-primary)" />
                      <span>Understanding Risk Before Reading Statistics (Click to Expand Illustration &amp; Caveats)</span>
                    </span>
                    <AskCopilotButton
                      label="Why does this risk matter?"
                      metricLabel="Risk Meaning & Limitations"
                      prompt={`Why do historical volatility, maximum drawdown, and VaR matter when researching ${activeStock?.ticker || 'this company'}?`}
                      contextOverrides={{ metricId: 'risk_score' }}
                      compact
                    />
                  </summary>

                  <p style={{ fontSize: '12.5px', color: 'var(--color-text-primary)', lineHeight: 1.55, margin: '10px 0 12px' }}>
                    Risk describes uncertainty and potential downside. Historical risk measurements help you understand past market behaviour but cannot predict every future loss.{' '}
                    <strong>
                      The {report.risk_level || 'current'} risk rating ({report.risk_score != null ? `${report.risk_score}/100` : 'Not Available'}) is a methodology-based assessment combining volatility, historical drawdown, leverage thresholds, and peer signals—not a probability of losing money.
                    </strong>
                  </p>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))', gap: '10px' }}>
                    <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px', fontSize: '12px', lineHeight: 1.5 }}>
                      <div style={{ fontWeight: 700, color: '#182B42', marginBottom: '3px' }}>Volatility</div>
                      <div style={{ color: '#475569' }}>
                        Historical variability in returns. Wider past daily swings mean higher measured volatility, without predicting direction.
                      </div>
                    </div>

                    <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px', fontSize: '12px', lineHeight: 1.5 }}>
                      <div style={{ fontWeight: 700, color: '#182B42', marginBottom: '3px' }}>Maximum Drawdown (Peak-to-Trough)</div>
                      <div style={{ color: '#475569' }}>
                        Largest historical peak-to-trough decline over the analyzed period.{' '}
                        {mddCalc.valid ? (
                          <span>
                            <strong>Hypothetical illustration only (not actual investment outcome):</strong> Starting from a hypothetical initial investment of ₹{mddCalc.initialFormatted} at the historical peak, a {mddCalc.drawdownPct}% decline represents a historical loss of ₹{mddCalc.lossFormatted}, leaving a remaining value of ₹{mddCalc.remainingFormatted} at the corresponding trough. This does not imply subsequent recovery and is not the maximum possible future loss.
                          </span>
                        ) : (
                          <span>Drawdown percentage is unavailable or non-finite for this window, so no illustrative rupee figure is shown.</span>
                        )}
                      </div>
                    </div>

                    <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px', fontSize: '12px', lineHeight: 1.5 }}>
                      <div style={{ fontWeight: 700, color: '#182B42', marginBottom: '3px' }}>Daily 95% Value at Risk (VaR)</div>
                      <div style={{ color: '#475569' }}>
                        Estimated 1-day loss threshold at the 95% confidence level under historical/parametric returns ({quant.var_method_disclosure || 'see Details below'}). It is <strong>not a guaranteed loss cap</strong>; larger single-day drops can occur.
                      </div>
                    </div>

                    <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px', fontSize: '12px', lineHeight: 1.5 }}>
                      <div style={{ fontWeight: 700, color: '#182B42', marginBottom: '3px' }}>Stress Scenarios</div>
                      <div style={{ color: '#475569' }}>
                        Hypothetical adverse market conditions illustrating potential vulnerabilities—not price forecasts or investment advice.
                      </div>
                    </div>
                  </div>
                </details>
              );
            })()}

            {/* 4. Quantitative Risk Metric Cards Matrix */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <ShieldAlert size={16} color="var(--color-primary)" />
                  <span>Deterministic Risk Metrics</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Risk Contributors"
                    metricLabel="Risk Contributors & Classification"
                    prompt={`Explain why ${activeStock?.ticker || 'this company'} received risk classification ${report.risk_level || 'N/A'} (${report.risk_score ?? 'N/A'}/100) and detail its main score contributors.`}
                    contextOverrides={{ metricId: 'risk_contributors' }}
                    compact
                  />
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Evaluated Across Historical Daily Price Returns
                  </span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', gap: '14px' }}>
                <MetricCard
                  label="Composite Risk Indicator"
                  value={report.risk_score}
                  formatted={report.risk_score != null ? `${report.risk_score} / 100 (${report.risk_level || ''})` : 'INSUFFICIENT_DATA'}
                  formula="Heuristic multi-factor indicator (10-95)"
                  method="Synthesizes adjusted volatility, drawdown, solvency & deterministic peer signals (not a loss probability)"
                  variant={
                    report.risk_score == null
                      ? 'neutral'
                      : report.risk_score >= 60
                      ? 'negative'
                      : report.risk_score < 35
                      ? 'positive'
                      : 'neutral'
                  }
                  copilotMetricId="risk_score"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Composite Risk Score (${report.risk_score ?? 'N/A'}/100, ${report.risk_level || 'N/A'}) and its scoring methodology.`}
                />

                <MetricCard
                  label="Period Annualized Volatility"
                  value={quant.annualized_volatility_pct}
                  formatted={quant.annualized_volatility_pct != null ? `${quant.annualized_volatility_pct}%` : null}
                  formula="StdDev(Period Adj Returns) * sqrt(252)"
                  method={quant.annualized_volatility_label || `Evaluated ${quant.returns_count || 0} adjusted returns (${quant.price_basis || 'ADJUSTED_CLOSE'})`}
                  variant={quant.annualized_volatility_pct != null && quant.annualized_volatility_pct > 30 ? 'negative' : 'neutral'}
                  copilotMetricId="volatility_20d"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s annualized volatility (${quant.annualized_volatility_pct ?? 'N/A'}%) vs 20-day rolling volatility (${quant.volatility_20d_pct ?? 'N/A'}%).`}
                />

                <MetricCard
                  label="20-Day Rolling Volatility"
                  value={quant.volatility_20d_pct}
                  formatted={quant.volatility_20d_pct != null ? `${quant.volatility_20d_pct}%` : null}
                  formula="StdDev(Trailing 20 Adj Returns) * sqrt(252)"
                  method="Short-window annualized volatility (aligned with Technical Agent)"
                  variant={quant.volatility_20d_pct != null && quant.volatility_20d_pct > 30 ? 'negative' : 'neutral'}
                  copilotMetricId="volatility_20d"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s 20-day rolling volatility (${quant.volatility_20d_pct ?? 'N/A'}%).`}
                />

                <MetricCard
                  label="Maximum Drawdown (MDD)"
                  value={quant.max_drawdown_pct}
                  formatted={quant.max_drawdown_pct != null ? `-${quant.max_drawdown_pct}%` : null}
                  formula="(Trough Adj Close - Peak) / Peak"
                  method="Peak-to-trough period retracement"
                  variant="negative"
                  copilotMetricId="max_drawdown"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s maximum historical drawdown (-${quant.max_drawdown_pct ?? 'N/A'}%) over the analyzed period.`}
                />

                <MetricCard
                  label="52-Week High Drawdown"
                  value={quant.current_drawdown_52w_pct}
                  formatted={quant.current_drawdown_52w_pct != null ? `-${quant.current_drawdown_52w_pct}%` : null}
                  formula="Current vs Trailing 252-Session Peak"
                  method={quant.coverage_52w_note || `Trailing ${quant.trailing_52w_sessions || 0} sessions`}
                  variant={quant.current_drawdown_52w_pct != null && quant.current_drawdown_52w_pct > 20 ? 'negative' : 'neutral'}
                  copilotMetricId="max_drawdown"
                  topicId="drawdown_52w"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s current 52-week drawdown (-${quant.current_drawdown_52w_pct ?? 'N/A'}%).`}
                />

                <MetricCard
                  label="Daily 95% VaR (Parametric / Empirical)"
                  value={quant.var_95_daily_pct}
                  formatted={
                    quant.var_95_daily_pct != null
                      ? `${quant.var_95_daily_pct === 0 ? '0.0%' : `-${quant.var_95_daily_pct}%`}${quant.var_95_historical_pct != null ? ` (Hist: -${quant.var_95_historical_pct}%)` : ''}`
                      : null
                  }
                  formula="max(0, -(Mean - 1.645 * StdDev)) | 5th Pct"
                  method={quant.var_method_disclosure || 'Zero-floored 95% daily VaR statistical estimate'}
                  copilotMetricId="var_95_daily"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s 95% Daily Value at Risk and its statistical assumptions.`}
                />
              </div>
            </div>

            {/* 5. Cross-Agent Divergence & Conflicts */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <Scale size={16} color="var(--color-primary)" />
                  <span>Cross-Agent Signal Divergence Audit</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Divergences"
                    metricLabel="Cross-Agent Divergences"
                    prompt={`Explain the cross-agent disagreements or alignment checks detected for ${activeStock?.ticker || 'this company'}.`}
                    contextOverrides={{ metricId: 'cross_agent_divergences' }}
                    compact
                  />
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Automated checks across Fundamental, Technical & Sentiment signals
                  </span>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {divergences.length > 0 ? (
                  divergences.map((div, idx) => (
                    <div
                      key={idx}
                      style={{
                        padding: '12px 16px',
                        borderRadius: '4px',
                        backgroundColor: div.includes('Divergence') ? '#FFFBEB' : '#FAFCFE',
                        border: `1px solid ${div.includes('Divergence') ? '#FDE68A' : 'var(--color-border)'}`,
                        display: 'flex',
                        alignItems: 'center',
                        gap: '12px'
                      }}
                    >
                      {div.includes('Divergence') ? (
                        <AlertTriangle size={16} color="#D97706" style={{ flexShrink: 0 }} />
                      ) : (
                        <CheckCircle2 size={16} color="var(--color-positive)" style={{ flexShrink: 0 }} />
                      )}
                      <span style={{ fontSize: '13px', color: 'var(--color-text-primary)', lineHeight: '1.5' }}>
                        {div}
                      </span>
                    </div>
                  ))
                ) : (
                  <div style={{ fontSize: '13px', color: 'var(--color-text-secondary)', padding: '8px' }}>
                    No conflicting theses detected across active agents.
                  </div>
                )}
              </div>
            </div>

            {/* 6. Hypothetical Scenario Stress Tests */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <Activity size={16} color="var(--color-primary)" />
                  <span>Hypothetical Scenario Stress Simulations</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Scenario Limitations"
                    metricLabel="Stress Scenario Limitations"
                    prompt={`Explain how the hypothetical stress scenarios for ${activeStock?.ticker || 'this company'} relate to historical risk metrics and why they are exploratory simulations rather than predictions.`}
                    contextOverrides={{ metricId: 'stress_scenarios' }}
                    compact
                  />
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Forward-looking vulnerability modeling (not historical guarantees)
                  </span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '14px' }}>
                {(report.scenario_stress_tests || []).map((sc, idx) => (
                  <div
                    key={idx}
                    style={{
                      padding: '14px 16px',
                      backgroundColor: '#F8FAFC',
                      borderRadius: '4px',
                      border: '1px solid var(--color-border)'
                    }}
                  >
                    <div style={{ fontWeight: 600, fontSize: '13px', color: 'var(--color-text-primary)' }}>
                      {sc.scenario}
                    </div>
                    <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '6px', lineHeight: '1.5' }}>
                      {sc.potential_impact}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Risk Methodology Notice */}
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
                <strong>Methodology Distinction:</strong> Volatility, MDD, and Daily VaR are calculated deterministically from verified historical daily returns. Scenario stress tests represent exploratory sensitivity simulations.
              </span>
            </div>
          </>
        ) : null}
      </div>
    </ErrorBoundary>
  );
}

export default RiskAgent;
