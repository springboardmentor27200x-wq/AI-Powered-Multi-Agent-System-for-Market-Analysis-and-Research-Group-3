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
  PieChart,
  FileSpreadsheet,
  AlertCircle,
  Database,
  Calendar,
  Building2,
  RefreshCw,
  Info
} from 'lucide-react';

export function FundamentalAgent() {
  const {
    activeStock,
    resultId,
    data,
    error,
    loading,
    isRerunning,
    runFreshAnalysis,
  } = useAgentSnapshotLoader(api.getFundamentalAnalysis, 'Failed to execute Fundamental Analysis');

  if (!resultId && !activeStock) {
    return (
      <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center' }}>
        <PieChart size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px' }} />
        <h3 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
          No Company Selected
        </h3>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px' }}>
          Select an equity from the Stock Explorer or workspace to initiate the Fundamental Analysis Agent.
        </p>
      </div>
    );
  }

  const ratios = data?.computed_ratios || {};
  const interp = data?.interpretation || {};
  const details = data?.calculation_details || {};

  return (
    <ErrorBoundary fallbackTitle="Fundamental Agent Notice">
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
              {data?.reporting_period && (
                <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                  <Calendar size={13} /> Fiscal Period: {data.reporting_period}
                </span>
              )}
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Fundamental Research Agent • Operating Margins, Return on Equity, Solvency & Capital Allocation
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
              Analyzing Verified Financial Statements...
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Computing margins, balance sheet leverage, and return metrics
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
              agentTitle="Fundamental Analysis Agent"
              onRerun={runFreshAnalysis}
              isRerunning={isRerunning}
              isPersisted={data.is_persisted_result}
              persistedAt={data.persisted_at}
            />

            {/* Beginner Fundamental Guide */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.fundamental} compact />
              <TopicExplorerStrip
                topicIds={['roe', 'roa', 'net_profit_margin', 'operating_margin', 'debt_to_equity', 'current_ratio', 'pe_ratio', 'pb_ratio']}
                heading="Learn Fundamental Ratios"
              />
            </div>

            {/* 4. Financial Ratio Matrix */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <FileSpreadsheet size={16} color="var(--color-primary)" />
                  <span>Verified Financial Ratio Matrix</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Verdict & Missing Metrics"
                    metricLabel="Fundamental Verdict & Coverage"
                    prompt={`Explain ${activeStock?.ticker || 'this company'}'s fundamental score (${data.score_100 ?? 'N/A'}/100, verdict: ${data.verdict || interp?.overall_fundamental_verdict || 'N/A'}) and clarify any missing or provisional metrics.`}
                    contextOverrides={{ metricId: 'fundamental_verdict' }}
                    compact
                  />
                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', textAlign: 'right' }}>
                    <div>
                      {details.reporting_basis ? `${details.reporting_basis.toUpperCase()} • ` : ''}
                      {details.reporting_periods_by_metric?.profitability || details.income_period_label || `${details.periods_used || 0} FY Periods Analyzed`}
                      {details.balance_sheet_period_end ? ` • BS: ${details.balance_sheet_period_end}` : ''}
                    </div>
                    {details.reporting_periods_by_metric && (
                      <div style={{ marginTop: '2px', fontSize: '10.5px' }}>
                        Growth: {details.reporting_periods_by_metric.annual_growth} • P/E: {details.reporting_periods_by_metric.pe_valuation} • P/B: {details.reporting_periods_by_metric.pb_valuation}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', gap: '14px' }}>
                <MetricCard
                  label="Operating Margin"
                  value={ratios.operating_margin?.value}
                  formatted={ratios.operating_margin?.formatted}
                  formula={ratios.operating_margin?.formula}
                  method={ratios.operating_margin?.method}
                  unavailableReason={ratios.operating_margin?.unavailable_reason}
                  variant={ratios.operating_margin?.value == null ? 'neutral' : ratios.operating_margin.value >= 10 ? 'positive' : ratios.operating_margin.value < 0 ? 'negative' : 'neutral'}
                  copilotMetricId="operating_margin"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Operating Margin (${ratios.operating_margin?.formatted || 'Not Available'}) and its underlying reporting period.`}
                />

                <MetricCard
                  label="Net Profit Margin"
                  value={ratios.net_margin?.value}
                  formatted={ratios.net_margin?.formatted}
                  formula={ratios.net_margin?.formula}
                  method={ratios.net_margin?.method}
                  unavailableReason={ratios.net_margin?.unavailable_reason}
                  variant={ratios.net_margin?.value == null ? 'neutral' : ratios.net_margin.value >= 7 ? 'positive' : ratios.net_margin.value < 0 ? 'negative' : 'neutral'}
                  copilotMetricId="net_profit_margin"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Net Profit Margin (${ratios.net_margin?.formatted || 'Not Available'}) and profitability context.`}
                />

                <MetricCard
                  label="Gross Margin"
                  value={ratios.gross_margin?.value}
                  formatted={ratios.gross_margin?.formatted}
                  formula={ratios.gross_margin?.formula}
                  method={ratios.gross_margin?.method}
                  unavailableReason={ratios.gross_margin?.unavailable_reason}
                  copilotMetricId="gross_profit_margin"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Gross Margin (${ratios.gross_margin?.formatted || 'Not Available'}) and why it is shown or unavailable.`}
                />

                <MetricCard
                  label="Return on Equity (ROE)"
                  value={ratios.roe?.value}
                  formatted={ratios.roe?.formatted}
                  formula={ratios.roe?.formula}
                  method={ratios.roe?.method}
                  unavailableReason={ratios.roe?.unavailable_reason}
                  variant={ratios.roe?.value == null ? 'neutral' : ratios.roe.value >= 12 ? 'positive' : ratios.roe.value < 0 ? 'negative' : 'neutral'}
                  copilotMetricId="roe"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s ROE (${ratios.roe?.formatted || 'Not Available'}) including accounting scope compatibility.`}
                />

                <MetricCard
                  label="Return on Assets (ROA)"
                  value={ratios.roa?.value}
                  formatted={ratios.roa?.formatted}
                  formula={ratios.roa?.formula}
                  method={
                    ratios.roa?.is_provisional && ratios.roa?.provisional_value != null
                      ? `Provisional Non-Scoring Ref: ${ratios.roa.provisional_value}% (${ratios.roa?.period_end || 'latest BS'})`
                      : ratios.roa?.method
                  }
                  unavailableReason={ratios.roa?.unavailable_reason}
                  copilotMetricId="roa"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s ROA (${ratios.roa?.formatted || 'Not Available'}) and any provisional/scope disclosures.`}
                />

                <MetricCard
                  label="Debt-to-Equity"
                  value={ratios.debt_to_equity?.value}
                  formatted={ratios.debt_to_equity?.formatted}
                  formula={ratios.debt_to_equity?.formula}
                  method={ratios.debt_to_equity?.method}
                  unavailableReason={ratios.debt_to_equity?.unavailable_reason}
                  variant={
                    ratios.debt_to_equity?.value == null
                      ? 'neutral'
                      : ratios.debt_to_equity.value <= 0.6
                      ? 'positive'
                      : ratios.debt_to_equity.value > 1.2
                      ? 'negative'
                      : 'neutral'
                  }
                  copilotMetricId="debt_to_equity"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Debt-to-Equity ratio (${ratios.debt_to_equity?.formatted || 'Not Available'}) and capital leverage implications.`}
                />

                <MetricCard
                  label="Current Ratio"
                  value={ratios.current_ratio?.value}
                  formatted={ratios.current_ratio?.formatted}
                  formula={ratios.current_ratio?.formula}
                  method={ratios.current_ratio?.method}
                  unavailableReason={ratios.current_ratio?.unavailable_reason}
                  variant={ratios.current_ratio?.value == null ? 'neutral' : ratios.current_ratio.value >= 1.1 ? 'positive' : ratios.current_ratio.value < 1.0 ? 'negative' : 'neutral'}
                  copilotMetricId="current_ratio"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Current Ratio (${ratios.current_ratio?.formatted || 'Not Available'}) and short-term liquidity coverage.`}
                />

                <MetricCard
                  label="Revenue Growth (YoY)"
                  value={ratios.revenue_growth_yoy?.value}
                  formatted={ratios.revenue_growth_yoy?.formatted}
                  formula={ratios.revenue_growth_yoy?.formula}
                  method={ratios.revenue_growth_yoy?.method}
                  unavailableReason={ratios.revenue_growth_yoy?.unavailable_reason}
                  variant={ratios.revenue_growth_yoy?.value == null ? 'neutral' : ratios.revenue_growth_yoy.value >= 0 ? 'positive' : 'negative'}
                  copilotMetricId="revenue_growth"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s YoY Revenue Growth (${ratios.revenue_growth_yoy?.formatted || 'Not Available'}) and comparable periods used.`}
                />

                <MetricCard
                  label="Net Income Growth (YoY)"
                  value={ratios.net_income_growth_yoy?.value}
                  formatted={ratios.net_income_growth_yoy?.formatted}
                  formula={ratios.net_income_growth_yoy?.formula}
                  method={ratios.net_income_growth_yoy?.method}
                  unavailableReason={ratios.net_income_growth_yoy?.unavailable_reason}
                  variant={ratios.net_income_growth_yoy?.value == null ? 'neutral' : ratios.net_income_growth_yoy.value >= 0 ? 'positive' : 'negative'}
                  copilotMetricId="net_income_growth"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s YoY Net Income Growth (${ratios.net_income_growth_yoy?.formatted || 'Not Available'}).`}
                />

                <MetricCard
                  label="Price-to-Earnings (P/E)"
                  value={ratios.pe_ratio?.value}
                  formatted={ratios.pe_ratio?.formatted}
                  formula={ratios.pe_ratio?.formula}
                  method={ratios.pe_ratio?.method}
                  unavailableReason={ratios.pe_ratio?.unavailable_reason}
                  copilotMetricId="pe_ratio"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s P/E valuation (${ratios.pe_ratio?.formatted || 'Not Available'}) and earnings/price basis used.`}
                />

                <MetricCard
                  label="Price-to-Book (P/B)"
                  value={ratios.pb_ratio?.value}
                  formatted={ratios.pb_ratio?.formatted}
                  formula={ratios.pb_ratio?.formula}
                  method={ratios.pb_ratio?.method}
                  unavailableReason={ratios.pb_ratio?.unavailable_reason}
                  copilotMetricId="pb_ratio"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s P/B multiple (${ratios.pb_ratio?.formatted || 'Not Available'}) and book value fallback details if any.`}
                />
              </div>
            </div>

            {/* 5. Detailed Qualitative Breakdown Cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '14px' }}>
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Profitability & Margins
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.profitability_analysis || 'Operating and net profit margin dynamics evaluated across historical consolidated statements.'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Balance Sheet & Solvency
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.balance_sheet_health || 'Capital leverage, working capital liquidity and total debt obligations reviewed.'}
                </div>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Revenue Durability & Growth
                </div>
                <div style={{ fontSize: '13px', lineHeight: '1.6', color: 'var(--color-text-primary)' }}>
                  {interp.growth_trajectory || 'Topline expansion velocity and earnings retention trajectory analyzed.'}
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </ErrorBoundary>
  );
}

export default FundamentalAgent;
