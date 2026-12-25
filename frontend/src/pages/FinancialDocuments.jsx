import React, { useState, useEffect } from 'react';
import {
  FileText,
  ExternalLink,
  Filter,
  CheckCircle2,
  AlertTriangle,
  Download,
  Info,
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

const CATEGORIES = [
  { label: 'All Documents', value: 'ALL' },
  { label: 'Annual Reports', value: 'Annual Report' },
  { label: 'Quarterly Results', value: 'Quarterly Result' },
  { label: 'Investor Presentations', value: 'Investor Presentation' },
  { label: 'Corporate Announcements', value: 'Corporate Announcement' }
];

export function FinancialDocuments() {
  const { selectedStock } = useStock();
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [docResponse, setDocResponse] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!selectedStock) {
      setDocResponse(null);
      return;
    }
    let isMounted = true;
    setDocResponse(null);

    async function fetchDocuments() {
      setIsLoading(true);
      setError(null);
      try {
        const data = await api.getDocuments(selectedStock.id, selectedCategory);
        if (isMounted) setDocResponse(data);
      } catch (err) {
        if (isMounted) {
          setDocResponse(null);
          setError(err.message || 'Failed to load documents');
        }
      } finally {
        if (isMounted) setIsLoading(false);
      }
    }

    fetchDocuments();
    return () => { isMounted = false; };
  }, [selectedStock?.id, selectedCategory]);

  if (!selectedStock) {
    return (
      <EmptyState
        icon={FileText}
        title="No Company Selected"
        description="Select a stock in Stock Explorer to view official corporate documents, annual reports, and investor presentations."
      />
    );
  }

  const documents = docResponse?.documents || [];

  return (
    <ErrorBoundary fallbackTitle="Financial Documents Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Page Header */}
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
                Financial Documents & Regulatory Filings
              </h1>
              <Badge variant="primary">{selectedStock.ticker}</Badge>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Official corporate investor relations filings, annual audited statements, and exchange disclosures for {selectedStock.name}.
            </div>
          </div>

          {/* Category Filter Tabs */}
          <div style={{ display: 'flex', gap: '4px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: 'var(--radius-xs)', flexWrap: 'wrap' }}>
            {CATEGORIES.map((cat) => (
              <button
                key={cat.value}
                type="button"
                onClick={() => setSelectedCategory(cat.value)}
                style={{
                  padding: '4px 10px',
                  fontSize: '12px',
                  fontWeight: 600,
                  border: 'none',
                  borderRadius: '3px',
                  cursor: 'pointer',
                  backgroundColor: selectedCategory === cat.value ? '#FFFFFF' : 'transparent',
                  color: selectedCategory === cat.value ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                  boxShadow: selectedCategory === cat.value ? '0 1px 2px rgba(0,0,0,0.06)' : 'none'
                }}
              >
                {cat.label}
              </button>
            ))}
          </div>
        </div>

        {/* Regulatory Access Notice */}
        <div
          style={{
            padding: '12px 16px',
            borderRadius: 'var(--radius-xs)',
            backgroundColor: '#EFF6FF',
            border: '1px solid #BFDBFE',
            display: 'flex',
            alignItems: 'flex-start',
            gap: '10px'
          }}
        >
          <Info size={16} color="#2563EB" style={{ marginTop: '2px', flexShrink: 0 }} />
          <div style={{ fontSize: '12px', color: '#1E40AF', lineHeight: 1.5 }}>
            <strong>Source Provenance Notice:</strong> All official document links are retrieved through public investor relations
            endpoints and regulatory filings. In accordance with compliance requirements, documents requiring browser verification
            direct to official investor portals under their original publication URLs.
          </div>
        </div>

        {/* Beginner Filings Guide */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.documents} compact />
          <TopicExplorerStrip topicIds={['ttm', 'yoy_growth', 'freshness_coverage']} heading="Filing Basics" />
        </div>

        {/* Documents Table */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">
              <FileText size={16} color="var(--color-primary)" />
              <span>Official Document Repository ({documents.length} Disclosures)</span>
            </div>
          </div>

          {isLoading ? (
            <div style={{ padding: '20px 0' }}>
              <Skeleton height="36px" style={{ marginBottom: '8px' }} />
              <Skeleton height="36px" style={{ marginBottom: '8px' }} />
              <Skeleton height="36px" />
            </div>
          ) : error ? (
            <div style={{ padding: '30px', textAlign: 'center', color: 'var(--color-negative)' }}>
              {error}
            </div>
          ) : documents.length > 0 ? (
            <div style={{ overflowX: 'auto' }}>
              <table className="enterprise-table">
                <thead>
                  <tr>
                    <th>Document Title</th>
                    <th>Category</th>
                    <th>Fiscal Period</th>
                    <th>Publication Date</th>
                    <th>Source</th>
                    <th>Format & Status</th>
                    <th style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => (
                    <tr key={doc.id}>
                      <td style={{ maxWidth: '360px' }}>
                        <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                          {doc.title}
                        </div>
                        {doc.extracted_summary && (
                          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                            {doc.extracted_summary}
                          </div>
                        )}
                      </td>
                      <td>
                        <Badge variant="neutral">{doc.document_type}</Badge>
                      </td>
                      <td>{doc.fiscal_year || '—'} {doc.fiscal_quarter ? `(${doc.fiscal_quarter})` : ''}</td>
                      <td>{doc.publication_date ? String(doc.publication_date) : 'N/A'}</td>
                      <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                        {doc.source_name}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <span style={{ fontSize: '11px', fontWeight: 600 }}>{doc.file_format || 'PDF'}</span>
                          <span
                            className={`badge ${
                              doc.extraction_status === 'SUCCESS'
                                ? 'badge-success'
                                : doc.extraction_status === 'RESTRICTED'
                                ? 'badge-warning'
                                : 'badge-neutral'
                            }`}
                            style={{ fontSize: '10px' }}
                          >
                            {doc.extraction_status}
                          </span>
                        </div>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                          {doc.is_substantive_extraction ? (
                            <AskCopilotButton
                              label="Summarize"
                              metricLabel={doc.document_type || 'Extracted Filing'}
                              prompt={`Summarize the substantively extracted filing content stored for "${doc.title}" (${doc.document_type}).`}
                              contextOverrides={{ metricId: 'financial_document', documentId: doc.id }}
                              compact
                            />
                          ) : (
                            <span
                              title={doc.content_quality_note || 'Full document text was not extracted (metadata/URL only); content summarization is disabled.'}
                              style={{
                                fontSize: '10px',
                                color: '#64748B',
                                backgroundColor: '#F8FAFC',
                                border: '1px solid #E2E8F0',
                                borderRadius: '3px',
                                padding: '2px 6px',
                                whiteSpace: 'nowrap',
                              }}
                            >
                              Metadata Only (No Body Text)
                            </span>
                          )}
                          {doc.source_url ? (
                            <a
                              href={doc.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="btn btn-secondary"
                              style={{ padding: '3px 8px', fontSize: '11px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                            >
                              <span>Open</span>
                              <ExternalLink size={11} />
                            </a>
                          ) : (
                            <span style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Unavailable</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              No documents found for category "{selectedCategory}".
            </div>
          )}
        </div>
      </div>
    </ErrorBoundary>
  );
}

export default FinancialDocuments;
