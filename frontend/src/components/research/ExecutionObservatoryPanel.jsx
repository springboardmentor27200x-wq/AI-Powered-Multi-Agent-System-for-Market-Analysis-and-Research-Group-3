import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ChevronDown,
  ChevronRight,
  Clock,
  Cpu,
  Database,
  ShieldCheck,
  AlertTriangle
} from 'lucide-react';

function fmtTimestamp(isoStr) {
  if (!isoStr) return 'Not Recorded';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return 'Not Recorded';
  return d.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function fmtFullTimestamp(isoStr) {
  if (!isoStr) return 'Not Recorded';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return 'Not Recorded';
  return d.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'medium',
  });
}

function parseMs(isoStr) {
  if (!isoStr) return null;
  const ms = Date.parse(isoStr);
  return Number.isFinite(ms) ? ms : null;
}

function statusPill(status) {
  const s = String(status || '').toUpperCase();
  if (s === 'COMPLETED') return { bg: '#DCFCE7', fg: '#166534', label: 'COMPLETED' };
  if (s === 'PARTIAL' || s === 'FALLBACK' || s === 'INSUFFICIENT_DATA') {
    return { bg: '#FEF3C7', fg: '#92400E', label: s };
  }
  if (s === 'FAILED' || s === 'INTERRUPTED') return { bg: '#FEE2E2', fg: '#991B1B', label: s };
  if (s === 'RUNNING') return { bg: '#DBEAFE', fg: '#1E40AF', label: 'RUNNING' };
  if (s) return { bg: '#F1F5F9', fg: '#475569', label: s };
  return { bg: '#F1F5F9', fg: '#64748B', label: 'Not Recorded' };
}

export function ExecutionObservatoryPanel({ workflow, report }) {
  const [isOpen, setIsOpen] = useState(false);

  if (!workflow) return null;

  const nodeStatuses = workflow.node_statuses || {};
  const agentStatuses = workflow.agent_execution_statuses || {};
  const linkedIds = workflow.linked_result_ids || {};
  const conflicts = Array.isArray(workflow.detected_conflicts) ? workflow.detected_conflicts : [];
  const errors = Array.isArray(workflow.errors) ? workflow.errors : [];
  const warnings = Array.isArray(workflow.warnings) ? workflow.warnings : [];

  const wfStartMs = parseMs(workflow.started_at);
  const wfEndMs = parseMs(workflow.completed_at);
  const totalSpanMs =
    wfStartMs !== null && wfEndMs !== null && wfEndMs > wfStartMs
      ? wfEndMs - wfStartMs
      : workflow.execution_duration_ms && workflow.execution_duration_ms > 0
      ? workflow.execution_duration_ms
      : null;

  const stages = [
    {
      group: 'Parallel Specialist Execution',
      key: 'FUNDAMENTAL',
      label: 'Fundamental Agent',
      nodeKey: 'fundamental',
      route: '/app/agents/fundamental',
      isParallel: true,
      barColor: '#285B9E',
    },
    {
      group: 'Parallel Specialist Execution',
      key: 'TECHNICAL',
      label: 'Technical Agent',
      nodeKey: 'technical',
      route: '/app/agents/technical',
      isParallel: true,
      barColor: '#0284C7',
    },
    {
      group: 'Parallel Specialist Execution',
      key: 'NEWS_SENTIMENT',
      label: 'News & Sentiment Agent',
      nodeKey: 'news_sentiment',
      route: '/app/agents/sentiment',
      isParallel: true,
      barColor: '#0D9488',
    },
    {
      group: 'Synchronized Cross-Agent Join',
      key: 'RISK',
      label: 'Risk Agent (Post-Join)',
      nodeKey: 'risk',
      route: '/app/agents/risk',
      isParallel: false,
      barColor: '#D97706',
    },
    {
      group: 'Sequential Supervisor Pipeline',
      key: null,
      label: 'Conflict Detection',
      nodeKey: 'conflict_detection',
      isParallel: false,
      barColor: '#475569',
    },
    {
      group: 'Sequential Supervisor Pipeline',
      key: null,
      label: 'Supervisor Synthesis',
      nodeKey: 'supervisor_synthesis',
      isParallel: false,
      barColor: '#172B45',
    },
    {
      group: 'Sequential Supervisor Pipeline',
      key: null,
      label: 'Report Validation',
      nodeKey: 'validate_report',
      isParallel: false,
      barColor: '#16A34A',
    },
    {
      group: 'Sequential Supervisor Pipeline',
      key: null,
      label: 'Report Persistence',
      nodeKey: 'persist_report',
      isParallel: false,
      barColor: '#21865B',
    },
  ];

  const hasAnyRecordedTimeline = stages.some((st) => {
    const aObj = st.key ? agentStatuses[st.key] : null;
    const nObj = nodeStatuses[st.nodeKey] || {};
    return parseMs(aObj?.started_at || nObj?.started_at) !== null;
  });

  const aiModelDisplay = workflow.ai_available
    ? workflow.model_name || 'Gemini (Model Name Not Recorded)'
    : 'Deterministic Fallback (AI Unavailable)';

  const validationStatus = report?.report_schema_version
    ? `VALIDATED (Schema v${report.report_schema_version})`
    : 'Not Recorded';

  const persistenceStatus = workflow.is_report_persisted
    ? 'PERSISTED (PostgreSQL JSONB)'
    : workflow.execution_status === 'COMPLETED'
    ? 'PENDING / INCOMPLETE'
    : 'NOT PERSISTED';

  return (
    <div className="enterprise-card" style={{ marginBottom: 0 }}>
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        style={{
          width: '100%',
          background: 'none',
          border: 'none',
          padding: 0,
          cursor: 'pointer',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          textAlign: 'left',
          gap: '12px',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          {isOpen ? <ChevronDown size={16} color="var(--color-primary)" /> : <ChevronRight size={16} color="var(--color-primary)" />}
          <Activity size={16} color="var(--color-primary)" />
          <span style={{ fontSize: '13.5px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
            Research Execution Details & Agent Observatory
          </span>
          <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>
            {workflow.workflow_id || 'Not Recorded'}
          </span>
          <span className="badge badge-neutral" style={{ fontSize: '10.5px' }}>
            {workflow.execution_duration_ms != null ? `${workflow.execution_duration_ms} ms` : 'Duration Not Recorded'}
          </span>
        </div>

        <span style={{ fontSize: '11.5px', color: 'var(--color-primary)', fontWeight: 600 }}>
          {isOpen ? 'Hide Timeline & Audit Trail' : 'Inspect Execution Timeline'}
        </span>
      </button>

      {isOpen && (
        <div style={{ marginTop: '16px', paddingTop: '16px', borderTop: '1px solid var(--color-border-subtle)', display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Core Workflow Metadata Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '10px', fontSize: '12px' }}>
            <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '2px' }}>WORKFLOW & TASK ID</div>
              <div><code>{workflow.workflow_id || 'Not Recorded'}</code></div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                Task: {workflow.research_task_id != null ? `#${workflow.research_task_id}` : 'Not Recorded'}
              </div>
            </div>

            <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '2px' }}>SHARED SNAPSHOT ID</div>
              <div style={{ wordBreak: 'break-all' }}><code>{workflow.workflow_input_snapshot_id || 'Not Recorded'}</code></div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                Captured: {fmtFullTimestamp(workflow.snapshot_capture_time)}
              </div>
            </div>

            <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '2px', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Cpu size={11} /> AI MODEL & STATUS
              </div>
              <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>{aiModelDisplay}</div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                Overall Status: <strong>{workflow.execution_status || 'Not Recorded'}</strong>
              </div>
            </div>

            <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '2px', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <ShieldCheck size={11} /> VALIDATION & PERSISTENCE
              </div>
              <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>{persistenceStatus}</div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                {validationStatus} • Generated: {fmtFullTimestamp(workflow.report_generated_at)}
              </div>
              <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                Schema Check: <strong>{workflow.validation_telemetry?.schema_validation_status || 'Not Recorded'}</strong>
                {' • '}
                Grounding: <strong>{workflow.validation_telemetry?.grounding_validation_status || 'Not Recorded'}</strong>
                {' • '}
                Repair: <strong>
                  {workflow.validation_telemetry?.repair_attempted === true
                    ? 'Yes'
                    : workflow.validation_telemetry?.repair_attempted === false
                    ? 'No'
                    : 'Not Recorded'}
                </strong>
              </div>
            </div>
          </div>

          {/* Gantt-Style Execution Timeline Table */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-text-primary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Clock size={13} color="var(--color-primary)" />
                <span>Execution Gantt Timeline & Stage Telemetry</span>
              </div>
              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                {hasAnyRecordedTimeline && totalSpanMs != null
                  ? `Recorded Workflow Span: ${totalSpanMs} ms (${fmtTimestamp(workflow.started_at)} → ${fmtTimestamp(workflow.completed_at)})`
                  : 'Historical workflow recorded before stage-level timeline instrumentation'}
              </div>
            </div>

            <div style={{ overflowX: 'auto', border: '1px solid var(--color-border-subtle)', borderRadius: '6px' }}>
              <table className="data-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left', minWidth: '175px' }}>Stage / Topology Layer</th>
                    <th style={{ textAlign: 'left', minWidth: '110px' }}>Status</th>
                    <th style={{ textAlign: 'left', minWidth: '185px' }}>Gantt Span (Recorded)</th>
                    <th style={{ textAlign: 'left', minWidth: '140px' }}>Start → Complete</th>
                    <th style={{ textAlign: 'right', minWidth: '80px' }}>Duration</th>
                    <th style={{ textAlign: 'left', minWidth: '145px' }}>Cache / Model / Retries</th>
                  </tr>
                </thead>
                <tbody>
                  {stages.map((st) => {
                    const aObj = st.key ? agentStatuses[st.key] || {} : {};
                    const nObj = nodeStatuses[st.nodeKey] || {};
                    const rawStatus = aObj.status || nObj.status || null;
                    const pill = statusPill(rawStatus);

                    const startIso = aObj.started_at || nObj.started_at || null;
                    const endIso = aObj.completed_at || nObj.completed_at || null;
                    const sMs = parseMs(startIso);
                    const eMs = parseMs(endIso);
                    const durMs =
                      aObj.elapsed_ms != null
                        ? aObj.elapsed_ms
                        : nObj.elapsed_ms != null
                        ? nObj.elapsed_ms
                        : sMs !== null && eMs !== null && eMs >= sMs
                        ? eMs - sMs
                        : null;

                    let barLeftPct = null;
                    let barWidthPct = null;
                    if (wfStartMs !== null && totalSpanMs && sMs !== null && (eMs !== null || durMs !== null)) {
                      const effectiveDur = durMs != null ? durMs : Math.max(0, eMs - sMs);
                      barLeftPct = Math.max(0, Math.min(96, ((sMs - wfStartMs) / totalSpanMs) * 100));
                      barWidthPct = Math.max(3, Math.min(100 - barLeftPct, (effectiveDur / totalSpanMs) * 100));
                    }

                    const resultId = st.key ? (linkedIds[st.key] || aObj.result_id) : null;
                    const cacheLabel =
                      st.key && 'cache_reused' in aObj
                        ? aObj.cache_reused
                          ? 'Cache Hit'
                          : 'Fresh Run'
                        : st.key
                        ? 'Not Recorded'
                        : 'Supervisor Node';
                    const retryLabel =
                      aObj.retries != null || nObj.retries != null
                        ? `Retries: ${aObj.retries ?? nObj.retries}`
                        : 'Retries: Not Recorded';
                    const aiLabel =
                      st.key && 'ai_available' in aObj
                        ? aObj.ai_available
                          ? (aObj.model_name || workflow.model_name || 'AI Enabled')
                          : 'Deterministic Fallback'
                        : null;

                    return (
                      <tr key={st.nodeKey}>
                        <td>
                          <div style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
                            {st.label}
                          </div>
                          <div style={{ fontSize: '10.5px', color: 'var(--color-text-secondary)' }}>
                            {st.group}
                            {resultId ? (
                              <>
                                {' • '}
                                <Link
                                  to={`${st.route}?result_id=${encodeURIComponent(resultId)}`}
                                  style={{ color: 'var(--color-primary)', textDecoration: 'none', fontWeight: 600 }}
                                >
                                  Result #{resultId}
                                </Link>
                              </>
                            ) : null}
                          </div>
                        </td>

                        <td>
                          <span
                            style={{
                              display: 'inline-block',
                              padding: '2px 7px',
                              borderRadius: '4px',
                              fontSize: '10.5px',
                              fontWeight: 700,
                              backgroundColor: pill.bg,
                              color: pill.fg,
                            }}
                          >
                            {pill.label}
                          </span>
                        </td>

                        <td>
                          {barLeftPct !== null && barWidthPct !== null ? (
                            <div
                              style={{
                                position: 'relative',
                                height: '14px',
                                backgroundColor: '#EEF2F6',
                                borderRadius: '4px',
                                overflow: 'hidden',
                              }}
                              title={`${durMs != null ? `${durMs} ms` : 'Recorded span'}`}
                            >
                              <div
                                style={{
                                  position: 'absolute',
                                  top: '2px',
                                  bottom: '2px',
                                  left: `${barLeftPct.toFixed(1)}%`,
                                  width: `${barWidthPct.toFixed(1)}%`,
                                  backgroundColor: st.barColor,
                                  borderRadius: '3px',
                                }}
                              />
                            </div>
                          ) : (
                            <span style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                              Not Recorded
                            </span>
                          )}
                        </td>

                        <td className="tabular-nums" style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                          {startIso ? `${fmtTimestamp(startIso)} → ${fmtTimestamp(endIso)}` : 'Not Recorded'}
                        </td>

                        <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>
                          {durMs !== null ? `${durMs} ms` : 'Not Recorded'}
                        </td>

                        <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                          <div>{cacheLabel}{aiLabel ? ` • ${aiLabel}` : ''}</div>
                          <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>
                            {st.key ? retryLabel : (nObj.detail || 'Recorded')}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Conflict, Warning, Error & Methodology Footer */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '12px', fontSize: '11.5px' }}>
            <div style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '5px' }}>
                <Database size={12} /> METHODOLOGY VERSIONS & CONFLICTS
              </div>
              <div style={{ color: 'var(--color-text-primary)', marginBottom: '4px' }}>
                Cross-Agent Conflicts Detected: <strong>{conflicts.length}</strong>
              </div>
              <code style={{ fontSize: '11px', wordBreak: 'break-all', color: 'var(--color-text-secondary)' }}>
                {JSON.stringify(workflow.methodology_versions || report?.evidence_and_limitations?.methodology_versions || {})}
              </code>
            </div>

            {(errors.length > 0 || warnings.length > 0) && (
              <div style={{ padding: '10px 12px', backgroundColor: '#FFFBEB', borderRadius: '4px', border: '1px solid #FDE68A' }}>
                <div style={{ fontWeight: 700, color: '#92400E', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '5px' }}>
                  <AlertTriangle size={12} /> WORKFLOW WARNINGS & ERRORS
                </div>
                <ul style={{ margin: 0, paddingLeft: '16px', color: '#78350F', lineHeight: 1.45 }}>
                  {errors.map((e, i) => <li key={`err-${i}`}><strong>Error:</strong> {e}</li>)}
                  {warnings.map((w, i) => <li key={`warn-${i}`}>{w}</li>)}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
