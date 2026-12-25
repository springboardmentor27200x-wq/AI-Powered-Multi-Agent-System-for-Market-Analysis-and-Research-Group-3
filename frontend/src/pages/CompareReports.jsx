import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowLeftRight,
  AlertTriangle,
  AlertCircle,
  CheckCircle2,
  Clock,
  Info,
  RotateCw,
  ArrowRight,
  ShieldAlert,
  FileText
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

function formatTs(ts) {
  if (!ts) return 'Not Recorded';
  try {
    return new Date(ts).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return String(ts);
  }
}

function ToneBadge({ tone }) {
  if (tone === 'POSITIVE') {
    return <span className="badge badge-success" style={{ fontSize: '10.5px' }}>Favorable</span>;
  }
  if (tone === 'NEGATIVE') {
    return <span className="badge badge-danger" style={{ fontSize: '10.5px' }}>Cautionary</span>;
  }
  if (tone === 'NEUTRAL') {
    return <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>Informational</span>;
  }
  return <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>Not Comparable</span>;
}

export function CompareReports() {
  const { selectedStock } = useStock();
  const { syncPageContext } = useCopilotContext();
  const [searchParams, setSearchParams] = useSearchParams();

  const [allWorkflows, setAllWorkflows] = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState(null);

  const [selectedCompanyId, setSelectedCompanyId] = useState(null);
  const [previousWfId, setPreviousWfId] = useState(searchParams.get('previous') || '');
  const [nextWfId, setNextWfId] = useState(searchParams.get('next') || '');

  const [comparison, setComparison] = useState(null);
  const [loadingCompare, setLoadingCompare] = useState(false);
  const [compareError, setCompareError] = useState(null);
  const [sectionFilter, setSectionFilter] = useState('ALL');

  const fetchWorkflows = useCallback(async () => {
    setLoadingList(true);
    setListError(null);
    try {
      const res = await api.listResearchWorkflows({ limit: 80, offset: 0 });
      const persisted = (res?.items || []).filter(
        (w) => w.is_report_persisted && (w.execution_status === 'COMPLETED' || w.execution_status === 'PARTIAL')
      );
      setAllWorkflows(persisted);
    } catch (err) {
      setListError(err?.message || 'Unable to load saved comprehensive workflows.');
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    fetchWorkflows();
  }, [fetchWorkflows]);

  // Group persisted workflows by company so same-company invariant is enforced cleanly
  const companiesWithReports = useMemo(() => {
    const map = new Map();
    for (const wf of allWorkflows) {
      if (!map.has(wf.stock_id)) {
        map.set(wf.stock_id, {
          stock_id: wf.stock_id,
          ticker: wf.ticker,
          company_name: wf.company_name,
          exchange: wf.exchange,
          workflows: [],
        });
      }
      map.get(wf.stock_id).workflows.push(wf);
    }
    return Array.from(map.values());
  }, [allWorkflows]);

  // Initialize company + workflow IDs from URL params or active workspace stock
  useEffect(() => {
    if (allWorkflows.length === 0) return;

    const urlPrev = searchParams.get('previous');
    const urlNext = searchParams.get('next');
    if (urlPrev || urlNext) {
      const match = allWorkflows.find((w) => w.workflow_id === urlNext || w.workflow_id === urlPrev);
      if (match) {
        setSelectedCompanyId(match.stock_id);
        return;
      }
    }

    if (selectedCompanyId != null) return;

    const activeGroup = selectedStock
      ? companiesWithReports.find((g) => g.stock_id === selectedStock.id)
      : null;
    const comparableGroup = companiesWithReports.find((g) => g.workflows.length >= 2);
    const chosen = (activeGroup && activeGroup.workflows.length >= 2 ? activeGroup : comparableGroup) || activeGroup || companiesWithReports[0];
    if (chosen) {
      setSelectedCompanyId(chosen.stock_id);
    }
  }, [allWorkflows, companiesWithReports, selectedStock, selectedCompanyId, searchParams]);

  const companyWorkflows = useMemo(() => {
    if (selectedCompanyId == null) return [];
    const grp = companiesWithReports.find((g) => g.stock_id === selectedCompanyId);
    return grp ? grp.workflows : [];
  }, [companiesWithReports, selectedCompanyId]);

  // Auto-default baseline (older) and subsequent (newer) workflows when company changes and URL didn't lock them
  useEffect(() => {
    if (companyWorkflows.length < 2) {
      if (!searchParams.get('previous')) setPreviousWfId('');
      if (!searchParams.get('next')) setNextWfId('');
      return;
    }
    const validIds = new Set(companyWorkflows.map((w) => w.workflow_id));
    const hasPrevValid = previousWfId && validIds.has(previousWfId);
    const hasNextValid = nextWfId && validIds.has(nextWfId);

    if (!hasNextValid || !hasPrevValid || previousWfId === nextWfId) {
      // companyWorkflows are newest-first from list_workflows_for_user
      const newest = companyWorkflows[0]?.workflow_id || '';
      const older = companyWorkflows[1]?.workflow_id || '';
      setPreviousWfId(older);
      setNextWfId(newest);
    }
  }, [companyWorkflows, previousWfId, nextWfId, searchParams]);

  const runComparison = useCallback(async (prevId, nxtId) => {
    if (!prevId || !nxtId || prevId === nxtId) {
      setComparison(null);
      return;
    }
    setLoadingCompare(true);
    setCompareError(null);
    try {
      const data = await api.compareResearchWorkflows(prevId, nxtId);
      setComparison(data);
    } catch (err) {
      setComparison(null);
      setCompareError(err?.message || 'Failed to compare selected research reports.');
    } finally {
      setLoadingCompare(false);
    }
  }, []);

  useEffect(() => {
    if (previousWfId && nextWfId && previousWfId !== nextWfId) {
      runComparison(previousWfId, nextWfId);
    } else {
      setComparison(null);
    }
  }, [previousWfId, nextWfId, runComparison]);

  useEffect(() => {
    if (!comparison?.stock) return;
    syncPageContext({
      stockId: comparison.stock.stock_id,
      stockTicker: comparison.stock.ticker,
      stockExchange: comparison.stock.exchange,
      analysisPeriod: comparison.next_report?.analysis_period || '1y',
      workflowId: comparison.next_report?.workflow_id || nextWfId,
      secondaryWorkflowId: comparison.previous_report?.workflow_id || previousWfId,
      isHistorical: true,
    });
  }, [comparison, nextWfId, previousWfId, syncPageContext]);

  const handleSelectChange = (newPrev, newNext) => {
    setPreviousWfId(newPrev);
    setNextWfId(newNext);
    const params = new URLSearchParams();
    if (newPrev) params.set('previous', newPrev);
    if (newNext) params.set('next', newNext);
    setSearchParams(params, { replace: true });
  };

  const filteredMetrics = useMemo(() => {
    const rows = comparison?.metric_comparisons || [];
    if (sectionFilter === 'ALL') return rows;
    if (sectionFilter === 'CHANGED') {
      return rows.filter((r) => r.delta_value !== null && Math.abs(r.delta_value) > 1e-6);
    }
    return rows.filter((r) => r.section === sectionFilter);
  }, [comparison, sectionFilter]);

  // Extract normalized visual comparison bars (only when both values exist)
  const visualBars = useMemo(() => {
    if (!comparison?.metric_comparisons) return [];
    const wanted = ['fundamental_score', 'risk_score', 'rsi_14'];
    return wanted
      .map((k) => {
        const m = comparison.metric_comparisons.find((x) => x.metric_key === k);
        if (!m || m.previous_value == null || m.next_value == null) return null;
        return {
          key: k,
          label: m.label,
          prev: m.previous_value,
          next: m.next_value,
          delta: m.delta_formatted,
          tone: m.direction_tone,
        };
      })
      .filter(Boolean);
  }, [comparison]);

  return (
    <ErrorBoundary fallbackTitle="Report Comparison Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
        {/* Header */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '14px',
            marginBottom: 0,
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <ArrowLeftRight size={18} color="var(--color-primary)" />
              <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Historical Research Change Intelligence
              </h1>
              <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>Saved Snapshot Comparison</span>
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Compare two persisted comprehensive research reports for the same company side by side without re-running models.
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            {comparison && (
              <AskCopilotButton
                label="Explain What Changed"
                metricLabel="Two-Report Change Analysis"
                prompt={`Compare baseline report ${comparison.previous_report?.workflow_id} and subsequent report ${comparison.next_report?.workflow_id} for ${comparison.stock?.ticker}: summarize key deterministic metric shifts, classification changes, and compatibility warnings.`}
                contextOverrides={{
                  workflowId: comparison.next_report?.workflow_id,
                  secondaryWorkflowId: comparison.previous_report?.workflow_id,
                  stockId: comparison.stock?.stock_id,
                  analysisPeriod: comparison.next_report?.analysis_period || '1y',
                  metricId: 'report_comparison',
                  isHistorical: true,
                }}
              />
            )}
            <Link to="/app/research-history" className="btn btn-secondary" style={{ fontSize: '12px', textDecoration: 'none' }}>
              Back to History
            </Link>
          </div>
        </div>

        {/* Beginner Comparison Guide */}
        <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.history} compact />

        {listError && (
          <div style={{ padding: '12px 16px', backgroundColor: '#FEF2F2', border: '1px solid #FECACA', borderRadius: '4px', color: '#991B1B', fontSize: '13px' }}>
            {listError}
          </div>
        )}

        {/* Selectors Card */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          {loadingList ? (
            <div style={{ padding: '24px', textAlign: 'center', fontSize: '13px', color: 'var(--color-text-secondary)' }}>
              Loading persisted comprehensive reports...
            </div>
          ) : companiesWithReports.length === 0 ? (
            <div style={{ padding: '32px', textAlign: 'center' }}>
              <FileText size={32} color="var(--color-text-muted)" style={{ margin: '0 auto 10px' }} />
              <div style={{ fontSize: '15px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
                No Persisted Comprehensive Reports Available
              </div>
              <p style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)', marginTop: '6px' }}>
                Generate at least two Comprehensive Research reports for the same company to compare changes over time.
              </p>
              <Link to="/app/comprehensive-research" className="btn btn-primary" style={{ marginTop: '12px', fontSize: '12px', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                <span>Open Comprehensive Research</span>
                <ArrowRight size={13} />
              </Link>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px', alignItems: 'end' }}>
              <div>
                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '5px' }}>
                  Company (Same-Company Enforcement)
                </label>
                <select
                  value={selectedCompanyId || ''}
                  onChange={(e) => {
                    const nextCid = Number(e.target.value);
                    setSelectedCompanyId(nextCid);
                    setPreviousWfId('');
                    setNextWfId('');
                    setSearchParams({}, { replace: true });
                  }}
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12.5px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
                >
                  {companiesWithReports.map((g) => (
                    <option key={g.stock_id} value={g.stock_id}>
                      {g.company_name} ({g.ticker}) — {g.workflows.length} report{g.workflows.length === 1 ? '' : 's'}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '5px' }}>
                  Baseline Report (Previous)
                </label>
                <select
                  value={previousWfId}
                  onChange={(e) => handleSelectChange(e.target.value, nextWfId)}
                  disabled={companyWorkflows.length < 2}
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12.5px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
                >
                  <option value="">Select baseline report...</option>
                  {companyWorkflows.map((w) => (
                    <option key={w.workflow_id} value={w.workflow_id} disabled={w.workflow_id === nextWfId}>
                      {w.workflow_id} • {(w.analysis_period || '1y').toUpperCase()} • {formatTs(w.report_generated_at || w.created_at)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '5px' }}>
                  Subsequent Report (Target)
                </label>
                <select
                  value={nextWfId}
                  onChange={(e) => handleSelectChange(previousWfId, e.target.value)}
                  disabled={companyWorkflows.length < 2}
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12.5px', border: '1px solid var(--color-border)', borderRadius: '4px', backgroundColor: '#FFFFFF' }}
                >
                  <option value="">Select target report...</option>
                  {companyWorkflows.map((w) => (
                    <option key={w.workflow_id} value={w.workflow_id} disabled={w.workflow_id === previousWfId}>
                      {w.workflow_id} • {(w.analysis_period || '1y').toUpperCase()} • {formatTs(w.report_generated_at || w.created_at)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {!loadingList && selectedCompanyId != null && companyWorkflows.length < 2 && (
            <div style={{ marginTop: '14px', padding: '14px', borderRadius: '4px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
              <div style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)' }}>
                <strong>Insufficient Historical Snapshots:</strong> This company currently has {companyWorkflows.length} persisted comprehensive report. At least two distinct persisted reports are required to compare historical changes.
              </div>
              <Link to="/app/comprehensive-research" className="btn btn-primary" style={{ fontSize: '12px', textDecoration: 'none' }}>
                Generate Second Report
              </Link>
            </div>
          )}
        </div>

        {loadingCompare && (
          <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center', marginBottom: 0 }}>
            <div className="spin-animation" style={{ display: 'inline-block', marginBottom: '8px' }}>
              <RotateCw size={22} color="var(--color-primary)" />
            </div>
            <div style={{ fontSize: '13px', fontWeight: 600 }}>Computing Deterministic Snapshot Comparison...</div>
          </div>
        )}

        {compareError && (
          <div role="alert" style={{ padding: '12px 16px', backgroundColor: '#FEF2F2', border: '1px solid #FECACA', borderRadius: '4px', color: '#991B1B', fontSize: '13px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertCircle size={16} />
            <span>{compareError}</span>
          </div>
        )}

        {comparison && !loadingCompare && (
          <>
            {/* Compatibility Warnings */}
            {(comparison.compatibility?.warnings || []).length > 0 && (
              <div
                style={{
                  padding: '12px 16px',
                  backgroundColor: comparison.compatibility.is_fully_compatible ? '#EFF6FF' : '#FFFBEB',
                  border: `1px solid ${comparison.compatibility.is_fully_compatible ? '#BFDBFE' : '#FDE68A'}`,
                  borderRadius: '4px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '6px',
                }}
              >
                <div style={{ fontSize: '12.5px', fontWeight: 700, color: comparison.compatibility.is_fully_compatible ? '#1E40AF' : '#92400E', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <AlertTriangle size={15} />
                  <span>Compatibility &amp; Methodology Disclosures</span>
                </div>
                {comparison.compatibility.warnings.map((w, idx) => (
                  <div key={idx} style={{ fontSize: '12px', color: comparison.compatibility.is_fully_compatible ? '#1E3A8A' : '#78350F' }}>
                    • {w.message}
                  </div>
                ))}
              </div>
            )}

            {/* Snapshot Metadata Comparison + Summary Highlights */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header">
                  <div className="card-title">
                    <Clock size={15} color="var(--color-primary)" />
                    <span>Snapshot Metadata Alignment</span>
                  </div>
                </div>
                <table className="enterprise-table" style={{ fontSize: '12px' }}>
                  <thead>
                    <tr>
                      <th>Attribute</th>
                      <th>Baseline</th>
                      <th>Subsequent</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Workflow ID</td>
                      <td><code>{comparison.previous_report?.workflow_id}</code></td>
                      <td><code>{comparison.next_report?.workflow_id}</code></td>
                    </tr>
                    <tr>
                      <td>Generated At</td>
                      <td>{formatTs(comparison.previous_report?.report_generated_at)}</td>
                      <td>{formatTs(comparison.next_report?.report_generated_at)}</td>
                    </tr>
                    <tr>
                      <td>Analysis Period</td>
                      <td>{(comparison.previous_report?.analysis_period || 'N/A').toUpperCase()}</td>
                      <td>{(comparison.next_report?.analysis_period || 'N/A').toUpperCase()}</td>
                    </tr>
                    <tr>
                      <td>Reporting Period</td>
                      <td>{comparison.previous_report?.reporting_period || 'Not Recorded'}</td>
                      <td>{comparison.next_report?.reporting_period || 'Not Recorded'}</td>
                    </tr>
                    <tr>
                      <td>Latest Close Price</td>
                      <td className="tabular-nums">{comparison.previous_report?.latest_market_price != null ? `₹${Number(comparison.previous_report.latest_market_price).toLocaleString('en-IN')}` : 'N/A'}</td>
                      <td className="tabular-nums">{comparison.next_report?.latest_market_price != null ? `₹${Number(comparison.next_report.latest_market_price).toLocaleString('en-IN')}` : 'N/A'}</td>
                    </tr>
                    <tr>
                      <td>Execution Status</td>
                      <td>{comparison.previous_report?.execution_status}</td>
                      <td>{comparison.next_report?.execution_status}</td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header">
                  <div className="card-title">
                    <CheckCircle2 size={15} color="var(--color-primary)" />
                    <span>Deterministic Classification &amp; Highlight Shifts</span>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '8px', marginBottom: '12px' }}>
                  {(comparison.classification_changes || []).map((c) => (
                    <div
                      key={c.agent}
                      style={{
                        padding: '8px 10px',
                        borderRadius: '4px',
                        border: `1px solid ${c.changed ? '#FDE68A' : 'var(--color-border-subtle)'}`,
                        backgroundColor: c.changed ? '#FFFBEB' : '#F8FAFC',
                      }}
                    >
                      <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>{c.label}</div>
                      <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '3px' }}>
                        {c.previous} → {c.next}
                      </div>
                      <div style={{ fontSize: '10px', color: c.changed ? '#B45309' : 'var(--color-text-muted)', marginTop: '2px' }}>
                        {c.changed ? 'Classification Shifted' : 'Unchanged'}
                      </div>
                    </div>
                  ))}
                </div>
                <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', lineHeight: 1.6, color: 'var(--color-text-primary)' }}>
                  {(comparison.summary_highlights || []).slice(0, 6).map((h, i) => (
                    <li key={i}>{h}</li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Bounded Score Visual Comparison */}
            {visualBars.length > 0 && (
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header">
                  <div className="card-title">
                    <ShieldAlert size={15} color="var(--color-primary)" />
                    <span>Bounded Score Comparison (0–100 Scale)</span>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
                  {visualBars.map((b) => (
                    <div key={b.key} style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                        <span style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-primary)' }}>{b.label}</span>
                        <span style={{ fontSize: '11.5px', fontWeight: 600, color: 'var(--color-primary)' }}>{b.delta}</span>
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginBottom: '3px' }}>
                        Baseline: <strong className="tabular-nums">{b.prev}</strong>
                      </div>
                      <div style={{ height: '7px', backgroundColor: '#E2E8F0', borderRadius: '4px', overflow: 'hidden', marginBottom: '6px' }}>
                        <div style={{ width: `${Math.max(0, Math.min(100, b.prev))}%`, height: '100%', backgroundColor: '#94A3B8' }} />
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginBottom: '3px' }}>
                        Subsequent: <strong className="tabular-nums">{b.next}</strong>
                      </div>
                      <div style={{ height: '7px', backgroundColor: '#E2E8F0', borderRadius: '4px', overflow: 'hidden' }}>
                        <div style={{ width: `${Math.max(0, Math.min(100, b.next))}%`, height: '100%', backgroundColor: '#285B9E' }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Quantitative Metric Delta Table */}
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <ArrowLeftRight size={15} color="var(--color-primary)" />
                  <span>Deterministic Metric Deltas ({filteredMetrics.length} rows)</span>
                </div>
                <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                  {[
                    { key: 'ALL', label: 'All Metrics' },
                    { key: 'CHANGED', label: 'Changed Only' },
                    { key: 'FUNDAMENTAL', label: 'Fundamental' },
                    { key: 'TECHNICAL', label: 'Technical' },
                    { key: 'NEWS_SENTIMENT', label: 'Sentiment' },
                    { key: 'RISK', label: 'Risk' },
                  ].map((f) => (
                    <button
                      key={f.key}
                      type="button"
                      onClick={() => setSectionFilter(f.key)}
                      className={`btn ${sectionFilter === f.key ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ fontSize: '11px', padding: '3px 8px' }}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ overflowX: 'auto' }}>
                <table className="enterprise-table" style={{ fontSize: '12px' }}>
                  <thead>
                    <tr>
                      <th>Module</th>
                      <th>Metric</th>
                      <th>Baseline</th>
                      <th>Subsequent</th>
                      <th>Delta</th>
                      <th>Assessment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredMetrics.map((m) => (
                      <tr key={m.metric_key}>
                        <td><span className="badge badge-neutral" style={{ fontSize: '10px' }}>{m.section}</span></td>
                        <td style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                          {m.label}
                          {(m.previous_provisional || m.next_provisional) && (
                            <span style={{ fontSize: '10px', color: '#B45309', marginLeft: '5px' }}>(Provisional)</span>
                          )}
                        </td>
                        <td className="tabular-nums">{m.previous_formatted}</td>
                        <td className="tabular-nums">{m.next_formatted}</td>
                        <td className="tabular-nums" style={{ fontWeight: 700 }} title={m.incompatibility_reason || ''}>
                          {m.availability_status === 'INCOMPATIBLE_BLOCKED' ? (
                            <span style={{ color: '#B45309', fontWeight: 600 }}>Not Comparable (Blocked)</span>
                          ) : (
                            m.delta_formatted
                          )}
                        </td>
                        <td><ToneBadge tone={m.direction_tone} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Data Availability & Conflict Changes + Analytical Note */}
            {(comparison.newly_available_metrics?.length > 0 || comparison.no_longer_available_metrics?.length > 0 || comparison.cross_agent_conflict_diff) && (
              <div className="enterprise-card" style={{ marginBottom: 0 }}>
                <div className="card-header">
                  <div className="card-title">
                    <Info size={15} color="var(--color-primary)" />
                    <span>Coverage &amp; Cross-Agent Conflict Changes</span>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '12px', fontSize: '12px' }}>
                  <div>
                    <strong>Newly Available Metrics:</strong>{' '}
                    {comparison.newly_available_metrics?.length > 0 ? comparison.newly_available_metrics.join(', ') : 'None'}
                  </div>
                  <div>
                    <strong>No Longer Available Metrics:</strong>{' '}
                    {comparison.no_longer_available_metrics?.length > 0 ? comparison.no_longer_available_metrics.join(', ') : 'None'}
                  </div>
                  <div>
                    <strong>Cross-Agent Conflicts:</strong>{' '}
                    {comparison.cross_agent_conflict_diff?.previous_count ?? 0} → {comparison.cross_agent_conflict_diff?.next_count ?? 0}
                    {comparison.cross_agent_conflict_diff?.added?.length > 0 ? ` (+${comparison.cross_agent_conflict_diff.added.length} added)` : ''}
                    {comparison.cross_agent_conflict_diff?.resolved?.length > 0 ? ` (-${comparison.cross_agent_conflict_diff.resolved.length} resolved)` : ''}
                  </div>
                </div>
                <div style={{ marginTop: '12px', paddingTop: '10px', borderTop: '1px solid var(--color-border-subtle)', fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                  {comparison.analytical_note}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </ErrorBoundary>
  );
}

export default CompareReports;
