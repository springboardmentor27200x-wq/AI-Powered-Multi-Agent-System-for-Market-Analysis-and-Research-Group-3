import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import {
  Layers,
  Play,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Clock,
  ChevronDown,
  ChevronUp,
  PieChart,
  Activity,
  MessageSquare,
  ShieldAlert,
  FileText,
  ExternalLink,
  Info,
  Download,
  ArrowLeftRight
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';
import { AskCopilotButton } from '../components/common/AskCopilotButton';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard, TopicExplorerStrip } from '../components/education/ProgressiveDisclosureCard';
import { PAGE_GUIDANCE } from '../data/financialEducation';
import { ExecutionObservatoryPanel } from '../components/research/ExecutionObservatoryPanel';
import { EvidenceQualityCentre } from '../components/research/EvidenceQualityCentre';

const TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'INTERRUPTED']);

function getStatusBadge(status, cacheReused = false) {
  if (cacheReused) {
    return { label: 'Cached Result', cls: 'badge badge-primary' };
  }
  const s = String(status || 'PENDING').toUpperCase();
  if (s === 'COMPLETED') return { label: 'Completed', cls: 'badge badge-success' };
  if (s === 'FALLBACK') return { label: 'Deterministic Fallback', cls: 'badge badge-warning' };
  if (s === 'INSUFFICIENT_DATA') return { label: 'Insufficient Data', cls: 'badge badge-warning' };
  if (s === 'PARTIAL') return { label: 'Partial Completion', cls: 'badge badge-warning' };
  if (s === 'FAILED' || s === 'INTERRUPTED') return { label: s, cls: 'badge badge-danger' };
  if (s === 'RUNNING') return { label: 'Running', cls: 'badge badge-primary' };
  return { label: 'Pending', cls: 'badge badge-neutral' };
}

function renderGroundedStatement(item, idx, onNavigateEvidence = null) {
  if (item && typeof item === 'object' && 'text' in item) {
    const ids = Array.isArray(item.evidence_ids) ? item.evidence_ids : [];
    return (
      <li key={idx} style={{ marginBottom: '6px' }}>
        <span>{item.text}</span>
        {ids.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '3px' }}>
            {ids.map((eid) => (
              <button
                key={eid}
                type="button"
                onClick={() => onNavigateEvidence && onNavigateEvidence(eid)}
                title="Jump to supporting evidence"
                style={{
                  fontSize: '10px',
                  fontFamily: 'monospace',
                  padding: '1px 6px',
                  borderRadius: '3px',
                  border: '1px solid rgba(15, 23, 42, 0.14)',
                  backgroundColor: 'rgba(15, 23, 42, 0.05)',
                  color: 'var(--color-text-secondary)',
                  cursor: onNavigateEvidence ? 'pointer' : 'default',
                }}
              >
                {eid}
              </button>
            ))}
          </div>
        )}
      </li>
    );
  }
  return (
    <li key={idx} style={{ marginBottom: '4px' }}>
      {String(item)}
    </li>
  );
}

export function ComprehensiveResearch() {
  const { selectedStock, setSelectedStock } = useStock();
  const { syncPageContext } = useCopilotContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const workflowIdParam = searchParams.get('workflow_id');

  const [analysisPeriod, setAnalysisPeriod] = useState('1y');
  const [workflow, setWorkflow] = useState(null);
  const [resolutionInfo, setResolutionInfo] = useState(null);
  const [autoGenerateEnabled, setAutoGenerateEnabled] = useState(() => {
    try {
      return localStorage.getItem('equitylens_auto_comprehensive') !== 'false';
    } catch {
      return true;
    }
  });
  const [loading, setLoading] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [error, setError] = useState(null);
  const resolveSeqRef = useRef(0);
  const fetchSeqRef = useRef(0);
  const attemptedRefreshKeysRef = useRef(new Set());
  const isMountedRef = useRef(true);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);
  const [expandedSections, setExpandedSections] = useState({
    FUNDAMENTAL: false,
    TECHNICAL: false,
    NEWS_SENTIMENT: false,
    RISK: false,
  });
  const [highlightedTarget, setHighlightedTarget] = useState(null);

  const handleNavigateEvidence = useCallback((eid) => {
    if (!eid) return;
    setHighlightedTarget(eid);
    const idLower = String(eid).toLowerCase();

    let targetElId = null;
    if (idLower.startsWith('conflict:')) {
      targetElId = 'section-cross-agent-conflicts';
    } else if (idLower.startsWith('limitation:')) {
      targetElId = 'section-evidence-centre';
    } else if (idLower.startsWith('metric:') || idLower.startsWith('classification:')) {
      const mName = idLower.split(':')[1] || '';
      if (['rsi_14', 'macd', 'macd_signal', 'sma_20', 'sma_50', 'sma_200', 'close', 'technical'].some((k) => mName.includes(k))) {
        setExpandedSections((prev) => ({ ...prev, TECHNICAL: true }));
        targetElId = 'specialist-card-TECHNICAL';
      } else if (['sentiment', 'article', 'news'].some((k) => mName.includes(k))) {
        setExpandedSections((prev) => ({ ...prev, NEWS_SENTIMENT: true }));
        targetElId = 'specialist-card-NEWS_SENTIMENT';
      } else if (['risk', 'volatility', 'drawdown', 'var_95'].some((k) => mName.includes(k))) {
        setExpandedSections((prev) => ({ ...prev, RISK: true }));
        targetElId = 'specialist-card-RISK';
      } else {
        setExpandedSections((prev) => ({ ...prev, FUNDAMENTAL: true }));
        targetElId = 'specialist-card-FUNDAMENTAL';
      }
    } else {
      targetElId = 'section-evidence-centre';
    }

    if (targetElId) {
      setTimeout(() => {
        const el = document.getElementById(targetElId);
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 120);
    }
  }, []);

  const jumpToSection = (sectionId, expandAgentKey = null) => {
    if (expandAgentKey) {
      setExpandedSections((prev) => ({ ...prev, [expandAgentKey]: true }));
    }
    setTimeout(() => {
      const el = document.getElementById(sectionId);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }, expandAgentKey ? 100 : 20);
  };

  const submitGuardRef = useRef(false);
  const pollTimerRef = useRef(null);
  const prevStockIdRef = useRef(selectedStock?.id);
  const activeStockIdRef = useRef(selectedStock?.id);
  activeStockIdRef.current = selectedStock?.id;
  const activeWorkflowParamRef = useRef(workflowIdParam);
  activeWorkflowParamRef.current = workflowIdParam;

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const fetchWorkflow = useCallback(async (wfId, silent = false) => {
    if (!wfId) return null;
    const reqId = ++fetchSeqRef.current;
    if (!silent) setLoading(true);
    try {
      const res = await api.getResearchWorkflow(wfId);
      if (
        !isMountedRef.current ||
        reqId !== fetchSeqRef.current ||
        (activeWorkflowParamRef.current && activeWorkflowParamRef.current !== wfId)
      ) {
        return null;
      }
      setWorkflow(res);
      setError(null);
      if (TERMINAL_STATUSES.has(String(res.execution_status || '').toUpperCase())) {
        stopPolling();
      }
      return res;
    } catch (err) {
      if (
        !isMountedRef.current ||
        reqId !== fetchSeqRef.current ||
        (activeWorkflowParamRef.current && activeWorkflowParamRef.current !== wfId)
      ) {
        return null;
      }
      setError(err.message || 'Failed to load comprehensive research workflow');
      stopPolling();
      return null;
    } finally {
      if (!silent && isMountedRef.current && reqId === fetchSeqRef.current) {
        setLoading(false);
      }
    }
  }, [stopPolling]);

  useEffect(() => {
    stopPolling();
    // Invalidate any in-flight historical fetches whenever route workflow_id or stock changes
    fetchSeqRef.current += 1;

    // If user switches active company mid-page while viewing another company's workflow_id, clear stale query param
    const prevStockId = prevStockIdRef.current;
    prevStockIdRef.current = selectedStock?.id;
    if (
      prevStockId &&
      selectedStock?.id &&
      prevStockId !== selectedStock.id &&
      workflowIdParam &&
      workflow?.stock_id !== selectedStock.id
    ) {
      setWorkflow(null);
      setResolutionInfo(null);
      setError(null);
      setSearchParams({}, { replace: true });
      return () => {};
    }

    if (workflowIdParam) {
      let active = true;
      fetchWorkflow(workflowIdParam, false).then((res) => {
        if (!active || !res) return;
        const st = String(res.execution_status || '').toUpperCase();
        if (!TERMINAL_STATUSES.has(st)) {
          pollTimerRef.current = setInterval(() => {
            fetchWorkflow(workflowIdParam, true);
          }, 1200);
        }
      });
      return () => {
        active = false;
        stopPolling();
      };
    }

    // No workflow_id in URL: read-only GET resolution, followed by optional CSRF-protected POST initiation/refresh
    setWorkflow(null);
    setResolutionInfo(null);
    setError(null);
    if (!selectedStock?.id) {
      setLoading(false);
      return () => {};
    }

    const targetStockId = selectedStock.id;
    const seq = ++resolveSeqRef.current;
    let active = true;
    const isStaleResolve = () =>
      !active || !isMountedRef.current || seq !== resolveSeqRef.current || activeStockIdRef.current !== targetStockId;

    const runResolveFlow = async () => {
      setLoading(true);
      try {
        let res = await api.resolveResearchWorkflow({
          stockId: targetStockId,
          analysisPeriod,
          autoInitiate: autoGenerateEnabled,
        });
        if (isStaleResolve()) return;

        // If storage TTL expired on unchanged evidence, trigger at most one authorized POST refresh per stock/period
        const refreshKey = `${targetStockId}::${analysisPeriod}`;
        if (
          res?.resolution_status === 'CACHE_STALE' &&
          autoGenerateEnabled &&
          res?.refresh_recommended &&
          !attemptedRefreshKeysRef.current.has(refreshKey)
        ) {
          attemptedRefreshKeysRef.current.add(refreshKey);
          if (res?.workflow) {
            setWorkflow(res.workflow);
            setResolutionInfo(res);
          }
          try {
            await api.triggerRefresh(targetStockId, {
              refreshMarketData: true,
              refreshNews: true,
              refreshDocuments: false,
              historicalPeriod: analysisPeriod,
            });
            if (isStaleResolve()) return;
            res = await api.resolveResearchWorkflow({
              stockId: targetStockId,
              analysisPeriod,
              autoInitiate: autoGenerateEnabled,
            });
            if (isStaleResolve()) return;
          } catch {
            // Keep previously preserved CACHE_STALE report without looping refresh
          }
        }

        setResolutionInfo(res || null);
        const rStat = res?.resolution_status;
        if (rStat === 'NEEDS_INITIATION' && autoGenerateEnabled) {
          const idemKey = `auto-res-${targetStockId}-${analysisPeriod}`;
          const started = await api.startResearchWorkflow({
            stockId: targetStockId,
            analysisPeriod,
            forceRefresh: false,
            autoResolve: true,
            idempotencyKey: idemKey,
          });
          if (isStaleResolve()) return;
          setWorkflow(started);
          const startedStatus = String(started?.execution_status || '').toUpperCase();
          if (started?.workflow_id && !TERMINAL_STATUSES.has(startedStatus)) {
            setSearchParams({ workflow_id: started.workflow_id }, { replace: true });
          } else {
            setLoading(false);
          }
          return;
        }

        const wf = res?.workflow || null;
        if (wf?.workflow_id) {
          setWorkflow(wf);
          const st = String(wf.execution_status || '').toUpperCase();
          if (!TERMINAL_STATUSES.has(st)) {
            setSearchParams({ workflow_id: wf.workflow_id }, { replace: true });
          } else {
            setLoading(false);
          }
        } else {
          setLoading(false);
        }
      } catch (err) {
        if (!isStaleResolve()) {
          setError(err?.message || 'Failed to resolve comprehensive research state.');
          setLoading(false);
        }
      }
    };

    runResolveFlow();

    return () => {
      active = false;
    };
  }, [workflowIdParam, selectedStock?.id, analysisPeriod, autoGenerateEnabled, fetchWorkflow, stopPolling, setSearchParams]);

  const handleStartWorkflow = async (forceRefresh = false) => {
    const targetStock = workflow?.stock_id
      ? { id: workflow.stock_id, name: workflow.company_name, ticker: workflow.ticker, exchange: workflow.exchange }
      : selectedStock;
    if (!targetStock?.id || submitGuardRef.current || isStarting) return;

    const currentStatus = String(workflow?.execution_status || '').toUpperCase();
    if (forceRefresh && currentStatus && !TERMINAL_STATUSES.has(currentStatus)) {
      return;
    }

    submitGuardRef.current = true;
    setIsStarting(true);
    setError(null);

    try {
      const idemKey =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? `wf-${targetStock.id}-${crypto.randomUUID()}`
          : `wf-${targetStock.id}-${Date.now()}-${Math.random().toString(16).slice(2)}`;

      if (targetStock.id !== selectedStock?.id && targetStock.ticker) {
        setSelectedStock(targetStock);
      }

      const started = await api.startResearchWorkflow({
        stockId: targetStock.id,
        analysisPeriod,
        forceRefresh,
        idempotencyKey: idemKey,
      });
      setResolutionInfo(null);
      setWorkflow(started);
      setSearchParams({ workflow_id: started.workflow_id }, { replace: true });
    } catch (err) {
      setError(err.message || 'Failed to initiate comprehensive research workflow');
    } finally {
      setIsStarting(false);
      submitGuardRef.current = false;
    }
  };

  const handleDownloadPdf = async () => {
    if (!workflow?.workflow_id || downloadingPdf) return;
    setDownloadingPdf(true);
    setError(null);
    try {
      const dateStr = (workflow.report_generated_at || workflow.completed_at || '').slice(0, 10) || 'report';
      const fallback = `EquityLens_${(activeStock?.ticker || 'EQUITY').toUpperCase()}_${dateStr}_${workflow.workflow_id}.pdf`;
      await api.downloadResearchWorkflowPdf(workflow.workflow_id, fallback);
    } catch (err) {
      setError(err.message || 'Failed to export consolidated PDF report.');
    } finally {
      setDownloadingPdf(false);
    }
  };

  const activeStock = workflow?.stock_id
    ? {
        id: workflow.stock_id,
        name: workflow.company_name || selectedStock?.name,
        ticker: workflow.ticker || selectedStock?.ticker,
        exchange: workflow.exchange || selectedStock?.exchange,
      }
    : selectedStock;

  useEffect(() => {
    syncPageContext({
      stockId: activeStock?.id ?? null,
      stockTicker: activeStock?.ticker ?? null,
      stockExchange: activeStock?.exchange ?? null,
      analysisPeriod: workflow?.analysis_period || analysisPeriod || '1y',
      workflowId: workflow?.workflow_id || workflowIdParam || null,
      resultId: null,
      isHistorical: Boolean(workflowIdParam || workflow?.workflow_id),
    });
  }, [
    activeStock?.id,
    activeStock?.ticker,
    activeStock?.exchange,
    workflow?.analysis_period,
    workflow?.workflow_id,
    analysisPeriod,
    workflowIdParam,
    syncPageContext,
  ]);

  if (!workflowIdParam && !activeStock) {
    return (
      <div className="enterprise-card" style={{ padding: '44px', textAlign: 'center' }}>
        <Layers size={36} color="var(--color-primary)" style={{ margin: '0 auto 12px' }} />
        <h3 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
          No Company Selected
        </h3>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px' }}>
          Select an equity from Stock Explorer or the top bar to launch a coordinated LangGraph Comprehensive Research workflow.
        </p>
      </div>
    );
  }

  const wfStatus = String(workflow?.execution_status || '').toUpperCase();
  const isActive = wfStatus === 'PENDING' || wfStatus === 'RUNNING';
  const agentStatuses = workflow?.agent_execution_statuses || {};
  const report = workflow?.consolidated_report || null;
  const conflicts = workflow?.detected_conflicts || [];
  const linkedIds = workflow?.linked_result_ids || {};

  const specialistMeta = [
    {
      key: 'FUNDAMENTAL',
      title: 'Fundamental Analysis',
      icon: PieChart,
      route: '/app/agents/fundamental',
      verdict: report?.fundamental_analysis?.verdict,
      metricText:
        report?.fundamental_analysis?.score_100 != null
          ? `Score: ${report.fundamental_analysis.score_100}/100`
          : null,
      aiAvail: agentStatuses.FUNDAMENTAL?.ai_available,
    },
    {
      key: 'TECHNICAL',
      title: 'Technical Analysis',
      icon: Activity,
      route: '/app/agents/technical',
      verdict: report?.technical_analysis?.bias,
      metricText:
        report?.technical_analysis?.indicators?.rsi_14 != null
          ? `RSI 14: ${report.technical_analysis.indicators.rsi_14}`
          : null,
      aiAvail: agentStatuses.TECHNICAL?.ai_available,
    },
    {
      key: 'NEWS_SENTIMENT',
      title: 'News & Sentiment',
      icon: MessageSquare,
      route: '/app/agents/sentiment',
      verdict: report?.news_and_sentiment_analysis?.overall_sentiment,
      metricText:
        report?.news_and_sentiment_analysis?.sentiment_score != null
          ? `Score: ${Number(report.news_and_sentiment_analysis.sentiment_score).toFixed(2)}`
          : null,
      aiAvail: agentStatuses.NEWS_SENTIMENT?.ai_available,
    },
    {
      key: 'RISK',
      title: 'Risk Assessment',
      icon: ShieldAlert,
      route: '/app/agents/risk',
      verdict: report?.risk_assessment?.risk_level,
      metricText:
        report?.risk_assessment?.risk_score != null
          ? `Risk Score: ${report.risk_assessment.risk_score}/100`
          : null,
      aiAvail: agentStatuses.RISK?.ai_available,
    },
  ];

  const toggleExpand = (k) => {
    setExpandedSections((prev) => ({ ...prev, [k]: !prev[k] }));
  };

  return (
    <ErrorBoundary fallbackTitle="Comprehensive Research Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Header & Workflow Controls */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '14px',
            marginBottom: 0
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                {activeStock?.name || 'Comprehensive Equity Research'}
              </h1>
              {activeStock?.ticker && (
                <span className="badge badge-primary">
                  {activeStock.exchange}: {activeStock.ticker}
                </span>
              )}
              {workflow?.workflow_id && (
                <span className={getStatusBadge(wfStatus).cls} style={{ fontSize: '11px', fontWeight: 600 }}>
                  {wfStatus}
                </span>
              )}
              {workflow?.is_report_persisted && (
                <span className="badge badge-success" style={{ fontSize: '11px', fontWeight: 600 }}>
                  Saved to Research History
                </span>
              )}
            </div>
            <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Coordinated Multi-Agent Equity Research Report
              {report?.company_and_context?.latest_market_price != null && (
                <>
                  {' • '}Latest Close: <strong className="tabular-nums">₹{Number(report.company_and_context.latest_market_price).toLocaleString('en-IN')}</strong>
                  {report.company_and_context.latest_price_date && ` (${report.company_and_context.latest_price_date})`}
                </>
              )}
              {workflow?.analysis_period && ` • Horizon: ${workflow.analysis_period.toUpperCase()}`}
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            {!workflowIdParam && (
              <label
                style={{
                  fontSize: '11.5px',
                  color: 'var(--color-text-secondary)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  cursor: 'pointer',
                  padding: '4px 8px',
                  borderRadius: 'var(--radius-xs)',
                  border: '1px solid var(--color-border-subtle)',
                  backgroundColor: '#F8FAFC',
                }}
                title="Automatically initiate a coordinated workflow when no fresh persisted report matches the active security"
              >
                <input
                  type="checkbox"
                  checked={autoGenerateEnabled}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setAutoGenerateEnabled(checked);
                    try {
                      localStorage.setItem('equitylens_auto_comprehensive', String(checked));
                    } catch {}
                  }}
                />
                <span>Auto-Generate</span>
              </label>
            )}
            <label style={{ fontSize: '12px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span>Horizon:</span>
              <select
                value={analysisPeriod}
                onChange={(e) => setAnalysisPeriod(e.target.value)}
                disabled={isActive || isStarting}
                style={{
                  padding: '5px 8px',
                  fontSize: '12px',
                  borderRadius: 'var(--radius-xs)',
                  border: '1px solid var(--color-border)',
                  backgroundColor: '#FFFFFF'
                }}
              >
                <option value="3mo">3 Months</option>
                <option value="6mo">6 Months</option>
                <option value="1y">1 Year (Standard)</option>
                <option value="2y">2 Years</option>
                <option value="5y">5 Years</option>
              </select>
            </label>

            {!workflow ? (
              <button
                type="button"
                onClick={() => handleStartWorkflow(false)}
                disabled={isStarting || loading}
                className="btn btn-primary"
                style={{ fontSize: '12px' }}
              >
                <Play size={13} />
                <span>{isStarting ? 'Starting Workflow...' : 'Generate Comprehensive Research'}</span>
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => handleStartWorkflow(false)}
                  disabled={isStarting || isActive}
                  className="btn btn-secondary"
                  style={{ fontSize: '12px' }}
                >
                  <Play size={12} />
                  <span>Generate Comprehensive Research</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleStartWorkflow(true)}
                  disabled={isStarting || isActive}
                  className="btn btn-primary"
                  style={{ fontSize: '12px' }}
                >
                  <RefreshCw size={12} className={isActive ? 'spin-animation' : ''} />
                  <span>{isActive ? 'Workflow Running...' : 'Run Fresh Research'}</span>
                </button>
                {workflow?.is_report_persisted && report && (wfStatus === 'COMPLETED' || wfStatus === 'PARTIAL') && (
                  <>
                    <Link
                      to={`/app/compare-reports?next=${encodeURIComponent(workflow.workflow_id)}`}
                      className="btn btn-secondary"
                      style={{ fontSize: '12px', textDecoration: 'none' }}
                    >
                      <ArrowLeftRight size={12} />
                      <span>Compare Reports</span>
                    </Link>
                    <button
                      type="button"
                      onClick={handleDownloadPdf}
                      disabled={downloadingPdf}
                      className="btn btn-secondary"
                      style={{ fontSize: '12px' }}
                    >
                      <Download size={12} />
                      <span>{downloadingPdf ? 'Generating PDF...' : 'Download PDF'}</span>
                    </button>
                  </>
                )}
              </>
            )}
          </div>
        </div>

        {/* Beginner Report Reading Guide */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <ProgressiveDisclosureCard guidance={PAGE_GUIDANCE.comprehensive} compact />
          <TopicExplorerStrip
            topicIds={['roe', 'rsi', 'sentiment_score', 'risk_classification']}
            heading="How to Read This Report"
          />
        </div>

        {wfStatus === 'PARTIAL' && workflow?.is_report_persisted && (
          <div
            role="status"
            style={{
              padding: '10px 14px',
              backgroundColor: '#FFFBEB',
              border: '1px solid #FDE68A',
              borderRadius: 'var(--radius-xs)',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              color: '#92400E',
              fontSize: '12.5px',
            }}
          >
            <AlertTriangle size={15} />
            <span><strong>Partial Completion Notice:</strong> One or more specialist modules reported incomplete data. Review Evidence &amp; Limitations below before relying on this report.</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            style={{
              padding: '12px 16px',
              backgroundColor: 'var(--color-negative-bg)',
              border: '1px solid var(--color-negative-subtle)',
              borderRadius: 'var(--radius-xs)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '10px',
              color: 'var(--color-negative)',
              fontSize: '13px'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <AlertCircle size={16} />
              <span>{error}</span>
            </div>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ fontSize: '11.5px', padding: '4px 10px' }}
                onClick={() => triggerWorkflow(false)}
              >
                Retry
              </button>
              <Link to="/app/research-history" className="btn btn-secondary" style={{ fontSize: '11.5px', padding: '4px 10px', textDecoration: 'none' }}>
                Saved Reports
              </Link>
              <Link to="/app/overview" className="btn btn-secondary" style={{ fontSize: '11.5px', padding: '4px 10px', textDecoration: 'none' }}>
                Overview
              </Link>
            </div>
          </div>
        )}

        {/* Historical Snapshot, Cache-Reuse, or Cache-Stale Banner when viewing a persisted saved report */}
        {workflow?.is_report_persisted && TERMINAL_STATUSES.has(wfStatus) && (
          <div
            style={{
              padding: '10px 14px',
              backgroundColor:
                resolutionInfo?.resolution_status === 'CACHE_STALE'
                  ? '#FFFBEB'
                  : resolutionInfo?.resolution_status === 'CACHED_VALID'
                  ? '#F0F9FF'
                  : '#F8FAFC',
              border:
                resolutionInfo?.resolution_status === 'CACHE_STALE'
                  ? '1px solid #FDE68A'
                  : resolutionInfo?.resolution_status === 'CACHED_VALID'
                  ? '1px solid #BAE6FD'
                  : '1px solid var(--color-border)',
              borderRadius: 'var(--radius-xs)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '10px',
              fontSize: '12px',
              color: resolutionInfo?.resolution_status === 'CACHE_STALE' ? '#92400E' : 'var(--color-text-secondary)',
            }}
          >
            <div>
              <strong style={{ color: resolutionInfo?.resolution_status === 'CACHE_STALE' ? '#92400E' : 'var(--color-text-primary)' }}>
                {resolutionInfo?.resolution_status === 'CACHE_STALE'
                  ? 'Stale Data Notice — Showing Preserved Report'
                  : resolutionInfo?.resolution_status === 'CACHED_VALID'
                  ? 'Cached Consolidated Report Reused (0 AI Calls)'
                  : 'Saved Consolidated Report Snapshot'}
              </strong>
              {resolutionInfo?.resolution_status === 'CACHE_STALE' && resolutionInfo?.message && (
                <span> ({resolutionInfo.message})</span>
              )}
              {' • '}Generated:{' '}
              {workflow.report_generated_at || workflow.completed_at
                ? new Date(workflow.report_generated_at || workflow.completed_at).toLocaleString('en-IN')
                : 'Recorded'}
              {workflow.execution_duration_ms != null && ` • Runtime: ${(workflow.execution_duration_ms / 1000).toFixed(1)}s`}
            </div>
            <Link to="/app/research-history" style={{ color: 'var(--color-primary)', fontWeight: 600, textDecoration: 'none' }}>
              View All Saved Reports →
            </Link>
          </div>
        )}

        {/* Live Progressive Execution Pipeline (automatically shown while running or if terminal report is absent) */}
        {workflow && (!report || isActive) && (() => {
          const ns = workflow.node_statuses || {};
          const pipelineStages = [
            { label: '1. Checking stored data', nodeKey: 'validate_request' },
            { label: '2. Preparing evidence', nodeKey: 'capture_shared_snapshot', altKey: 'prepare_data' },
            { label: '3. Fundamental analysis', nodeKey: 'fundamental_node', agentKey: 'FUNDAMENTAL' },
            { label: '4. Technical analysis', nodeKey: 'technical_node', agentKey: 'TECHNICAL' },
            { label: '5. News & sentiment', nodeKey: 'news_sentiment_node', agentKey: 'NEWS_SENTIMENT' },
            { label: '6. Risk & divergence audit', nodeKey: 'risk_analysis', agentKey: 'RISK' },
            { label: '7. Supervisor synthesis', nodeKey: 'supervisor_synthesis' },
            { label: '8. Grounding validation', nodeKey: 'validate_report' },
            { label: '9. Report persistence', nodeKey: 'persist_report' },
          ];
          return (
          <div className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header">
              <div className="card-title">
                <Clock size={15} color="var(--color-primary)" className={isActive ? 'spin-animation' : ''} />
                <span>Research Workflow Execution Progress</span>
              </div>
              <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
                Status: <strong>{wfStatus}</strong>
                {resolutionInfo?.resolution_status === 'IN_FLIGHT_RECONNECTED' && ' (Reconnected to active run)'}
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '8px', marginBottom: '14px' }}>
              {pipelineStages.map((stg) => {
                const rawMeta = stg.agentKey
                  ? (agentStatuses[stg.agentKey] || ns[stg.nodeKey])
                  : (ns[stg.nodeKey] || (stg.altKey ? ns[stg.altKey] : null));
                const stUpper = String(rawMeta?.status || 'PENDING').toUpperCase();
                const isDone = stUpper === 'COMPLETED' || stUpper === 'FALLBACK' || stUpper === 'INSUFFICIENT_DATA';
                const isRun = stUpper === 'RUNNING';
                const isFail = stUpper === 'FAILED' || stUpper === 'INTERRUPTED';
                const elapsedMs = rawMeta?.elapsed_ms;
                return (
                  <div
                    key={stg.nodeKey}
                    style={{
                      padding: '8px 10px',
                      borderRadius: 'var(--radius-xs)',
                      border: `1px solid ${isRun ? 'var(--color-primary)' : isDone ? '#BBF7D0' : isFail ? '#FECACA' : 'var(--color-border-subtle)'}`,
                      backgroundColor: isRun ? '#EFF6FF' : isDone ? '#F0FDF4' : isFail ? '#FEF2F2' : '#F8FAFC',
                      fontSize: '11.5px',
                    }}
                  >
                    <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>{stg.label}</div>
                    <div style={{ marginTop: '3px', fontSize: '10.5px', color: isFail ? '#B91C1C' : isRun ? '#1D4ED8' : isDone ? '#15803D' : 'var(--color-text-muted)' }}>
                      {stUpper}
                      {elapsedMs != null ? ` (${(elapsedMs / 1000).toFixed(1)}s)` : ''}
                    </div>
                  </div>
                );
              })}
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
              {specialistMeta.map((sp) => {
                const Icon = sp.icon;
                const stObj = agentStatuses[sp.key] || { status: 'PENDING', cache_reused: false };
                const badge = getStatusBadge(stObj.status, stObj.cache_reused);
                const rid = linkedIds[sp.key] || stObj.result_id;
                return (
                  <div
                    key={sp.key}
                    style={{
                      padding: '12px 14px',
                      borderRadius: 'var(--radius-xs)',
                      border: '1px solid var(--color-border-subtle)',
                      backgroundColor: '#F8FAFC',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px'
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontWeight: 700, fontSize: '13px' }}>
                        <Icon size={15} color="var(--color-primary)" />
                        {sp.title}
                      </span>
                      <span className={badge.cls} style={{ fontSize: '10px' }}>
                        {badge.label}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                      <span>{stObj.status === 'FALLBACK' ? 'Deterministic Mode' : stObj.ai_available ? 'Gemini Interpreted' : stObj.status}</span>
                      {rid && (
                        <Link
                          to={`${sp.route}?result_id=${encodeURIComponent(rid)}`}
                          style={{ color: 'var(--color-primary)', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '3px', fontWeight: 600 }}
                        >
                          Snapshot #{rid} <ExternalLink size={10} />
                        </Link>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          );
        })()}

        {/* Loading State before first workflow exists */}
        {loading && !workflow && (
          <div className="enterprise-card" style={{ padding: '48px', textAlign: 'center', marginBottom: 0 }}>
            <RefreshCw size={26} color="var(--color-primary)" className="spin-animation" style={{ marginBottom: '10px' }} />
            <div style={{ fontSize: '14px', fontWeight: 600 }}>Loading Comprehensive Research State...</div>
          </div>
        )}

        {/* Prompt state when no saved workflow yet for active company */}
        {!loading && !workflow && activeStock && (
          <div className="enterprise-card" style={{ padding: '36px', textAlign: 'center', marginBottom: 0 }}>
            <Layers size={32} color="var(--color-primary)" style={{ margin: '0 auto 10px' }} />
            <h3 style={{ fontSize: '16px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
              Ready to Run Coordinated Research for {activeStock.name}
            </h3>
            <p style={{ fontSize: '13px', color: 'var(--color-text-secondary)', maxWidth: '600px', margin: '6px auto 16px' }}>
              Captures one consistent PostgreSQL snapshot across financials, adjusted OHLCV market history, and 90-day verified news, runs specialist agents in parallel, audits cross-agent divergences, and compiles a grounded report.
            </p>
            <button
              type="button"
              onClick={() => handleStartWorkflow(false)}
              disabled={isStarting}
              className="btn btn-primary"
            >
              <Play size={14} />
              <span>Generate Comprehensive Research</span>
            </button>
          </div>
        )}

        {/* Consolidated Report Sections (Clean 11-Section Institutional Hierarchy) */}
        {report && (
          <>
            {/* Compact Start Here Orientation Panel Above Section Navigation (HARD-08) */}
            <section
              id="section-start-here"
              aria-labelledby="start-here-heading"
              className="enterprise-card"
              style={{ marginBottom: 0, backgroundColor: '#FAFCFE', borderLeft: '4px solid var(--color-primary)', padding: '14px 18px' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '10px' }}>
                <div id="start-here-heading" style={{ fontSize: '14px', fontWeight: 700, color: '#182B42' }}>
                  Start Here — Understanding Your Research
                </div>
                <AskCopilotButton
                  label="How should I understand this research report?"
                  metricLabel="Understanding Research Report"
                  prompt={`How should I read report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || 'this company'}, including the role of each agent and what limitations to verify first?`}
                  contextOverrides={{ metricId: 'report_orientation', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                  compact
                />
              </div>

              <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: 1.5, marginBottom: '10px' }}>
                <strong>Role Summary:</strong> The <strong>Fundamental Agent</strong> checks financial statements &amp; valuation ratios; the <strong>Technical Agent</strong> tracks price trends &amp; momentum; the <strong>News and Sentiment Agent</strong> scores headline tone &amp; corporate events; the <strong>Risk Agent</strong> measures historical downside &amp; cross-agent divergences; and the <strong>LangGraph Supervisor</strong> consolidates those specialist findings to highlight agreement, disagreement, and data limitations (without independently guaranteeing correctness).
              </p>

              <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '6px', fontSize: '11.5px' }}>
                <span style={{ fontWeight: 700, color: '#182B42', marginRight: '2px' }}>Suggested Reading Order:</span>
                {[
                  { step: '1. Consolidated overview', id: 'section-executive-brief' },
                  { step: '2. Business performance', id: 'specialist-card-FUNDAMENTAL', expand: 'FUNDAMENTAL' },
                  { step: '3. Market trends', id: 'specialist-card-TECHNICAL', expand: 'TECHNICAL' },
                  { step: '4. News and sentiment', id: 'specialist-card-NEWS_SENTIMENT', expand: 'NEWS_SENTIMENT' },
                  { step: '5. Risk assessment', id: 'specialist-card-RISK', expand: 'RISK' },
                  { step: '6. Evidence and limitations', id: 'section-evidence-centre' },
                ].map((item) => (
                  <button
                    key={item.step}
                    type="button"
                    onClick={() => jumpToSection(item.id, item.expand || null)}
                    style={{
                      background: '#FFFFFF',
                      border: '1px solid #CBD5E1',
                      borderRadius: '4px',
                      padding: '3px 8px',
                      fontSize: '11px',
                      fontWeight: 600,
                      color: '#285B9E',
                      cursor: 'pointer',
                    }}
                  >
                    {item.step}
                  </button>
                ))}
              </div>
            </section>

            {/* Sticky Section Navigation Bar */}
            <div
              style={{
                position: 'sticky',
                top: 0,
                zIndex: 25,
                backgroundColor: 'rgba(255, 255, 255, 0.96)',
                backdropFilter: 'blur(4px)',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-xs)',
                padding: '8px 12px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '8px',
                boxShadow: '0 2px 6px rgba(15, 23, 42, 0.05)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                {[
                  { id: 'section-executive-brief', label: 'Executive Brief' },
                  { id: 'section-key-indicators', label: 'Key Indicators' },
                  { id: 'specialist-card-FUNDAMENTAL', label: 'Fundamental', expand: 'FUNDAMENTAL' },
                  { id: 'specialist-card-TECHNICAL', label: 'Technical', expand: 'TECHNICAL' },
                  { id: 'specialist-card-NEWS_SENTIMENT', label: 'Sentiment', expand: 'NEWS_SENTIMENT' },
                  { id: 'specialist-card-RISK', label: 'Risk', expand: 'RISK' },
                  { id: 'section-cross-agent-conflicts', label: 'Divergences' },
                  { id: 'section-research-conclusion', label: 'Conclusion' },
                  { id: 'section-evidence-centre', label: 'Evidence' },
                  { id: 'section-execution-observatory', label: 'Observatory' },
                ].map((nav) => (
                  <button
                    key={nav.id}
                    type="button"
                    onClick={() => jumpToSection(nav.id, nav.expand || null)}
                    style={{
                      background: '#F8FAFC',
                      border: '1px solid #DCE3EB',
                      borderRadius: '3px',
                      padding: '3px 8px',
                      fontSize: '11px',
                      fontWeight: 600,
                      color: 'var(--color-text-primary)',
                      cursor: 'pointer',
                    }}
                  >
                    {nav.label}
                  </button>
                ))}
              </div>
              <AskCopilotButton
                label="Summarize Report"
                metricLabel="Consolidated Report Summary"
                prompt={`Summarize the key findings, deterministic classifications, cross-agent divergences, and primary data limitations in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || 'this company'}.`}
                contextOverrides={{
                  metricId: 'report_summary',
                  workflowId: workflow?.workflow_id || null,
                  isHistorical: true,
                }}
                compact
              />
            </div>

            {/* Section 2: Executive Brief */}
            <div id="section-executive-brief" className="enterprise-card" style={{ marginBottom: 0, borderLeft: '4px solid var(--color-primary)' }}>
              <div className="card-header">
                <div className="card-title">
                  <FileText size={16} color="var(--color-primary)" />
                  <span>Executive Brief</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Executive Summary"
                    metricLabel="Executive Summary"
                    prompt={`Break down the Executive Brief for report ${workflow?.workflow_id || ''} (${activeStock?.ticker || ''}) using only verified report figures and classifications.`}
                    contextOverrides={{ metricId: 'executive_summary', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                    compact
                  />
                  <span className={`badge ${report.executive_summary?.ai_available ? 'badge-success' : 'badge-warning'}`} style={{ fontSize: '11px' }}>
                    {report.executive_summary?.ai_available
                      ? 'AI-Assisted Research Synthesis'
                      : 'Deterministic Research Synthesis'}
                  </span>
                </div>
              </div>
              <p style={{ fontSize: '14px', lineHeight: 1.65, color: 'var(--color-text-primary)', marginBottom: '10px' }}>
                {report.executive_summary?.narrative}
              </p>
              {report.executive_summary?.integrated_interpretation && (
                <p style={{ fontSize: '13px', lineHeight: 1.6, color: 'var(--color-text-secondary)', margin: 0 }}>
                  {report.executive_summary.integrated_interpretation}
                </p>
              )}
            </div>

            {/* Section 3: Key Indicators Scorecard */}
            <div id="section-key-indicators" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: '12px' }}>
              {specialistMeta.map((sp) => {
                const Icon = sp.icon;
                const stObj = agentStatuses[sp.key] || { status: 'COMPLETED', cache_reused: false };
                const badge = getStatusBadge(stObj.status, stObj.cache_reused);
                const rid = linkedIds[sp.key] || stObj.result_id;
                return (
                  <div
                    key={sp.key}
                    className="enterprise-card"
                    style={{ marginBottom: 0, padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: '8px' }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontWeight: 700, fontSize: '13px' }}>
                        <Icon size={15} color="var(--color-primary)" />
                        {sp.title}
                      </span>
                      <span className={badge.cls} style={{ fontSize: '10px' }}>
                        {badge.label}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                      <span style={{ fontSize: '16px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                        {sp.verdict || 'UNAVAILABLE'}
                      </span>
                      {sp.metricText && (
                        <span className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                          {sp.metricText}
                        </span>
                      )}
                    </div>
                    {rid && (
                      <Link
                        to={`${sp.route}?result_id=${encodeURIComponent(rid)}`}
                        style={{ color: 'var(--color-primary)', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '11.5px', fontWeight: 600 }}
                      >
                        Open Detailed Snapshot #{rid} <ExternalLink size={11} />
                      </Link>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Sections 4–7: Detailed Specialist Intelligence (Fundamental, Technical, News & Sentiment, Risk) */}
            <div id="section-specialist-details" className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <Layers size={16} color="var(--color-primary)" />
                  <span>Specialist Intelligence Modules</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedSections({ FUNDAMENTAL: true, TECHNICAL: true, NEWS_SENTIMENT: true, RISK: true })
                    }
                    className="btn btn-secondary"
                    style={{ fontSize: '11px', padding: '3px 8px' }}
                  >
                    Expand All
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedSections({ FUNDAMENTAL: false, TECHNICAL: false, NEWS_SENTIMENT: false, RISK: false })
                    }
                    className="btn btn-secondary"
                    style={{ fontSize: '11px', padding: '3px 8px' }}
                  >
                    Collapse All
                  </button>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {[
                  {
                    key: 'FUNDAMENTAL',
                    title: `4. Fundamental Analysis (${report.fundamental_analysis?.verdict || 'N/A'})`,
                    summary: report.fundamental_analysis?.ai_summary,
                    detailsObj: report.fundamental_analysis?.key_ratios,
                    extraLabel: `Reporting Period: ${report.fundamental_analysis?.reporting_period || 'N/A'}`,
                    metricId: 'fundamental_verdict',
                    askPrompt: `Explain the Fundamental Analysis section (${report.fundamental_analysis?.verdict || 'N/A'}) in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || ''}.`,
                  },
                  {
                    key: 'TECHNICAL',
                    title: `5. Technical Intelligence (${report.technical_analysis?.bias || 'N/A'})`,
                    summary: report.technical_analysis?.ai_summary,
                    detailsObj: report.technical_analysis?.indicators,
                    extraLabel: `Price Basis: ${report.technical_analysis?.price_basis || 'N/A'} • Sessions: ${report.technical_analysis?.records_analyzed ?? 0}`,
                    metricId: 'technical_bias',
                    askPrompt: `Explain the Technical Intelligence section (${report.technical_analysis?.bias || 'N/A'}) in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || ''}.`,
                  },
                  {
                    key: 'NEWS_SENTIMENT',
                    title: `6. News & Sentiment Intelligence (${report.news_and_sentiment_analysis?.overall_sentiment || 'N/A'})`,
                    summary: report.news_and_sentiment_analysis?.ai_summary,
                    detailsObj: report.news_and_sentiment_analysis?.metrics,
                    extraLabel: `Analyzed Articles: ${report.news_and_sentiment_analysis?.metrics?.analyzed_articles_count ?? 0}`,
                    metricId: 'sentiment_score',
                    askPrompt: `Explain the News & Sentiment section (${report.news_and_sentiment_analysis?.overall_sentiment || 'N/A'}) in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || ''}.`,
                  },
                  {
                    key: 'RISK',
                    title: `7. Risk Assessment (${report.risk_assessment?.risk_level || 'N/A'})`,
                    summary: report.risk_assessment?.ai_summary,
                    detailsObj: report.risk_assessment?.quantitative_metrics,
                    extraLabel: `Score: ${report.risk_assessment?.risk_score ?? 'N/A'}/100`,
                    metricId: 'risk_score',
                    askPrompt: `Explain the Risk Assessment (${report.risk_assessment?.risk_level || 'N/A'}, ${report.risk_assessment?.risk_score ?? 'N/A'}/100) in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || ''}.`,
                  },
                ].map((sec) => (
                  <div
                    id={`specialist-card-${sec.key}`}
                    key={sec.key}
                    style={{ border: '1px solid var(--color-border-subtle)', borderRadius: 'var(--radius-xs)', padding: '10px 14px' }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                      <button
                        type="button"
                        onClick={() => toggleExpand(sec.key)}
                        style={{
                          flex: 1,
                          background: 'none',
                          border: 'none',
                          padding: 0,
                          cursor: 'pointer',
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          textAlign: 'left',
                        }}
                      >
                        <div>
                          <strong style={{ fontSize: '13px', color: 'var(--color-text-primary)' }}>{sec.title}</strong>
                          <span style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)', marginLeft: '10px' }}>
                            {sec.extraLabel}
                          </span>
                        </div>
                        {expandedSections[sec.key] ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                      </button>
                      <AskCopilotButton
                        label="Ask"
                        metricLabel={sec.key}
                        prompt={sec.askPrompt}
                        contextOverrides={{ metricId: sec.metricId, workflowId: workflow?.workflow_id || null, isHistorical: true }}
                        compact
                      />
                    </div>

                    {expandedSections[sec.key] && (
                      <div style={{ marginTop: '10px', paddingTop: '10px', borderTop: '1px solid var(--color-border-subtle)', fontSize: '12.5px' }}>
                        {sec.summary && (
                          <p style={{ marginBottom: '10px', color: 'var(--color-text-primary)', lineHeight: 1.55 }}>{sec.summary}</p>
                        )}
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '8px' }}>
                          {Object.entries(sec.detailsObj || {})
                            .filter(([, v]) => v !== null && typeof v !== 'object' ? true : (v && typeof v === 'object' && 'formatted' in v))
                            .slice(0, 12)
                            .map(([mk, mv]) => {
                              const isHit = highlightedTarget === `metric:${mk}`;
                              return (
                                <div
                                  key={mk}
                                  style={{
                                    padding: '6px 8px',
                                    backgroundColor: isHit ? '#EFF6FF' : '#F8FAFC',
                                    borderRadius: '4px',
                                    border: isHit ? '1px solid var(--color-primary)' : '1px solid var(--color-border-subtle)',
                                  }}
                                >
                                  <div style={{ fontSize: '10.5px', color: 'var(--color-text-secondary)', textTransform: 'uppercase' }}>
                                    {mk.replace(/_/g, ' ')}
                                  </div>
                                  <div className="tabular-nums" style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginTop: '2px' }}>
                                    {mv && typeof mv === 'object' ? (mv.formatted || 'Not Available') : String(mv)}
                                  </div>
                                </div>
                              );
                            })}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* Section 8: Cross-Agent Findings & Conflict Detection */}
            <div id="section-cross-agent-conflicts" className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <AlertTriangle size={16} color="#D97706" />
                  <span>Cross-Agent Findings &amp; Divergence Analysis</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <AskCopilotButton
                    label="Explain Cross-Agent Findings"
                    metricLabel="Cross-Agent Findings"
                    prompt={`Explain the cross-agent divergences and alignment checks in report ${workflow?.workflow_id || ''} for ${activeStock?.ticker || ''}.`}
                    contextOverrides={{ metricId: 'cross_agent_findings', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                    compact
                  />
                  <span className="badge badge-neutral" style={{ fontSize: '11px' }}>
                    {conflicts.length} Divergence{conflicts.length === 1 ? '' : 's'} Detected
                  </span>
                </div>
              </div>

              {report.cross_agent_findings?.divergence_explanation && (
                <p style={{ fontSize: '13px', color: 'var(--color-text-primary)', marginBottom: conflicts.length ? '14px' : 0, lineHeight: 1.55 }}>
                  {report.cross_agent_findings.divergence_explanation}
                </p>
              )}

              {conflicts.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {conflicts.map((c, idx) => (
                    <div
                      key={`${c.conflict_type}-${idx}`}
                      style={{
                        padding: '12px 14px',
                        borderRadius: 'var(--radius-xs)',
                        border: '1px solid #FDE68A',
                        backgroundColor: '#FFFBEB',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '6px' }}>
                        <strong style={{ fontSize: '12.5px', color: '#92400E' }}>
                          {c.conflict_type?.replace(/_/g, ' ')}
                        </strong>
                        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                          <span className="badge badge-neutral" style={{ fontSize: '10px' }}>
                            {(c.participating_agents || []).join(' ↔ ')}
                          </span>
                          <span className={`badge ${c.significance === 'HIGH' ? 'badge-danger' : 'badge-warning'}`} style={{ fontSize: '10px' }}>
                            {c.significance}
                          </span>
                        </div>
                      </div>
                      <p style={{ fontSize: '12.5px', color: '#78350F', margin: '0 0 6px', lineHeight: 1.5 }}>
                        {c.explanation}
                      </p>
                      {(c.relevant_evidence || []).length > 0 && (
                        <div style={{ fontSize: '11.5px', color: '#92400E' }}>
                          Evidence: {c.relevant_evidence.join(' • ')}
                          {(c.applicable_reporting_periods || []).length > 0 && ` | Periods: ${c.applicable_reporting_periods.join(', ')}`}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Section 9: Research Conclusion */}
            <div id="section-research-conclusion" className="enterprise-card" style={{ marginBottom: 0 }}>
              <div className="card-header">
                <div className="card-title">
                  <CheckCircle2 size={16} color="var(--color-positive)" />
                  <span>Grounded Research Conclusion</span>
                </div>
                <AskCopilotButton
                  label="Explain Research Conclusion"
                  metricLabel="Research Conclusion"
                  prompt={`Explain the grounded strengths, concerns, and open uncertainties in the Research Conclusion of report ${workflow?.workflow_id || ''}.`}
                  contextOverrides={{ metricId: 'research_conclusion', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                  compact
                />
              </div>
              <p style={{ fontSize: '13.5px', lineHeight: 1.6, color: 'var(--color-text-primary)', marginBottom: '14px' }}>
                {report.research_conclusion?.narrative}
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))', gap: '14px' }}>
                <div style={{ padding: '12px', backgroundColor: '#F0FDF4', border: '1px solid #BBF7D0', borderRadius: 'var(--radius-xs)' }}>
                  <div style={{ fontSize: '11.5px', fontWeight: 700, color: '#166534', marginBottom: '6px' }}>KEY STRENGTHS</div>
                  <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', color: '#14532D', lineHeight: 1.5 }}>
                    {(report.research_conclusion?.key_strengths || []).map((item, i) => renderGroundedStatement(item, i, handleNavigateEvidence))}
                  </ul>
                </div>

                <div style={{ padding: '12px', backgroundColor: '#FEF2F2', border: '1px solid #FECACA', borderRadius: 'var(--radius-xs)' }}>
                  <div style={{ fontSize: '11.5px', fontWeight: 700, color: '#991B1B', marginBottom: '6px' }}>KEY CONCERNS</div>
                  <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', color: '#7F1D1D', lineHeight: 1.5 }}>
                    {(report.research_conclusion?.key_concerns || []).map((item, i) => renderGroundedStatement(item, i, handleNavigateEvidence))}
                  </ul>
                </div>

                <div style={{ padding: '12px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', borderRadius: 'var(--radius-xs)' }}>
                  <div style={{ fontSize: '11.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>UNCERTAINTIES &amp; MONITORING</div>
                  <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', color: 'var(--color-text-primary)', lineHeight: 1.5 }}>
                    {(report.research_conclusion?.uncertainties_and_monitoring || []).map((item, i) => renderGroundedStatement(item, i, handleNavigateEvidence))}
                  </ul>
                </div>
              </div>

              <div style={{ marginTop: '12px', fontSize: '11.5px', color: 'var(--color-text-secondary)', fontStyle: 'italic' }}>
                {report.research_conclusion?.advisory_disclaimer}
              </div>
            </div>

            {/* Section 10: Research Evidence & Data Quality Centre */}
            <div id="section-evidence-centre" style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', flexWrap: 'wrap' }}>
                <AskCopilotButton
                  label="Explain Data Limitations"
                  metricLabel="Data Limitations"
                  prompt={`Explain the data limitations, provisional metrics, and unextracted corporate filing disclosures in report ${workflow?.workflow_id || ''}.`}
                  contextOverrides={{ metricId: 'data_limitations', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                  compact
                />
                <AskCopilotButton
                  label="Explain Supporting Evidence"
                  metricLabel="Evidence Provenance"
                  prompt={`Summarize the verified market, financial, and news evidence sources backing report ${workflow?.workflow_id || ''}.`}
                  contextOverrides={{ metricId: 'supporting_evidence', workflowId: workflow?.workflow_id || null, isHistorical: true }}
                  compact
                />
              </div>
              <EvidenceQualityCentre
                report={report}
                workflow={workflow}
                highlightedTarget={highlightedTarget}
                onNavigateEvidence={handleNavigateEvidence}
              />
            </div>

            {/* Section 11: Collapsible Agent Execution Observatory & Audit Drawer */}
            <div id="section-execution-observatory">
              <ExecutionObservatoryPanel workflow={workflow} report={report} />
            </div>
          </>
        )}
      </div>
    </ErrorBoundary>
  );
}

export default ComprehensiveResearch;
