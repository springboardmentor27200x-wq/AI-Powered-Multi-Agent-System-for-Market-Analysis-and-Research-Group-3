import React from 'react';
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  FlaskConical,
  Gauge,
  Shield,
  Sparkles,
} from 'lucide-react';

function fmtMs(val) {
  return val != null ? `${val} ms` : 'Not Recorded';
}

function fmtPct(val) {
  return val != null ? `${val}%` : 'N/A';
}

function StatusBadge({ status }) {
  const s = String(status || '').toUpperCase();
  let cls = 'badge-neutral';
  if (['COMPLETED', 'PASSED', 'PASS', 'HEALTHY', 'AVAILABLE', 'SUCCESS', 'PERSISTED', 'MEASURED', 'ENABLED', 'ACTIVE'].includes(s)) {
    cls = 'badge-success';
  } else if (['FAILED', 'FAIL', 'DEGRADED', 'QUOTA_BLOCKED', 'RESTRICTED'].includes(s)) {
    cls = 'badge-danger';
  } else if (['PARTIAL', 'FALLBACK', 'FALLBACK_APPLIED', 'WARN', 'ATTENTION', 'PARTIAL_COVERAGE', 'STALE', 'RATE_LIMITED', 'TIMEOUT', 'DISABLED', 'UNSUPPORTED'].includes(s)) {
    cls = 'badge-warning';
  }
  return <span className={`badge ${cls}`}>{status || 'Not Recorded'}</span>;
}

export function AdminOverviewAnalyticsPanel({ data }) {
  if (!data) {
    return (
      <div className="enterprise-card" style={{ padding: '24px', color: 'var(--color-text-secondary)' }}>
        Loading Phase 4 Platform Overview & Cohort Analytics...
      </div>
    );
  }

  const lt = data.lifetime_platform_state || {};
  const wa = data.window_activity || {};
  const trends = data.daily_activity_trends || [];
  const funnel = data.user_cohort_funnel || [];
  const maxTrendVal = Math.max(
    1,
    ...trends.map((d) => Math.max(d.unique_searches || 0, d.workflows || 0, d.registrations || 0, d.copilot_turns || 0))
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      {/* Current / Lifetime State vs Activity Window */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <span className="card-title">Current & Lifetime Database State (Unaffected by Date Filter)</span>
          <span className="badge badge-neutral">Timezone: {data.timezone || 'Asia/Kolkata'}</span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '10px' }}>
          {[
            { label: 'Registered Users', val: lt.registered_users_total },
            { label: 'Active Sessions Now', val: lt.active_sessions_current },
            { label: 'Tracked Equities', val: lt.tracked_equities_total },
            { label: 'Tracked Indices', val: lt.tracked_indices_total },
            { label: 'Market Price Rows', val: lt.market_prices_total },
            { label: 'Financial Metrics', val: lt.financial_metrics_total },
            { label: 'Persisted Reports', val: lt.persisted_reports_total },
            { label: 'Watchlist Saves', val: lt.watchlist_entries_total },
            { label: 'Pending Demos', val: lt.pending_demo_requests_current },
          ].map((k) => (
            <div key={k.label} style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase' }}>{k.label}</div>
              <div className="tabular-nums" style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '2px' }}>{k.val ?? 0}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Selected Window Activity KPIs */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <span className="card-title">Windowed Platform Activity ({data.window_label})</span>
          <span style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
            Deduplicated event definitions • Non-interchangeable metrics
          </span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))', gap: '10px' }}>
          {[
            { label: 'New Registrations', val: wa.new_registrations },
            { label: 'Successful Logins', val: wa.successful_logins },
            { label: 'Failed Logins', val: wa.failed_logins },
            { label: 'Unique Searches', val: wa.unique_search_actions },
            { label: 'Completed Selections', val: wa.completed_search_selections },
            { label: 'Workspace Switches', val: wa.workspace_selection_events },
            { label: 'Workflows Started', val: wa.comprehensive_workflows_started },
            { label: 'Reports Persisted', val: wa.comprehensive_reports_persisted },
            { label: 'Copilot Logical Turns', val: wa.copilot_unique_requests },
            { label: 'Demo Submissions', val: wa.demo_requests_submitted },
          ].map((k) => (
            <div key={k.label} style={{ padding: '10px 12px', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase' }}>{k.label}</div>
              <div className="tabular-nums" style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-primary)', marginTop: '2px' }}>{k.val ?? 0}</div>
            </div>
          ))}
        </div>
        {wa.legacy_untracked_searches > 0 && (
          <div style={{ marginTop: '10px', fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
            Note: {wa.legacy_untracked_searches} legacy search row(s) predate <code>search_action_id</code> and are retained transparently without retroactive deletion.
          </div>
        )}
      </div>

      {/* Daily Trend Bar Chart & User Cohort Funnel */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '16px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <span className="card-title">Daily Activity Trend (IST Dates)</span>
            <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>Searches / Workflows / Copilot</span>
          </div>
          {trends.length === 0 ? (
            <div style={{ padding: '20px', textAlign: 'center', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
              No recorded daily activity inside this date window.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '260px', overflowY: 'auto' }}>
              {trends.slice(-14).map((d) => (
                <div key={d.date_ist} style={{ display: 'grid', gridTemplateColumns: '92px 1fr 125px', alignItems: 'center', gap: '8px', fontSize: '11.5px' }}>
                  <span className="tabular-nums" style={{ fontWeight: 600 }}>{d.date_ist}</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                    <div style={{ height: '7px', backgroundColor: '#EEF2F6', borderRadius: '3px', overflow: 'hidden' }}>
                      <div style={{ width: `${Math.min(100, ((d.unique_searches || 0) / maxTrendVal) * 100)}%`, height: '100%', backgroundColor: '#285B9E' }} />
                    </div>
                    <div style={{ height: '7px', backgroundColor: '#EEF2F6', borderRadius: '3px', overflow: 'hidden' }}>
                      <div style={{ width: `${Math.min(100, ((d.workflows || 0) / maxTrendVal) * 100)}%`, height: '100%', backgroundColor: '#16A34A' }} />
                    </div>
                  </div>
                  <span className="tabular-nums" style={{ textAlign: 'right', color: 'var(--color-text-secondary)', fontSize: '11px' }}>
                    S:{d.unique_searches} • W:{d.workflows} • C:{d.copilot_turns}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <span className="card-title">User Research Conversion Funnel</span>
            <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>Distinct authenticated users</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {funnel.map((step) => (
              <div key={step.stage} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                  <span style={{ fontWeight: 600 }}>{step.stage}</span>
                  <span className="tabular-nums" style={{ fontWeight: 700 }}>
                    {step.distinct_users} {step.pct_of_registered != null ? `(${step.pct_of_registered}%)` : ''}
                  </span>
                </div>
                <div style={{ height: '10px', backgroundColor: '#EEF2F6', borderRadius: '4px', overflow: 'hidden' }}>
                  <div style={{ width: `${step.pct_of_registered ?? 0}%`, height: '100%', backgroundColor: '#285B9E' }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Top 5 Searched vs Top 5 Researched Equities */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Top 5 Searched Equities (Completed Selections)</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Ticker</th><th>Company</th><th style={{ textAlign: 'right' }}>Unique Selections</th></tr></thead>
            <tbody>
              {(data.top_searched_equities || []).map((x) => (
                <tr key={x.stock_id}>
                  <td style={{ fontWeight: 700 }}>{x.ticker}</td>
                  <td>{x.company_name}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 700 }}>{x.search_count}</td>
                </tr>
              ))}
              {(data.top_searched_equities || []).length === 0 && (
                <tr><td colSpan={3} style={{ textAlign: 'center', color: 'var(--color-text-muted)', padding: '16px' }}>No completed search selections in window.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Top 5 Researched Equities (Comprehensive Workflows)</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Ticker</th><th>Company</th><th style={{ textAlign: 'right' }}>Workflows</th><th style={{ textAlign: 'right' }}>Persisted</th></tr></thead>
            <tbody>
              {(data.top_researched_equities || []).map((x) => (
                <tr key={x.stock_id}>
                  <td style={{ fontWeight: 700 }}>{x.ticker}</td>
                  <td>{x.company_name}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 700 }}>{x.workflow_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{x.persisted_count}</td>
                </tr>
              ))}
              {(data.top_researched_equities || []).length === 0 && (
                <tr><td colSpan={4} style={{ textAlign: 'center', color: 'var(--color-text-muted)', padding: '16px' }}>No comprehensive workflows in window.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AdminAgentsPanel({ data }) {
  if (!data) {
    return (
      <div className="enterprise-card" style={{ padding: '24px', color: 'var(--color-text-secondary)' }}>
        Loading AI & Multi-Agent Telemetry...
      </div>
    );
  }
  const wfSum = data.workflow_summary || {};
  const specs = data.specialist_analytics || [];
  const valBlock = data.validation_and_grounding || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Cpu size={16} color="var(--color-primary)" />
            <span className="card-title">LangGraph Comprehensive Workflow Reliability ({data.window_label})</span>
          </div>
          <span className="badge badge-neutral">Samples w/ Duration: {wfSum.duration_stats?.sample_count ?? 0}</span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '10px', marginBottom: '12px' }}>
          {[
            { label: 'Total Workflows', val: wfSum.total_workflows ?? 0 },
            { label: 'Persisted Reports', val: wfSum.persisted_reports_count ?? 0 },
            { label: 'Missing Reports', val: wfSum.missing_or_incomplete_reports_count ?? 0 },
            { label: 'AI-Assisted', val: wfSum.ai_assisted_workflows ?? 0 },
            { label: 'Deterministic Fallback', val: wfSum.deterministic_fallback_workflows ?? 0 },
            { label: 'Mean Duration', val: fmtMs(wfSum.duration_stats?.mean_ms) },
            { label: 'Median Duration', val: fmtMs(wfSum.duration_stats?.median_ms) },
            { label: 'P95 Duration', val: fmtMs(wfSum.duration_stats?.p95_ms) },
          ].map((m) => (
            <div key={m.label} style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase' }}>{m.label}</div>
              <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, marginTop: '2px' }}>{m.val}</div>
            </div>
          ))}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center', fontSize: '12px' }}>
          <strong>Status Breakdown:</strong>
          {Object.entries(wfSum.status_distribution || {}).map(([st, cnt]) => (
            <span key={st} style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
              <StatusBadge status={st} /> <strong className="tabular-nums">{cnt}</strong>
            </span>
          ))}
          {Object.keys(wfSum.status_distribution || {}).length === 0 && <span style={{ color: 'var(--color-text-muted)' }}>None recorded</span>}
        </div>
        <div style={{ marginTop: '8px', fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
          {wfSum.running_is_not_failure_note} {wfSum.stage_latency_note}
        </div>
      </div>

      {/* Per-Specialist Breakdown */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header"><span className="card-title">Specialist Agent Fresh Execution vs Cache Reuse & Model Usage</span></div>
        <div style={{ overflowX: 'auto' }}>
          <table className="enterprise-table">
            <thead>
              <tr>
                <th>Specialist</th>
                <th style={{ textAlign: 'right' }}>WF Runs</th>
                <th style={{ textAlign: 'right' }}>Fresh Compute</th>
                <th style={{ textAlign: 'right' }}>Cache Reuse</th>
                <th style={{ textAlign: 'right' }}>Cache Hit %</th>
                <th style={{ textAlign: 'right' }}>AI vs Det.</th>
                <th style={{ textAlign: 'right' }}>Failures</th>
                <th style={{ textAlign: 'right' }}>Median / P95</th>
                <th>Model Distribution & Version</th>
              </tr>
            </thead>
            <tbody>
              {specs.map((sp) => (
                <tr key={sp.agent_name}>
                  <td style={{ fontWeight: 700 }}>{sp.agent_name}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{sp.workflow_executions}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{sp.fresh_compute_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{sp.cache_reuse_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>{fmtPct(sp.cache_hit_rate_pct)}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{sp.ai_assisted_count} / {sp.deterministic_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', color: sp.failure_count > 0 ? 'var(--color-negative)' : 'inherit' }}>{sp.failure_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontSize: '11.5px' }}>
                    {sp.latency_stats?.sample_count > 0 ? `${fmtMs(sp.latency_stats.median_ms)} / ${fmtMs(sp.latency_stats.p95_ms)}` : 'Not Recorded'}
                  </td>
                  <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    <div>{Object.entries(sp.model_distribution || {}).map(([m, c]) => `${m} (${c})`).join(', ') || 'No saved rows'}</div>
                    <div style={{ color: 'var(--color-text-muted)' }}>Meth: {sp.active_methodology_version || 'N/A'}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Validation & Grounding Audit Table */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <span className="card-title">Report Schema, Grounding Validation & Persistence Audit</span>
          <span style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
            Instrumented: {valBlock.workflows_with_telemetry ?? 0} • Legacy: {valBlock.legacy_uninstrumented_workflows ?? 0} • Repairs: {valBlock.repair_attempts_count ?? 0}
          </span>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="enterprise-table">
            <thead>
              <tr><th>Workflow ID</th><th>Ticker</th><th>Schema Ver.</th><th>Schema Validation</th><th>Grounding Check</th><th>Repair</th><th>Fallback</th><th>Persistence</th></tr>
            </thead>
            <tbody>
              {(valBlock.recent_validation_audit || []).map((r) => (
                <tr key={r.workflow_id}>
                  <td><code>{r.workflow_id}</code></td>
                  <td style={{ fontWeight: 600 }}>{r.ticker}</td>
                  <td>v{r.output_schema_version}</td>
                  <td><StatusBadge status={r.schema_validation_status} /></td>
                  <td><StatusBadge status={r.grounding_validation_status} /></td>
                  <td>{r.repair_attempted === null ? 'Not Recorded' : (r.repair_attempted ? 'Yes' : 'No')}</td>
                  <td>{r.fallback_used === null ? 'Not Recorded' : (r.fallback_used ? 'Yes' : 'No')}</td>
                  <td><StatusBadge status={r.persistence_status} /></td>
                </tr>
              ))}
              {(valBlock.recent_validation_audit || []).length === 0 && (
                <tr><td colSpan={8} style={{ textAlign: 'center', padding: '18px', color: 'var(--color-text-muted)' }}>No workflow records in selected window.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AdminCopilotPanel({ data }) {
  if (!data) {
    return (
      <div className="enterprise-card" style={{ padding: '24px', color: 'var(--color-text-secondary)' }}>
        Loading Privacy-Safe Copilot Analytics...
      </div>
    );
  }
  const tu = data.token_usage || {};
  const stages = Object.entries(data.stage_timing_breakdown || {});

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div style={{ padding: '10px 14px', backgroundColor: '#EFF6FF', border: '1px solid #BFDBFE', borderRadius: '6px', fontSize: '12px', color: '#1E3A8A', display: 'flex', alignItems: 'center', gap: '8px' }}>
        <Shield size={15} />
        <span><strong>Privacy Governance:</strong> {data.privacy_guarantee}</span>
      </div>

      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Bot size={16} color="var(--color-primary)" />
            <span className="card-title">Copilot Logical Usage, Fast-Path Optimization & Actual Tokens ({data.window_label})</span>
          </div>
          <span className="badge badge-neutral">Retries Excluded: {data.duplicate_retry_rows_excluded ?? 0}</span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '10px', marginBottom: '14px' }}>
          {[
            { label: 'Conversations', val: data.conversations_created ?? 0 },
            { label: 'Unique Logical Turns', val: data.unique_logical_requests ?? 0 },
            { label: 'Fast-Path Turns (0 Tokens)', val: data.fast_path_turns ?? 0 },
            { label: 'AI-Synthesized Turns', val: data.ai_synthesized_turns ?? 0 },
            { label: 'Fallbacks / Failed', val: `${data.fallback_turns ?? 0} / ${data.failed_turns ?? 0}` },
            { label: 'Overall Median / P95', val: data.overall_latency?.sample_count ? `${fmtMs(data.overall_latency.median_ms)} / ${fmtMs(data.overall_latency.p95_ms)}` : 'Not Recorded' },
            { label: 'Fast-Path Median', val: fmtMs(data.fast_path_latency?.median_ms) },
            { label: 'AI-Path Median', val: fmtMs(data.ai_path_latency?.median_ms) },
            { label: 'Actual Total Tokens', val: tu.total_tokens != null ? tu.total_tokens.toLocaleString() : 'Not Available' },
            { label: 'PII Scrubbed Turns', val: data.pii_redaction_triggered_turns ?? 0 },
          ].map((k) => (
            <div key={k.label} style={{ padding: '10px 12px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-secondary)', textTransform: 'uppercase' }}>{k.label}</div>
              <div className="tabular-nums" style={{ fontSize: '16px', fontWeight: 700, marginTop: '2px' }}>{k.val}</div>
            </div>
          ))}
        </div>

        <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
          Token telemetry coverage: <strong>{tu.turns_with_recorded_usage ?? 0}</strong> turn(s) with recorded token counts (Prompt: {tu.prompt_tokens ?? 'Not Available'}, Completion: {tu.completion_tokens ?? 'Not Available'}) • <strong>{tu.turns_without_usage_telemetry ?? 0}</strong> legacy/uninstrumented turn(s). {tu.note}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Resolved Intent Distribution</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Intent Class</th><th style={{ textAlign: 'right' }}>Unique Turns</th></tr></thead>
            <tbody>
              {Object.entries(data.intent_distribution || {}).sort((a, b) => b[1] - a[1]).map(([intent, cnt]) => (
                <tr key={intent}>
                  <td><code>{intent}</code></td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 700 }}>{cnt}</td>
                </tr>
              ))}
              {Object.keys(data.intent_distribution || {}).length === 0 && (
                <tr><td colSpan={2} style={{ textAlign: 'center', color: 'var(--color-text-muted)', padding: '16px' }}>No Copilot requests in selected window.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Monotonic Execution Stage Latencies</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Stage</th><th style={{ textAlign: 'right' }}>Samples</th><th style={{ textAlign: 'right' }}>Median</th><th style={{ textAlign: 'right' }}>P95</th></tr></thead>
            <tbody>
              {stages.map(([st, stats]) => (
                <tr key={st}>
                  <td><code>{st}</code></td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{stats.sample_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{fmtMs(stats.median_ms)}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 600 }}>{fmtMs(stats.p95_ms)}</td>
                </tr>
              ))}
              {stages.length === 0 && (
                <tr><td colSpan={4} style={{ textAlign: 'center', color: 'var(--color-text-muted)', padding: '16px' }}>No stage timing metadata recorded in window.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AdminGovernancePanel({ data }) {
  if (!data) {
    return (
      <div className="enterprise-card" style={{ padding: '24px', color: 'var(--color-text-secondary)' }}>
        Loading Data Quality & API Governance State...
      </div>
    );
  }
  const rc = data.runtime_controls || {};
  const q = data.gemini_quota_state || {};
  const providers = data.provider_telemetry || [];
  const licensing = data.licensing_inventory || [];
  const integrity = data.integrity_checks || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      {/* Environment Runtime Switches & Live Gemini Quota Budgets */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Gauge size={16} color="var(--color-primary)" />
              <span className="card-title">Gemini App-Wide Quota Budget & Rate Governance</span>
            </div>
            <StatusBadge status={q.gemini_enabled ? 'ENABLED' : 'DISABLED'} />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12.5px' }}>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
                <span>Current-Minute RPM Budget</span>
                <strong className="tabular-nums">{q.rpm_used_current_window ?? 0} / {q.rpm_limit ?? 15}</strong>
              </div>
              <div style={{ height: '8px', backgroundColor: '#EEF2F6', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{ width: `${Math.min(100, ((q.rpm_used_current_window || 0) / Math.max(1, q.rpm_limit || 15)) * 100)}%`, height: '100%', backgroundColor: '#285B9E' }} />
              </div>
            </div>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
                <span>UTC Daily Request Budget (Process)</span>
                <strong className="tabular-nums">{q.rpd_used_process ?? 0} / {q.rpd_limit ?? 500}</strong>
              </div>
              <div style={{ height: '8px', backgroundColor: '#EEF2F6', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{ width: `${Math.min(100, ((q.rpd_used_process || 0) / Math.max(1, q.rpd_limit || 500)) * 100)}%`, height: '100%', backgroundColor: '#0284C7' }} />
              </div>
            </div>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
                <span>UTC Daily Token Ceiling (Process)</span>
                <strong className="tabular-nums">{(q.tokens_used_process ?? 0).toLocaleString()} / {(q.daily_token_budget ?? 500000).toLocaleString()}</strong>
              </div>
              <div style={{ height: '8px', backgroundColor: '#EEF2F6', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{ width: `${Math.min(100, ((q.tokens_used_process || 0) / Math.max(1, q.daily_token_budget || 500000)) * 100)}%`, height: '100%', backgroundColor: '#16A34A' }} />
              </div>
            </div>
            <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
              Shared Semaphore Limit: <strong>{q.concurrency_limit ?? 2}</strong> • Retry-After Cooldown Remaining: <strong>{q.retry_after_remaining_seconds ?? 0}s</strong> • Quota Blocks: <strong>{q.quota_blocks_process ?? 0}</strong>
            </div>
          </div>
        </div>

        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Provider Controls & Access Mode Flags (Zero Secrets Exposed)</span></div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', fontSize: '12px' }}>
            {[
              ['Gemini AI Synthesis', rc.gemini_enabled],
              ['Gemini Key Present', rc.gemini_api_configured],
              ['Market Data (yfinance)', rc.market_data_provider_enabled],
              ['Financial News (RSS)', rc.news_provider_enabled],
              ['IR Document Scraper', rc.document_scraper_enabled],
              ['Background Scheduler', rc.scheduler_enabled],
              ['Public Registration', rc.public_registration_enabled],
              ['Academic Demo Lock', rc.academic_demo_mode],
            ].map(([lbl, flag]) => (
              <div key={lbl} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', backgroundColor: '#F8FAFC', borderRadius: '4px' }}>
                <span>{lbl}</span>
                <StatusBadge status={flag ? 'ACTIVE' : 'DISABLED'} />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Per-Provider Telemetry */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header"><span className="card-title">Persisted External Provider Telemetry ({data.window_label})</span></div>
        <div style={{ overflowX: 'auto' }}>
          <table className="enterprise-table">
            <thead>
              <tr><th>Provider</th><th style={{ textAlign: 'right' }}>Calls</th><th style={{ textAlign: 'right' }}>Success</th><th style={{ textAlign: 'right' }}>429 Rate Limit</th><th style={{ textAlign: 'right' }}>Timeouts</th><th style={{ textAlign: 'right' }}>Failed / Blocked</th><th style={{ textAlign: 'right' }}>Median Latency</th><th>Last Error Category</th></tr>
            </thead>
            <tbody>
              {providers.map((p) => (
                <tr key={p.provider_name}>
                  <td style={{ fontWeight: 700 }}><code>{p.provider_name}</code></td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{p.total_calls}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', color: 'var(--color-positive)' }}>{p.success_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{p.rate_limited_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{p.timeout_count}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{(p.failed_count || 0) + (p.quota_blocked_count || 0) + (p.disabled_count || 0)}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{fmtMs(p.latency_stats?.median_ms)}</td>
                  <td style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>{p.last_error_category || 'None'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* API Licensing & Commercial Usage-Rights Inventory */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header"><span className="card-title">API Licensing & Commercial Production Readiness Inventory</span></div>
        <div style={{ overflowX: 'auto' }}>
          <table className="enterprise-table">
            <thead><tr><th>Provider</th><th>Scope</th><th>Status</th><th>Redistribution</th><th>Production Licensing Action</th></tr></thead>
            <tbody>
              {licensing.map((item) => (
                <tr key={item.provider_id}>
                  <td style={{ fontWeight: 700 }}>{item.provider_name}</td>
                  <td style={{ fontSize: '11.5px' }}>{item.data_scope}</td>
                  <td><StatusBadge status={item.commercial_status} /></td>
                  <td style={{ fontSize: '11.5px' }}>{item.redistribution_allowed}</td>
                  <td style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>{item.production_action_required}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Extended Automated Integrity Checks */}
      {integrity.checks && (
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <span className="card-title">Extended Data Quality & Isolation Checks</span>
            <StatusBadge status={integrity.overall_status} />
          </div>
          <table className="enterprise-table">
            <thead><tr><th>Check</th><th>Status</th><th>Details</th></tr></thead>
            <tbody>
              {integrity.checks.map((c) => (
                <tr key={c.check_id}>
                  <td style={{ fontWeight: 600 }}>{c.label}</td>
                  <td><StatusBadge status={c.status} /></td>
                  <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>{c.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function AdminEvaluationPanel({ data }) {
  if (!data) {
    return (
      <div className="enterprise-card" style={{ padding: '24px', color: 'var(--color-text-secondary)' }}>
        Loading System Evaluation Baseline...
      </div>
    );
  }
  if (data.status === 'NOT_MEASURED') {
    return (
      <div className="enterprise-card" style={{ padding: '24px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
          <FlaskConical size={18} color="var(--color-warning)" />
          <strong style={{ fontSize: '14px' }}>System Evaluation Baseline Not Yet Measured</strong>
        </div>
        <p style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)', margin: 0 }}>{data.message}</p>
      </div>
    );
  }

  const fin = data.financial_evaluation || {};
  const tech = data.technical_evaluation || {};
  const risk = data.risk_evaluation || {};
  const wfRel = data.workflow_reliability || {};
  const aiScen = data.ai_grounding_scenarios || [];
  const bench = data.copilot_benchmark || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <FlaskConical size={16} color="var(--color-primary)" />
            <span className="card-title">Independent System Evaluation Matrix</span>
          </div>
          <span style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
            Measured: {data.generated_at ? new Date(data.generated_at).toLocaleString('en-IN') : 'N/A'} • Run Scope: {data.environment_scope || 'stock_analyst_test'}
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
          {[
            { title: 'Financial Ratio Parity', pass: fin.passed_checks, total: fin.total_checks, maxErr: fin.max_abs_diff },
            { title: 'Technical Indicator Parity', pass: tech.passed_checks, total: tech.total_checks, maxErr: tech.max_abs_diff },
            { title: 'Risk Metric Parity (Vol/DD/VaR)', pass: risk.passed_checks, total: risk.total_checks, maxErr: risk.max_abs_diff },
            { title: 'Workflow & Degradation Matrix', pass: wfRel.passed_checks, total: wfRel.total_checks, maxErr: null },
          ].map((box) => (
            <div key={box.title} style={{ padding: '12px 14px', backgroundColor: '#F8FAFC', borderRadius: '4px', border: '1px solid var(--color-border-subtle)' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-secondary)' }}>{box.title}</div>
              <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: box.pass === box.total && box.total > 0 ? 'var(--color-positive)' : 'var(--color-text-primary)', marginTop: '4px' }}>
                {box.pass ?? 0} / {box.total ?? 0} Passed
              </div>
              {box.maxErr != null && (
                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>Max Error: {box.maxErr}</div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Reference Financial Checks Sample */}
      <div className="enterprise-card" style={{ marginBottom: 0 }}>
        <div className="card-header"><span className="card-title">Independent Python Reference vs Application Results</span></div>
        <div style={{ overflowX: 'auto' }}>
          <table className="enterprise-table">
            <thead><tr><th>Domain</th><th>Metric</th><th style={{ textAlign: 'right' }}>Expected</th><th style={{ textAlign: 'right' }}>Actual</th><th style={{ textAlign: 'right' }}>Abs Diff</th><th>Status</th></tr></thead>
            <tbody>
              {[...(fin.cases || []), ...(tech.cases || []), ...(risk.cases || [])].map((c, idx) => (
                <tr key={`${c.metric}-${idx}`}>
                  <td><span className="badge badge-neutral">{c.domain}</span></td>
                  <td style={{ fontWeight: 600 }}>{c.metric}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{c.expected}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{c.actual}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{c.abs_diff}</td>
                  <td><StatusBadge status={c.passed ? 'PASSED' : 'FAILED'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* AI Grounding Scenarios & Copilot Benchmark */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '16px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">AI Grounding, Schema & Safety Evaluation</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Scenario</th><th>Outcome</th></tr></thead>
            <tbody>
              {aiScen.map((s) => (
                <tr key={s.scenario_id}>
                  <td>
                    <div style={{ fontWeight: 600 }}>{s.label}</div>
                    <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{s.observation}</div>
                  </td>
                  <td><StatusBadge status={s.passed ? 'PASSED' : 'FAILED'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header"><span className="card-title">Copilot Before vs After Fast-Path Benchmark</span></div>
          <table className="enterprise-table">
            <thead><tr><th>Query</th><th style={{ textAlign: 'right' }}>Before (ms / tok)</th><th style={{ textAlign: 'right' }}>After (ms / tok)</th></tr></thead>
            <tbody>
              {(bench.comparisons || []).map((row) => (
                <tr key={row.query_id}>
                  <td><code>{row.query_id}</code></td>
                  <td className="tabular-nums" style={{ textAlign: 'right' }}>{row.before_ms} ms / {row.before_tokens ?? 'N/A'}</td>
                  <td className="tabular-nums" style={{ textAlign: 'right', fontWeight: 700, color: 'var(--color-positive)' }}>{row.after_ms} ms / {row.after_tokens ?? 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
