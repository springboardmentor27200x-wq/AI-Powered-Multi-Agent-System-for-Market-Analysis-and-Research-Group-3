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
  MessageSquare,
  Tag,
  AlertCircle,
  ExternalLink,
  ShieldCheck,
  Calendar,
  RefreshCw,
  Info,
  Newspaper,
  CheckCircle2
} from 'lucide-react';

export function SentimentAgent() {
  const {
    activeStock,
    resultId,
    data,
    error,
    loading,
    isRerunning,
    runFreshAnalysis,
  } = useAgentSnapshotLoader(api.getNewsSentimentAnalysis, 'Failed to execute News & Sentiment Analysis');

  if (!resultId && !activeStock) {
    return (
      <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center' }}>
        <MessageSquare size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px' }} />
        <h3 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
          No Company Selected
        </h3>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px' }}>
          Select an equity from the Stock Explorer or workspace to initiate the News & Sentiment Agent.
        </p>
      </div>
    );
  }

  const analysis = data?.sentiment_analysis || {};
  const dist = analysis.sentiment_distribution || {};
  const events = analysis.key_corporate_events || [];
  const articles = data?.articles || [];

  const liveStats = data?.live_collection_stats || {};
  const snapshotStats = data?.historical_snapshot_stats || {};
  const analyzedCount = data?.analyzed_articles_count ?? articles.length ?? 0;
  const totalCount = liveStats.total_collected_articles ?? data?.total_collected_articles ?? analyzedCount;
  const uniqueCount = liveStats.unique_collected_articles ?? data?.unique_collected_articles;
  const eligibleCount = liveStats.eligible_articles_count ?? data?.eligible_articles_count;
  const excludedSocialCount = liveStats.excluded_social_articles_count ?? data?.excluded_social_articles_count ?? 0;
  const dupCollapsed = liveStats.duplicate_articles_collapsed ?? data?.duplicate_articles_collapsed ?? 0;
  const isHistorical = Boolean(data?.is_historical_snapshot);
  const displayRaw = isHistorical ? (snapshotStats.total_collected_articles ?? totalCount) : totalCount;
  const displayEligible = isHistorical ? (snapshotStats.eligible_articles_count ?? eligibleCount ?? totalCount) : (eligibleCount ?? totalCount);
  const displayUnique = isHistorical ? (snapshotStats.unique_collected_articles ?? uniqueCount) : uniqueCount;

  // Sentiment bar percentages
  const posCount = dist.positive_count || 0;
  const neuCount = dist.neutral_count || 0;
  const negCount = dist.negative_count || 0;
  const sumDist = posCount + neuCount + negCount || 1;
  const posPct = Math.round((posCount / sumDist) * 100);
  const neuPct = Math.round((neuCount / sumDist) * 100);
  const negPct = 100 - posPct - neuPct;

  return (
    <ErrorBoundary fallbackTitle="News & Sentiment Agent Notice">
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
              <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <ShieldCheck size={13} color="var(--color-positive)" />
                Analyzed {analyzedCount} of {displayEligible} eligible unique articles ({displayRaw} raw{displayUnique !== undefined ? `, ${displayUnique} unique` : ''}{excludedSocialCount ? `, ${excludedSocialCount} social excluded` : ''}{dupCollapsed ? `, ${dupCollapsed} dupes collapsed` : ''})
              </span>
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              News & Sentiment Agent • Verified Financial Media NLP, Corporate Announcements & Catalyst Tracking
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
              Synthesizing Verified Financial News...
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Extracting corporate catalysts, sentiment vectors, and media disclosures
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
              interpretation={analysis}
              agentTitle="News & Sentiment Agent"
              onRerun={runFreshAnalysis}
              isRerunning={isRerunning}
              isPersisted={data.is_persisted_result}
              persistedAt={data.persisted_at}
            />

            {/* Beginner Sentiment Guide */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.sentiment} compact />
              <TopicExplorerStrip
                topicIds={['sentiment_score', 'freshness_coverage']}
                heading="How News Sentiment Works"
              />
            </div>

            {/* 4. Quantitative Sentiment Matrix & Distribution Bar */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
                <div className="card-title">
                  <Tag size={16} color="var(--color-primary)" />
                  <span>Quantitative Sentiment Metrics</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain News Coverage & Limits"
                    metricLabel="News Sentiment & Coverage"
                    prompt={`Explain ${activeStock?.ticker || 'this company'}'s sentiment score (${analysis.sentiment_score ?? 'N/A'}), overall classification (${analysis.overall_sentiment || 'NEUTRAL'}), and news sample coverage limitations.`}
                    contextOverrides={{ metricId: 'news_coverage' }}
                    compact
                  />
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Sample: Top {analyzedCount} verified financial journalism articles
                  </span>
                </div>
              </div>

              {/* Sentiment Distribution Bar */}
              <div style={{ marginBottom: '18px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
                  <span>Positive: {posPct}% ({posCount})</span>
                  <span>Neutral: {neuPct}% ({neuCount})</span>
                  <span>Cautionary: {negPct}% ({negCount})</span>
                </div>
                <div style={{ display: 'flex', height: '8px', borderRadius: '4px', overflow: 'hidden', backgroundColor: '#E2E8F0' }}>
                  <div style={{ width: `${posPct}%`, backgroundColor: 'var(--color-positive)' }} title={`Positive: ${posPct}%`} />
                  <div style={{ width: `${neuPct}%`, backgroundColor: 'var(--color-primary)' }} title={`Neutral: ${neuPct}%`} />
                  <div style={{ width: `${negPct}%`, backgroundColor: 'var(--color-negative)' }} title={`Negative: ${negPct}%`} />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', gap: '14px' }}>
                <MetricCard
                  label="Composite Sentiment Score"
                  value={analysis.sentiment_score}
                  formatted={
                    analysis.sentiment_score != null
                      ? `${analysis.sentiment_score > 0 ? '+' : ''}${analysis.sentiment_score} (${analysis.overall_sentiment || 'NEUTRAL'})`
                      : '0.0'
                  }
                  formula="Word-boundary negation-aware deterministic lexicon [-1.0, +1.0]"
                  method={
                    analysis.ai_contextual_sentiment
                      ? `Gemini Contextual (${analysis.ai_contextual_sentiment.origin}): ${analysis.ai_contextual_sentiment.overall_sentiment} (${analysis.ai_contextual_sentiment.sentiment_score})`
                      : `Verified trailing ${data?.recency_window_days || 90}-day company headlines & excerpts`
                  }
                  variant={
                    (analysis.sentiment_score || 0) > 0
                      ? 'positive'
                      : (analysis.sentiment_score || 0) < 0
                      ? 'negative'
                      : 'neutral'
                  }
                  copilotMetricId="sentiment_score"
                  copilotPrompt={`Explain ${activeStock?.ticker || 'this company'}'s Composite Sentiment Score (${analysis.sentiment_score ?? 0}, label: ${analysis.overall_sentiment || 'NEUTRAL'}) computed from analyzed headlines and excerpts.`}
                />

                <MetricCard
                  label="Favorable News Count"
                  value={dist.positive_count}
                  formatted={`${dist.positive_count || 0} Articles`}
                  formula="Expansion, contract awards, profitability, dividends"
                  method="Verified financial journalism articles"
                  variant="positive"
                  topicId="news_sentiment_breakdown"
                />

                <MetricCard
                  label="Neutral / Informational"
                  value={dist.neutral_count}
                  formatted={`${dist.neutral_count || 0} Articles`}
                  formula="Routine exchange disclosures and index updates"
                  method="Factual corporate announcements"
                  topicId="news_sentiment_breakdown"
                />

                <MetricCard
                  label="Cautionary / Risk Count"
                  value={dist.negative_count}
                  formatted={`${dist.negative_count || 0} Articles`}
                  formula="Regulatory scrutiny, cost headwinds, litigation"
                  method="Identified from financial reporting"
                  variant={(dist.negative_count || 0) > 0 ? 'negative' : 'neutral'}
                  topicId="news_sentiment_breakdown"
                />
              </div>
            </div>

            {/* 5. Key Corporate Events & Catalysts */}
            {events.length > 0 && (
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
                  <div className="card-title">
                    <Calendar size={16} color="var(--color-primary)" />
                    <span>Key Corporate Events & Catalysts</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                    <AskCopilotButton
                      label="Explain Corporate Events"
                      metricLabel="News Events & Catalysts"
                      prompt={`Summarize the key company-specific events identified from ${activeStock?.ticker || 'this company'}'s analyzed financial headlines and excerpts.`}
                      contextOverrides={{ metricId: 'corporate_events' }}
                      compact
                    />
                    <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                      Extracted from analyzed news batch
                    </span>
                  </div>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {events.map((ev, idx) => (
                    <div
                      key={idx}
                      style={{
                        padding: '12px 16px',
                        borderRadius: '4px',
                        border: '1px solid var(--color-border)',
                        backgroundColor: '#F8FAFC',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '6px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '8px' }}>
                        <div style={{ fontWeight: 600, fontSize: '13px', color: 'var(--color-text-primary)', minWidth: 0, overflowWrap: 'anywhere' }}>
                          {ev.title}
                        </div>
                        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', flexShrink: 0 }}>
                          {ev.category && <span className="badge badge-neutral">{ev.category}</span>}
                          <span
                            className={`badge ${
                              ev.sentiment === 'POSITIVE'
                                ? 'badge-success'
                                : ev.sentiment === 'NEGATIVE'
                                ? 'badge-danger'
                                : 'badge-neutral'
                            }`}
                          >
                            {ev.sentiment}
                          </span>
                        </div>
                      </div>
                      {ev.summary && (
                        <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: '1.5' }}>
                          {ev.summary}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* 6. Analyzed News Articles Table */}
            {articles.length > 0 && (
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
                  <div className="card-title">
                    <Newspaper size={16} color="var(--color-primary)" />
                    <span>Analyzed Financial Articles ({articles.length})</span>
                  </div>
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    Filtered Sample for Sentiment Extraction
                  </span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {articles.map((art) => (
                    <div
                      key={art.id}
                      style={{
                        padding: '10px 14px',
                        border: '1px solid var(--color-border-subtle)',
                        borderRadius: '4px',
                        backgroundColor: '#FFFFFF',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: '10px'
                      }}
                    >
                      <div style={{ flex: 1, minWidth: 0, overflowWrap: 'anywhere' }}>
                        <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
                          {art.title}
                        </div>
                        <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px', display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                          <span><strong>{art.publisher || 'Financial Media'}</strong></span>
                          <span>•</span>
                          <span>{art.published_at ? new Date(art.published_at).toLocaleDateString('en-GB') : 'Recent'}</span>
                          {(art.source_category || art.category) && (
                            <>
                              <span>•</span>
                              <span>{art.source_category || art.category}</span>
                            </>
                          )}
                        </div>
                      </div>

                      {art.url && (
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                          <AskCopilotButton
                            label="Ask"
                            metricLabel="Headline Context"
                            prompt={`Using only the stored headline and excerpt for "${art.title}", summarize what corporate event is indicated and state any missing full-article details.`}
                            contextOverrides={{ metricId: 'news_article' }}
                            compact
                          />
                          <a
                            href={art.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-secondary"
                            style={{ fontSize: '11px', padding: '4px 8px', flexShrink: 0 }}
                            title="Open original article link"
                          >
                            <ExternalLink size={12} />
                          </a>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Scope Clarification Notice */}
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
                <strong>Sample Scope &amp; Automated Limits:</strong> Sentiment score summarizes headline &amp; excerpt tone over the top {analyzedCount} prioritized financial journalism articles (out of {totalCount} stored records) rather than full paywalled articles. Automated tone classification helps organize coverage freshness and volume, and positive news never guarantees a share price increase.
              </span>
            </div>
          </>
        ) : null}
      </div>
    </ErrorBoundary>
  );
}

export default SentimentAgent;
