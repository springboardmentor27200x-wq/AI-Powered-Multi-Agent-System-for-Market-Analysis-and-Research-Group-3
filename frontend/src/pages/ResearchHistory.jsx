import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStock } from '../context/StockContext';
import { api } from '../services/api';
import {
  History,
  Layers,
  PieChart,
  Activity,
  MessageSquare,
  ShieldAlert,
  RotateCw,
  ArrowRight,
  Download,
  ArrowLeftRight
} from 'lucide-react';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';

export function ResearchHistory() {
  const { selectStock } = useStock();
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [filterKind, setFilterKind] = useState('ALL');
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [downloadingWfId, setDownloadingWfId] = useState(null);
  const [compareSelection, setCompareSelection] = useState([]);
  const [error, setError] = useState(null);

  const loadHistory = async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentRes, wfRes] = await Promise.all([
        api.getResearchHistory({ limit: 50 }),
        api.listResearchWorkflows({ limit: 50 }),
      ]);
      const agentItems = (agentRes.items || []).map((it) => ({ ...it, entry_kind: 'AGENT', row_key: `agent-${it.id}` }));
      const wfItems = (wfRes.items || []).map((wf) => ({
        ...wf,
        id: wf.workflow_id,
        entry_kind: 'WORKFLOW',
        row_key: `wf-${wf.workflow_id}`,
        agent_name: 'COMPREHENSIVE_SUPERVISOR',
      }));
      const merged = [...wfItems, ...agentItems].sort(
        (a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
      );
      setItems(merged);
      setTotalCount((agentRes.total_count || 0) + (wfRes.total_count || 0));
    } catch (e) {
      setError(e.message || 'Failed to load research history');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleReopen = async (item) => {
    try {
      await selectStock(item.ticker, item.exchange, null, null, null, 'RESEARCH_HISTORY');
      if (item.entry_kind === 'WORKFLOW' || item.workflow_id) {
        navigate(`/app/comprehensive-research?workflow_id=${encodeURIComponent(item.workflow_id || item.id)}`);
        return;
      }
      const qs = item.id ? `?result_id=${encodeURIComponent(item.id)}` : '';
      if (item.agent_name === 'FUNDAMENTAL') {
        navigate(`/app/agents/fundamental${qs}`);
      } else if (item.agent_name === 'TECHNICAL') {
        navigate(`/app/agents/technical${qs}`);
      } else if (item.agent_name === 'NEWS_SENTIMENT') {
        navigate(`/app/agents/sentiment${qs}`);
      } else if (item.agent_name === 'RISK') {
        navigate(`/app/agents/risk${qs}`);
      } else {
        navigate('/app/overview');
      }
    } catch (e) {
      console.error('Failed to view research analysis:', e);
    }
  };

  const toggleCompareItem = (item) => {
    const wfId = item.workflow_id || item.id;
    setCompareSelection((prev) => {
      const exists = prev.some((x) => x.workflow_id === wfId);
      if (exists) {
        return prev.filter((x) => x.workflow_id !== wfId);
      }
      if (prev.length >= 2) {
        return [prev[1], { ...item, workflow_id: wfId }];
      }
      if (prev.length === 1 && prev[0].stock_id !== item.stock_id) {
        return [{ ...item, workflow_id: wfId }];
      }
      return [...prev, { ...item, workflow_id: wfId }];
    });
  };

  const handleLaunchCompare = () => {
    if (compareSelection.length !== 2) return;
    const sorted = [...compareSelection].sort(
      (a, b) => new Date(a.report_generated_at || a.created_at || 0).getTime() - new Date(b.report_generated_at || b.created_at || 0).getTime()
    );
    navigate(`/app/compare-reports?previous=${encodeURIComponent(sorted[0].workflow_id)}&next=${encodeURIComponent(sorted[1].workflow_id)}`);
  };

  const handleDownloadPdf = async (item) => {
    const wfId = item.workflow_id || item.id;
    if (!wfId || downloadingWfId) return;
    setDownloadingWfId(wfId);
    setError(null);
    try {
      const dateStr = (item.report_generated_at || item.completed_at || item.created_at || '').slice(0, 10) || 'report';
      const fallback = `EquityLens_${(item.ticker || 'EQUITY').toUpperCase()}_${dateStr}_${wfId}.pdf`;
      await api.downloadResearchWorkflowPdf(wfId, fallback);
    } catch (e) {
      setError(e.message || 'Failed to download PDF report.');
    } finally {
      setDownloadingWfId(null);
    }
  };

  const getAgentBadge = (item) => {
    const name = item.agent_name;
    if (name === 'COMPREHENSIVE_SUPERVISOR') {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 700, fontSize: '12px', color: 'var(--color-primary)' }}>
          <Layers size={14} color="var(--color-primary)" /> Comprehensive Report ({item.execution_status})
        </span>
      );
    }
    if (name === 'FUNDAMENTAL') {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 600, fontSize: '12px' }}>
          <PieChart size={14} color="var(--color-primary)" /> Fundamental
        </span>
      );
    }
    if (name === 'TECHNICAL') {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 600, fontSize: '12px' }}>
          <Activity size={14} color="var(--color-positive)" /> Technical
        </span>
      );
    }
    if (name === 'NEWS_SENTIMENT') {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 600, fontSize: '12px' }}>
          <MessageSquare size={14} color="#D97706" /> News & Sentiment
        </span>
      );
    }
    if (name === 'RISK') {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 600, fontSize: '12px' }}>
          <ShieldAlert size={14} color="var(--color-negative)" /> Risk Analysis
        </span>
      );
    }
    return <span>{name}</span>;
  };

  return (
    <ErrorBoundary fallbackTitle="Research History Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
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
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
              Your Research History
            </h1>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Saved equity analyses associated exclusively with your account. Reopen prior work instantaneously.
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            {['ALL', 'WORKFLOW', 'AGENT'].map((fk) => (
              <button
                key={fk}
                type="button"
                onClick={() => setFilterKind(fk)}
                className={`btn ${filterKind === fk ? 'btn-primary' : 'btn-secondary'}`}
                style={{ fontSize: '11px', padding: '4px 9px' }}
              >
                {fk === 'ALL' ? 'All History' : fk === 'WORKFLOW' ? 'Comprehensive' : 'Individual Agents'}
              </button>
            ))}
            <span className="badge badge-neutral" style={{ fontSize: '12px', fontWeight: 600 }}>
              {totalCount} Saved Analyses
            </span>
            <button
              type="button"
              onClick={() => navigate('/app/compare-reports')}
              className="btn btn-secondary"
              style={{ fontSize: '12px', padding: '4px 10px' }}
            >
              <ArrowLeftRight size={12} />
              <span>Compare Reports</span>
            </button>
            <button
              type="button"
              onClick={loadHistory}
              disabled={loading}
              className="btn btn-secondary"
              style={{ fontSize: '12px', padding: '4px 10px' }}
            >
              <RotateCw size={12} className={loading ? 'spin-animation' : ''} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {/* Beginner History Guide */}
        <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.history} compact />

        {compareSelection.length > 0 && (
          <div
            style={{
              padding: '10px 14px',
              backgroundColor: '#EFF6FF',
              border: '1px solid #BFDBFE',
              borderRadius: 'var(--radius-xs)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '10px',
              fontSize: '12.5px',
              color: '#1E3A8A',
            }}
          >
            <div>
              <strong>Compare Selection ({compareSelection.length}/2):</strong>{' '}
              {compareSelection.map((c) => `${c.ticker} (${c.workflow_id})`).join(' vs ')}
              {compareSelection.length === 1 && ' — Select one more persisted comprehensive report for the same company.'}
            </div>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
              <button
                type="button"
                onClick={() => setCompareSelection([])}
                className="btn btn-secondary"
                style={{ fontSize: '11.5px', padding: '4px 9px' }}
              >
                Clear
              </button>
              <button
                type="button"
                onClick={handleLaunchCompare}
                disabled={compareSelection.length !== 2}
                className="btn btn-primary"
                style={{ fontSize: '11.5px', padding: '4px 11px' }}
              >
                <ArrowLeftRight size={12} />
                <span>Compare Selected</span>
              </button>
            </div>
          </div>
        )}

        {error && (
          <div
            style={{
              padding: '12px 16px',
              backgroundColor: 'var(--color-negative-bg)',
              border: '1px solid var(--color-negative-subtle)',
              borderRadius: 'var(--radius-xs)',
              color: 'var(--color-negative)',
              fontSize: '13px'
            }}
          >
            {error}
          </div>
        )}

        {loading ? (
          <div className="enterprise-card" style={{ padding: '50px', textAlign: 'center', marginBottom: 0 }}>
            <div className="spin-animation" style={{ display: 'inline-block', marginBottom: '12px' }}>
              <RotateCw size={28} color="var(--color-primary)" />
            </div>
            <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
              Loading Saved Research...
            </div>
          </div>
        ) : items.length === 0 ? (
          <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center', marginBottom: 0 }}>
            <History size={36} color="var(--color-text-muted)" style={{ margin: '0 auto 12px' }} />
            <h3 style={{ fontSize: '15px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
              No Saved Research Yet
            </h3>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Select a company and run any research analysis to archive results to your workspace.
            </p>
          </div>
        ) : (
          <div className="enterprise-card" style={{ padding: 0, overflowX: 'auto', marginBottom: 0 }}>
            <table className="enterprise-table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th style={{ width: '36px' }} title="Select two persisted comprehensive reports for same company to compare">Cmp</th>
                  <th>Security</th>
                  <th>Report Type</th>
                  <th>Period</th>
                  <th>Status / Mode</th>
                  <th>Executive Summary</th>
                  <th>Generated</th>
                  <th style={{ textAlign: 'right' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {items
                  .filter((it) => filterKind === 'ALL' || it.entry_kind === filterKind)
                  .map((item) => {
                  const isWorkflowEligible =
                    item.entry_kind === 'WORKFLOW' &&
                    item.is_report_persisted &&
                    (item.execution_status === 'COMPLETED' || item.execution_status === 'PARTIAL');
                  const itemWfId = item.workflow_id || item.id;
                  const isChecked = compareSelection.some((c) => c.workflow_id === itemWfId);
                  const differentCompanyLocked =
                    compareSelection.length === 1 && !isChecked && compareSelection[0].stock_id !== item.stock_id;
                  return (
                  <tr key={item.row_key || item.id}>
                    <td>
                      {isWorkflowEligible ? (
                        <input
                          type="checkbox"
                          checked={isChecked}
                          disabled={differentCompanyLocked}
                          onChange={() => toggleCompareItem(item)}
                          title={
                            differentCompanyLocked
                              ? 'Select another persisted report for the same company'
                              : 'Select report for side-by-side historical comparison'
                          }
                          aria-label={`Select report ${itemWfId} for comparison`}
                        />
                      ) : (
                        <span style={{ color: 'var(--color-text-muted)', fontSize: '11px' }}>—</span>
                      )}
                    </td>
                    <td>
                      <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                        {item.company_name}
                      </div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                        {item.ticker} ({item.exchange})
                      </div>
                    </td>
                    <td>{getAgentBadge(item)}</td>
                    <td style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)' }}>
                      {(item.analysis_period || '1y').toUpperCase()}
                    </td>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', alignItems: 'flex-start' }}>
                        {item.ai_available ? (
                          <span className="badge badge-success" style={{ fontSize: '11px' }}>
                            AI Summary
                          </span>
                        ) : (
                          <span className="badge badge-neutral" style={{ fontSize: '11px' }}>
                            Deterministic
                          </span>
                        )}
                        {item.entry_kind === 'WORKFLOW' && item.is_report_persisted && (
                          <span style={{ fontSize: '10px', color: 'var(--color-positive)', fontWeight: 600 }}>
                            Saved in DB
                          </span>
                        )}
                      </div>
                    </td>
                    <td style={{ maxWidth: '185px' }}>
                      <div
                        style={{
                          fontSize: '12px',
                          color: 'var(--color-text-primary)',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap'
                        }}
                        title={item.summary}
                      >
                        {item.summary || 'Analytical synthesis recorded.'}
                      </div>
                    </td>
                    <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                      <div>
                        {(item.report_generated_at || item.created_at)
                          ? new Date(item.report_generated_at || item.created_at).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
                          : 'N/A'}
                      </div>
                      {item.execution_duration_ms != null && (
                        <div style={{ fontSize: '10px', color: 'var(--color-text-muted)' }}>
                          {(item.execution_duration_ms / 1000).toFixed(1)}s
                        </div>
                      )}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', flexWrap: 'wrap', gap: '4px', alignItems: 'center', justifyContent: 'flex-end' }}>
                        {isWorkflowEligible && (
                          <button
                            type="button"
                            onClick={() => navigate(`/app/compare-reports?next=${encodeURIComponent(itemWfId)}`)}
                            className="btn btn-secondary"
                            style={{ padding: '4px 8px', fontSize: '11.5px', gap: '4px' }}
                            title="Compare this report against another snapshot for this company"
                          >
                            <ArrowLeftRight size={11} />
                            <span>Compare</span>
                          </button>
                        )}
                        {item.entry_kind === 'WORKFLOW' && item.is_report_persisted && (
                          <button
                            type="button"
                            onClick={() => handleDownloadPdf(item)}
                            disabled={Boolean(downloadingWfId)}
                            className="btn btn-secondary"
                            style={{ padding: '4px 9px', fontSize: '12px', gap: '4px' }}
                          >
                            <Download size={12} />
                            <span>{downloadingWfId === (item.workflow_id || item.id) ? 'Generating...' : 'Download PDF'}</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleReopen(item)}
                          className="btn btn-primary"
                          style={{ padding: '4px 10px', fontSize: '12px', gap: '4px' }}
                        >
                          <span>Open Report</span>
                          <ArrowRight size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </ErrorBoundary>
  );
}

export default ResearchHistory;
