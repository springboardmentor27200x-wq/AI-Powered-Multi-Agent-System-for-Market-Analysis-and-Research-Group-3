import React, { useState } from 'react';
import {
  Info,
  FileText,
  Database,
  AlertTriangle,
  ExternalLink,
  CheckCircle2,
  ShieldAlert
} from 'lucide-react';

function isSafeHttpUrl(url) {
  if (!url || typeof url !== 'string') return false;
  return url.startsWith('https://') || url.startsWith('http://');
}

function formatRatioPercent(num, denom) {
  if (num == null || denom == null || denom <= 0) return 'Denominator Not Available';
  const pct = (Number(num) / Number(denom)) * 100;
  return `${pct.toFixed(1)}% (${num}/${denom})`;
}

export function EvidenceQualityCentre({
  report,
  workflow,
  highlightedTarget,
  onNavigateEvidence,
}) {
  const [activeTab, setActiveTab] = useState('overview');

  if (!report) return null;

  const ev = report.evidence_and_limitations || {};
  const st = ev.source_transparency || {};
  const docs = st.documents || {};
  const docItems = Array.isArray(docs.items) ? docs.items : [];
  const finData = st.financial_data_used || {};
  const mPrices = finData.market_prices || {};
  const newsBlock = st.news_articles_analyzed || {};
  const newsItems = Array.isArray(newsBlock.items) ? newsBlock.items : [];
  const supInputs = st.supervisor_inputs_supplied || {};
  const availableIds = Array.isArray(supInputs.available_evidence_ids)
    ? supInputs.available_evidence_ids
    : Object.keys(ev.evidence_registry || {});

  const coverageLim = workflow?.data_coverage_limitations || {};
  const freshness = coverageLim.data_freshness || {};
  const conflicts = Array.isArray(workflow?.detected_conflicts) ? workflow.detected_conflicts : [];

  const provisionalNotes = Array.isArray(ev.provisional_or_missing_disclosures)
    ? ev.provisional_or_missing_disclosures
    : [];
  const fallbackNotes = Array.isArray(ev.ai_fallback_disclosures) ? ev.ai_fallback_disclosures : [];
  const limitations = Array.isArray(ev.methodological_limitations) ? ev.methodological_limitations : [];
  const sourceRefs = Array.isArray(ev.source_references) ? ev.source_references : [];
  const isSyntheticDemo = Boolean(st.is_synthetic_demo)
    || sourceRefs.some((s) => String(s || '').toLowerCase().includes('synthetic'))
    || docItems.some((d) => String(d?.title || '').toLowerCase().includes('synthetic'))
    || newsItems.some((n) => String(n?.source_name || '').toLowerCase().includes('synthetic'));
  const syntheticDisclosure = st.synthetic_data_disclosure
    || 'Synthetic Demonstration Data Notice: This report incorporates clearly labelled synthetic demonstration fixtures (synthetic_demo_fixture / [Synthetic Demo]) generated with external providers disabled.';

  const TABS = [
    { id: 'overview', label: 'Coverage & Provenance' },
    { id: 'documents', label: `Documents (${docs.stored_count ?? docItems.length})` },
    { id: 'news', label: `News Sources (${newsItems.length})` },
    { id: 'limitations', label: `Disclosures & Conflicts (${provisionalNotes.length + conflicts.length})` },
  ];

  const handleChipClick = (eid) => {
    if (eid.startsWith('doc:')) {
      setActiveTab('documents');
    }
    if (onNavigateEvidence) {
      onNavigateEvidence(eid);
    }
  };

  return (
    <div id="section-evidence-centre" className="enterprise-card" style={{ marginBottom: 0 }}>
      <div className="card-header" style={{ flexWrap: 'wrap', gap: '10px' }}>
        <div className="card-title">
          <Info size={16} color="var(--color-primary)" />
          <span>Research Evidence & Data Quality Centre</span>
        </div>

        <div style={{ display: 'flex', gap: '4px', backgroundColor: '#F1F5F9', padding: '3px', borderRadius: '4px', flexWrap: 'wrap' }}>
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              style={{
                padding: '4px 10px',
                fontSize: '11.5px',
                fontWeight: 600,
                border: 'none',
                borderRadius: '3px',
                cursor: 'pointer',
                backgroundColor: activeTab === t.id ? '#FFFFFF' : 'transparent',
                color: activeTab === t.id ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                boxShadow: activeTab === t.id ? '0 1px 2px rgba(0,0,0,0.06)' : 'none',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Top Measurable Coverage Cards (Strict Real Counts & Valid Denominators Only) */}
      {isSyntheticDemo && (
        <div
          style={{
            marginBottom: '14px',
            padding: '10px 14px',
            backgroundColor: '#FFFBEB',
            border: '1px solid #FDE68A',
            borderRadius: '4px',
            fontSize: '12px',
            color: '#92400E',
            display: 'flex',
            alignItems: 'flex-start',
            gap: '8px',
          }}
        >
          <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Synthetic Demonstration Data:</strong> {syntheticDisclosure}
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(215px, 1fr))', gap: '10px', marginBottom: '16px' }}>
        <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
          <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>MARKET DATA & PRICE BASIS</div>
          <div className="tabular-nums" style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '3px', color: 'var(--color-text-primary)' }}>
            {mPrices.sliced_prices_count ?? 0} Sessions Used
            {mPrices.all_prices_count ? ` / ${mPrices.all_prices_count} Stored` : ''}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
            Range: {mPrices.earliest_date || 'Not Recorded'} → {mPrices.latest_date || 'Not Recorded'}
          </div>
          <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Basis: {report.technical_analysis?.price_basis || 'Not Recorded'}
          </div>
        </div>

        <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
          <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>FINANCIAL STATEMENT SCOPE</div>
          <div className="tabular-nums" style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '3px', color: 'var(--color-text-primary)' }}>
            {finData.metrics_row_count ?? 0} Metric Rows ({report.company_and_context?.currency || 'INR'})
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
            Period: {report.fundamental_analysis?.reporting_period || 'Not Recorded'}
          </div>
          <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Stored Periods:{' '}
            {Array.isArray(finData.periods) && finData.periods.length
              ? finData.periods
                  .slice(0, 4)
                  .map((p) => (typeof p === 'string' ? p : p?.period_end ? `${p.period_end}${p.period_type ? ` (${p.period_type})` : ''}` : String(p)))
                  .join(', ')
              : 'Not Recorded'}
          </div>
        </div>

        <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
          <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>CORPORATE FILING EXTRACTION</div>
          <div className="tabular-nums" style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '3px', color: 'var(--color-text-primary)' }}>
            {docs.substantively_extracted_count ?? 0} Substantive PDF Text
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
            Metadata Refs: {docs.metadata_placeholder_count ?? 0} • Unavailable: {docs.unavailable_or_failed_count ?? 0}
          </div>
          <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Text Coverage: {formatRatioPercent(docs.substantively_extracted_count, docs.stored_count)}
          </div>
        </div>

        <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
          <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>NEWS DEDUPLICATION FUNNEL</div>
          <div className="tabular-nums" style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '3px', color: 'var(--color-text-primary)' }}>
            {newsBlock.analyzed_count ?? newsItems.length} Articles Analyzed
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
            Unique: {newsBlock.unique_collected ?? 0} / Raw: {newsBlock.raw_collected ?? 0}
          </div>
          <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Eligible Ratio: {formatRatioPercent(newsBlock.eligible_recent ?? newsBlock.analyzed_count, newsBlock.unique_collected)}
          </div>
        </div>
      </div>

      {/* Tab Body */}
      {activeTab === 'overview' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Interactive Evidence Registry Navigation */}
          <div>
            <div style={{ fontSize: '11.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              INTERACTIVE EVIDENCE REFERENCES (Click to jump to corresponding metric or finding)
            </div>
            {availableIds.length > 0 ? (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {availableIds.map((eid) => (
                  <button
                    key={eid}
                    type="button"
                    onClick={() => handleChipClick(eid)}
                    style={{
                      fontSize: '11px',
                      fontFamily: 'monospace',
                      padding: '3px 8px',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      border: highlightedTarget === eid ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                      backgroundColor: highlightedTarget === eid ? '#DBEAFE' : '#FFFFFF',
                      color: highlightedTarget === eid ? 'var(--color-primary)' : 'var(--color-text-primary)',
                    }}
                  >
                    {eid}
                  </button>
                ))}
              </div>
            ) : (
              <div style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                Not Recorded for this historical snapshot.
              </div>
            )}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px', fontSize: '12px' }}>
            <div>
              <div style={{ fontWeight: 700, marginBottom: '6px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '5px' }}>
                <Database size={12} /> DATA SOURCES & FRESHNESS
              </div>
              {freshness.note && (
                <div style={{ marginBottom: '8px', padding: '7px 10px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)', fontSize: '11.5px' }}>
                  <strong>Data Freshness:</strong> {freshness.note}
                </div>
              )}
              <ul style={{ margin: 0, paddingLeft: '16px', color: 'var(--color-text-primary)', lineHeight: 1.55 }}>
                {sourceRefs.length > 0 ? (
                  sourceRefs.map((s, i) => <li key={i}>{s}</li>)
                ) : (
                  <li style={{ color: 'var(--color-text-muted)' }}>No detailed source attributions recorded.</li>
                )}
              </ul>
            </div>

            <div>
              <div style={{ fontWeight: 700, marginBottom: '6px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '5px' }}>
                <ShieldAlert size={12} /> PROVISIONAL METRICS, FALLBACKS & LIMITATIONS
              </div>
              <ul style={{ margin: 0, paddingLeft: '16px', color: 'var(--color-text-secondary)', lineHeight: 1.55 }}>
                {provisionalNotes.map((s, i) => <li key={`pm-${i}`}>{s}</li>)}
                {fallbackNotes.map((s, i) => <li key={`fb-${i}`}>{s}</li>)}
                {limitations.slice(0, 6).map((s, i) => <li key={`lm-${i}`}>{s}</li>)}
                {provisionalNotes.length + fallbackNotes.length + limitations.length === 0 && (
                  <li style={{ color: 'var(--color-text-muted)' }}>No provisional disclosures recorded.</li>
                )}
              </ul>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'documents' && (
        <div>
          <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginBottom: '10px' }}>
            {docs.note || 'Corporate filing metadata inventory stored for this security.'}
          </div>
          {docItems.length === 0 ? (
            <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', padding: '12px', backgroundColor: '#F8FAFC', borderRadius: '4px' }}>
              No corporate documents stored in this snapshot.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left' }}>Document Title</th>
                    <th style={{ textAlign: 'left' }}>Type</th>
                    <th style={{ textAlign: 'left' }}>Extraction Scope</th>
                    <th style={{ textAlign: 'left' }}>Link</th>
                  </tr>
                </thead>
                <tbody>
                  {docItems.map((d, idx) => (
                    <tr key={d.id ?? idx}>
                      <td style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                        {d.title || 'Untitled Document'}
                      </td>
                      <td>{d.document_type || 'Filing'}</td>
                      <td>
                        {d.is_substantive_extraction ? (
                          <span className="badge badge-success" style={{ fontSize: '10.5px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                            <CheckCircle2 size={11} /> Substantive PDF Text
                          </span>
                        ) : (
                          <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>
                            Metadata / URL Placeholder Only
                          </span>
                        )}
                      </td>
                      <td>
                        {isSafeHttpUrl(d.source_url) ? (
                          <a
                            href={d.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            style={{ color: 'var(--color-primary)', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                          >
                            Source <ExternalLink size={11} />
                          </a>
                        ) : (
                          <span style={{ color: 'var(--color-text-muted)' }}>Not Available</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'news' && (
        <div>
          {newsItems.length === 0 ? (
            <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', padding: '12px', backgroundColor: '#F8FAFC', borderRadius: '4px' }}>
              No eligible recent news article provenance items recorded in this snapshot.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left' }}>Headline</th>
                    <th style={{ textAlign: 'left' }}>Publisher / Category</th>
                    <th style={{ textAlign: 'left' }}>Published</th>
                    <th style={{ textAlign: 'left' }}>Sentiment</th>
                    <th style={{ textAlign: 'left' }}>Source Link</th>
                  </tr>
                </thead>
                <tbody>
                  {newsItems.map((n, idx) => (
                    <tr key={n.id ?? idx}>
                      <td style={{ fontWeight: 500, color: 'var(--color-text-primary)', maxWidth: '420px' }}>
                        <FileText size={11} style={{ display: 'inline', marginRight: '5px', verticalAlign: 'middle' }} color="var(--color-text-muted)" />
                        {n.headline || 'Headline Not Recorded'}
                      </td>
                      <td>
                        <div>{n.publisher || 'Not Recorded'}</div>
                        <div style={{ fontSize: '10.5px', color: 'var(--color-text-secondary)' }}>{n.source_category || ''}</div>
                      </td>
                      <td style={{ whiteSpace: 'nowrap', fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                        {n.published_at ? String(n.published_at).slice(0, 10) : 'Not Recorded'}
                      </td>
                      <td>
                        <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>
                          {n.sentiment_label || 'NEUTRAL'}
                        </span>
                      </td>
                      <td>
                        {isSafeHttpUrl(n.url) ? (
                          <a
                            href={n.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            style={{ color: 'var(--color-primary)', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                          >
                            Article <ExternalLink size={11} />
                          </a>
                        ) : (
                          <span style={{ color: 'var(--color-text-muted)' }}>Not Available</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'limitations' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '12px' }}>
          {conflicts.length > 0 && (
            <div style={{ padding: '10px 12px', backgroundColor: '#FFFBEB', border: '1px solid #FDE68A', borderRadius: '4px' }}>
              <div style={{ fontWeight: 700, color: '#92400E', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '5px' }}>
                <AlertTriangle size={13} /> RECORDED CROSS-AGENT CONFLICTS ({conflicts.length})
              </div>
              <ul style={{ margin: 0, paddingLeft: '16px', color: '#78350F' }}>
                {conflicts.map((c, idx) => (
                  <li key={idx}>
                    <strong>{c.conflict_type?.replace(/_/g, ' ')}</strong> ({(c.participating_agents || []).join(' ↔ ')}): {c.explanation}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <div style={{ fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '4px' }}>
              METHODOLOGICAL & DATA DISCLOSURES
            </div>
            <ul style={{ margin: 0, paddingLeft: '16px', color: 'var(--color-text-secondary)', lineHeight: 1.55 }}>
              {provisionalNotes.map((s, i) => <li key={`dp-${i}`}>{s}</li>)}
              {fallbackNotes.map((s, i) => <li key={`df-${i}`}>{s}</li>)}
              {limitations.map((s, i) => <li key={`dl-${i}`}>{s}</li>)}
              {provisionalNotes.length + fallbackNotes.length + limitations.length === 0 && (
                <li style={{ color: 'var(--color-text-muted)' }}>No additional disclosures recorded.</li>
              )}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
