import React, { useState, useEffect } from 'react';
import {
  Newspaper,
  ExternalLink,
  Clock,
  Building,
  CheckCircle2,
  Calendar,
  Filter,
  RefreshCw
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Skeleton } from '../components/common/Skeleton';
import { EmptyState } from '../components/common/EmptyState';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

const SOURCE_TABS = [
  { label: 'All Sources', key: 'ALL', sourceType: 'ALL', sourceCategory: 'ALL' },
  { label: 'Financial Journalism', key: 'CAT_JOURNALISM', sourceType: 'ALL', sourceCategory: 'FINANCIAL_JOURNALISM' },
  { label: 'Market Commentary', key: 'CAT_COMMENTARY', sourceType: 'ALL', sourceCategory: 'MARKET_COMMENTARY' },
  { label: 'Corporate & Regulatory', key: 'CAT_CORP', sourceType: 'ALL', sourceCategory: 'CORPORATE_ANNOUNCEMENT' },
  { label: 'RSS Feeds', key: 'CHAN_RSS', sourceType: 'RSS_FEED', sourceCategory: 'ALL' },
  { label: 'Financial Portals', key: 'CHAN_PORTAL', sourceType: 'FINANCIAL_PORTAL', sourceCategory: 'ALL' }
];

const CATEGORY_LABELS = {
  FINANCIAL_JOURNALISM: 'Financial Journalism',
  MARKET_COMMENTARY: 'Market Commentary',
  CORPORATE_ANNOUNCEMENT: 'Corporate Disclosure',
  REGULATORY_DISCLOSURE: 'Regulatory Disclosure',
  SOCIAL_MEDIA: 'Social Media'
};

export function NewsDisclosures() {
  const { selectedStock } = useStock();
  const [selectedTabKey, setSelectedTabKey] = useState('ALL');
  const [newsResponse, setNewsResponse] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const activeTab = SOURCE_TABS.find((t) => t.key === selectedTabKey) || SOURCE_TABS[0];

  useEffect(() => {
    if (!selectedStock) {
      setNewsResponse(null);
      return;
    }
    let isMounted = true;
    setNewsResponse(null);

    async function fetchNews() {
      setIsLoading(true);
      setError(null);
      try {
        const data = await api.getNews(
          selectedStock.id,
          activeTab.sourceType,
          50,
          activeTab.sourceCategory
        );
        if (isMounted) setNewsResponse(data);
      } catch (err) {
        if (isMounted) {
          setNewsResponse(null);
          setError(err.message || 'Failed to load news');
        }
      } finally {
        if (isMounted) setIsLoading(false);
      }
    }

    fetchNews();
    return () => { isMounted = false; };
  }, [selectedStock?.id, activeTab.sourceType, activeTab.sourceCategory]);

  if (!selectedStock) {
    return (
      <EmptyState
        icon={Newspaper}
        title="No Company Selected"
        description="Select a stock in Stock Explorer to view verified financial news articles and regulatory media releases."
      />
    );
  }

  const newsItems = newsResponse?.news || [];

  return (
    <ErrorBoundary fallbackTitle="News & Disclosures Notice">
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
                Financial News & Media Releases
              </h1>
              <Badge variant="primary">{selectedStock.ticker}</Badge>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Company news gathered from verified financial journalism outlets and official corporate disclosures (duplicate syndications removed).
            </div>
          </div>

          {/* Source Filter Tabs */}
          <div style={{ display: 'flex', gap: '4px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: 'var(--radius-xs)', flexWrap: 'wrap' }}>
            {SOURCE_TABS.map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setSelectedTabKey(tab.key)}
                style={{
                  padding: '4px 10px',
                  fontSize: '12px',
                  fontWeight: 600,
                  border: 'none',
                  borderRadius: '3px',
                  cursor: 'pointer',
                  backgroundColor: selectedTabKey === tab.key ? '#FFFFFF' : 'transparent',
                  color: selectedTabKey === tab.key ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                  boxShadow: selectedTabKey === tab.key ? '0 1px 2px rgba(0,0,0,0.06)' : 'none'
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* Beginner News & Disclosure Guide */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.sentiment} compact />
          <TopicExplorerStrip topicIds={['sentiment_score', 'freshness_coverage']} heading="News & Disclosure Guide" />
        </div>

        {/* News Stream Feed */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <Newspaper size={16} color="var(--color-primary)" />
              <span>News Stream ({newsItems.length} Unique Articles)</span>
            </div>
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              Filter: <strong>{activeTab.label}</strong>
            </span>
          </div>

          {isLoading ? (
            <div style={{ padding: '20px 0' }}>
              <Skeleton height="50px" style={{ marginBottom: '10px' }} />
              <Skeleton height="50px" style={{ marginBottom: '10px' }} />
              <Skeleton height="50px" />
            </div>
          ) : error ? (
            <div style={{ padding: '30px', textAlign: 'center', color: 'var(--color-negative)' }}>
              {error}
            </div>
          ) : newsItems.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {newsItems.map((item) => {
                const hasExcerpt = Boolean(
                  item.excerpt &&
                  item.excerpt.trim() &&
                  item.excerpt.trim().toLowerCase() !== (item.headline || '').trim().toLowerCase()
                );
                return (
                  <div
                    key={item.id}
                    style={{
                      padding: '14px 16px',
                      borderRadius: 'var(--radius-xs)',
                      border: '1px solid var(--color-border-subtle)',
                      backgroundColor: '#FFFFFF',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'flex-start',
                      gap: '16px',
                      transition: 'border-color 0.1s ease'
                    }}
                    onMouseEnter={(e) => (e.currentTarget.style.borderColor = 'var(--color-primary)')}
                    onMouseLeave={(e) => (e.currentTarget.style.borderColor = 'var(--color-border-subtle)')}
                  >
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '4px' }}>
                        {item.headline}
                      </div>
                      {hasExcerpt ? (
                        <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: '1.5', marginBottom: '8px' }}>
                          {item.excerpt}
                        </p>
                      ) : (
                        <p style={{ fontSize: '11px', color: 'var(--color-text-muted)', fontStyle: 'italic', marginBottom: '8px' }}>
                          No publisher excerpt provided in feed metadata.
                        </p>
                      )}
                      <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                        <span style={{ fontWeight: 600, color: 'var(--color-text-secondary)' }}>
                          {item.publisher || 'Financial Media'}
                        </span>
                        <span>•</span>
                        <span>{item.published_at ? new Date(item.published_at).toLocaleString('en-IN') : 'Publication date unavailable'}</span>
                        {item.source_category && (
                          <>
                            <span>•</span>
                            <span className="badge badge-primary" style={{ fontSize: '10px' }}>
                              {CATEGORY_LABELS[item.source_category] || item.source_category}
                            </span>
                          </>
                        )}
                        {item.source_type && (
                          <>
                            <span>•</span>
                            <span className="badge badge-neutral" style={{ fontSize: '10px' }}>{item.source_type}</span>
                          </>
                        )}
                      </div>
                    </div>

                    {item.url && (
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                        <AskCopilotButton
                          label="Ask"
                          metricLabel="News Headline & Excerpt"
                          prompt={`Using only the stored headline and excerpt for "${item.headline}", summarize what corporate development is indicated without assuming unread article text.`}
                          contextOverrides={{ metricId: 'news_article' }}
                          compact
                        />
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="btn btn-secondary"
                          style={{ fontSize: '11px', padding: '4px 8px', flexShrink: 0 }}
                          title="Open original article link"
                        >
                          <span>Read</span>
                          <ExternalLink size={11} />
                        </a>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              No articles found for <strong>{activeTab.label}</strong>. Try switching to All Sources or refreshing company data.
            </div>
          )}
        </div>
      </div>
    </ErrorBoundary>
  );
}

export default NewsDisclosures;
