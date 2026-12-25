import React, { useState, useEffect, useRef, useCallback } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Database,
  Activity,
  Calendar,
  RefreshCw,
  LogOut,
  AlertTriangle,
  CheckCircle2,
  ArrowLeft,
  Clock,
  Download,
  ExternalLink,
  Cpu,
  Bot,
  Shield,
  FlaskConical
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { BRANDING } from '../../config/branding';
import { ErrorBoundary } from '../../components/common/ErrorBoundary';
import {
  AdminOverviewAnalyticsPanel,
  AdminAgentsPanel,
  AdminCopilotPanel,
  AdminGovernancePanel,
  AdminEvaluationPanel,
} from '../../components/admin/AdminAnalyticsPanels';

const ADMIN_NAV = [
  { path: '/admin/overview', label: 'Platform Overview', icon: LayoutDashboard },
  { path: '/admin/agents', label: 'AI & Agent Analytics', icon: Cpu },
  { path: '/admin/copilot', label: 'Copilot Analytics', icon: Bot },
  { path: '/admin/governance', label: 'Data Quality & API Governance', icon: Shield },
  { path: '/admin/evaluation', label: 'System Evaluation', icon: FlaskConical },
  { path: '/admin/users', label: 'Users', icon: Users },
  { path: '/admin/database-health', label: 'Database Health', icon: Database },
  { path: '/admin/activity', label: 'Login & Search Activity', icon: Activity },
  { path: '/admin/demo-requests', label: 'Demo Requests', icon: Calendar }
];

export function AdminDashboard() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  // Polling & global date window settings (default 30 seconds, IST All Time)
  const [pollSeconds, setPollSeconds] = useState(30);
  const [dateWindow, setDateWindow] = useState('all');
  const inFlightRef = useRef(false);

  // Live state
  const [overview, setOverview] = useState(null);
  const [analyticsOverview, setAnalyticsOverview] = useState(null);
  const [analyticsAgents, setAnalyticsAgents] = useState(null);
  const [analyticsCopilot, setAnalyticsCopilot] = useState(null);
  const [analyticsGovernance, setAnalyticsGovernance] = useState(null);
  const [analyticsEvaluation, setAnalyticsEvaluation] = useState(null);
  const [usersData, setUsersData] = useState({ items: [], total_count: 0 });
  const [usersPage, setUsersPage] = useState(0);

  const [loginData, setLoginData] = useState({ items: [], total_count: 0 });
  const [loginPage, setLoginPage] = useState(0);

  const [searchData, setSearchData] = useState({ items: [], total_count: 0 });
  const [searchPage, setSearchPage] = useState(0);

  const [workflowData, setWorkflowData] = useState({ items: [], total_count: 0 });
  const [workflowPage, setWorkflowPage] = useState(0);

  const [demoData, setDemoData] = useState({ items: [], total_count: 0 });
  const [demoPage, setDemoPage] = useState(0);

  const [sourcesData, setSourcesData] = useState({ sources: [], recent_research_tasks: [] });

  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [downloadingWfId, setDownloadingWfId] = useState(null);
  const [error, setError] = useState(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState(null);

  const pageSize = 15;

  const fetchDashboardData = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setIsLoading(true);
    setIsRefreshing(true);

    try {
      const [ov, usr, lgn, srch, demo, src, wfRes, aOv, aAg, aCop, aGov, aEval] = await Promise.all([
        api.getAdminOverview(),
        api.getAdminUsers({ limit: pageSize, offset: usersPage * pageSize }),
        api.getAdminLoginHistory({ limit: pageSize, offset: loginPage * pageSize }),
        api.getAdminSearchHistory({ limit: pageSize, offset: searchPage * pageSize }),
        api.getAdminDemoRequests({ limit: pageSize, offset: demoPage * pageSize }),
        api.getAdminDataSources(),
        api.getAdminWorkflows({ limit: pageSize, offset: workflowPage * pageSize }),
        api.getAdminAnalyticsOverview(dateWindow),
        api.getAdminAnalyticsAgents(dateWindow),
        api.getAdminAnalyticsCopilot(dateWindow),
        api.getAdminAnalyticsGovernance(dateWindow),
        api.getAdminAnalyticsEvaluation(),
      ]);

      setOverview(ov);
      setUsersData(usr);
      setLoginData(lgn);
      setSearchData(srch);
      setDemoData(demo);
      setSourcesData(src);
      setWorkflowData(wfRes);
      setAnalyticsOverview(aOv);
      setAnalyticsAgents(aAg);
      setAnalyticsCopilot(aCop);
      setAnalyticsGovernance(aGov);
      setAnalyticsEvaluation(aEval);
      setError(null);
      setLastRefreshedAt(new Date());
    } catch (err) {
      setError(err.message || 'Unable to retrieve database monitoring state.');
    } finally {
      inFlightRef.current = false;
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, [usersPage, loginPage, searchPage, demoPage, workflowPage, dateWindow]);

  // Initial load and automatic cleanup polling
  useEffect(() => {
    fetchDashboardData(false);

    if (pollSeconds <= 0) return;
    const timer = setInterval(() => {
      fetchDashboardData(true);
    }, pollSeconds * 1000);

    return () => {
      clearInterval(timer);
    };
  }, [fetchDashboardData, pollSeconds]);

  const handleDemoStatusChange = async (requestId, newStatus) => {
    try {
      await api.updateAdminDemoStatus(requestId, newStatus);
      await fetchDashboardData(true);
    } catch (err) {
      setError(`Failed to update demo status: ${err.message}`);
    }
  };

  const handleDownloadWorkflowPdf = async (wf) => {
    if (!wf?.workflow_id || downloadingWfId) return;
    setDownloadingWfId(wf.workflow_id);
    try {
      const dateStr = (wf.report_generated_at || wf.completed_at || wf.created_at || '').slice(0, 10) || 'report';
      const fallback = `EquityLens_${(wf.ticker || 'EQUITY').toUpperCase()}_${dateStr}_${wf.workflow_id}.pdf`;
      await api.downloadResearchWorkflowPdf(wf.workflow_id, fallback);
    } catch (err) {
      setError(`Failed to export workflow PDF: ${err.message}`);
    } finally {
      setDownloadingWfId(null);
    }
  };

  const activeSection = location.pathname;
  const activeNavMeta = ADMIN_NAV.find((item) => activeSection.startsWith(item.path)) || ADMIN_NAV[0];
  const counts = overview?.counts || {};
  const dbInfo = overview?.database || {};

  return (
    <div className="app-shell">
      {/* Admin Top Header */}
      <header className="top-navbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div style={{ width: '28px', height: '28px', borderRadius: '5px', backgroundColor: '#285B9E', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: '14px' }}>
              E
            </div>
            <span style={{ fontWeight: 700, fontSize: '15px', color: '#FFFFFF' }}>
              {BRANDING.productName} Admin Console
            </span>
          </div>
          <button
            type="button"
            onClick={() => navigate('/app/overview')}
            style={{
              background: 'rgba(255,255,255,0.1)',
              border: '1px solid rgba(255,255,255,0.2)',
              color: '#E2E8F0',
              fontSize: '12px',
              padding: '4px 10px',
              borderRadius: '4px',
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px'
            }}
          >
            <ArrowLeft size={12} /> Research Workspace
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          {/* Global Date Window Filter (IST) */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#CBD5E1' }}>
            <span>Window (IST):</span>
            <select
              aria-label="Analytics date window"
              value={dateWindow}
              onChange={(e) => setDateWindow(e.target.value)}
              style={{
                backgroundColor: '#1F385A',
                color: '#FFFFFF',
                border: '1px solid rgba(255,255,255,0.2)',
                borderRadius: '4px',
                padding: '3px 6px',
                fontSize: '12px'
              }}
            >
              <option value="today">Today</option>
              <option value="7d">Last 7 Days</option>
              <option value="30d">Last 30 Days</option>
              <option value="all">All Time</option>
            </select>
          </div>

          {/* Polling Interval Selector */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#CBD5E1' }}>
            <Clock size={13} />
            <span>Auto-refresh:</span>
            <select
              aria-label="Polling interval"
              value={pollSeconds}
              onChange={(e) => setPollSeconds(Number(e.target.value))}
              style={{
                backgroundColor: '#1F385A',
                color: '#FFFFFF',
                border: '1px solid rgba(255,255,255,0.2)',
                borderRadius: '4px',
                padding: '3px 6px',
                fontSize: '12px'
              }}
            >
              <option value={15}>15s</option>
              <option value={30}>30s</option>
              <option value={60}>60s</option>
              <option value={0}>Paused</option>
            </select>
          </div>

          <button
            type="button"
            onClick={() => fetchDashboardData(true)}
            disabled={isRefreshing}
            className="btn btn-secondary"
            style={{ padding: '4px 10px', fontSize: '12px', backgroundColor: 'rgba(255,255,255,0.1)', color: '#FFFFFF', borderColor: 'rgba(255,255,255,0.2)' }}
          >
            <RefreshCw size={12} className={isRefreshing ? 'spin-animation' : ''} /> Sync
          </button>

          <span style={{ fontSize: '12px', color: '#CBD5E1' }}>{user?.full_name}</span>
          <button
            type="button"
            onClick={logout}
            style={{ background: 'none', border: 'none', color: '#FCA5A5', fontSize: '12px', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
          >
            <LogOut size={13} /> Sign Out
          </button>
        </div>
      </header>

      <div className="body-container">
        {/* Admin Sidebar */}
        <aside className="sidebar" style={{ overflowY: 'auto' }}>
          <div style={{ padding: '14px 14px 6px', fontSize: '11px', fontWeight: 700, color: 'var(--color-text-secondary)', letterSpacing: '0.04em' }}>
            ADMINISTRATION
          </div>
          <nav style={{ display: 'flex', flexDirection: 'column', gap: '2px', padding: '0 8px' }}>
            {ADMIN_NAV.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  style={({ isActive }) => ({
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '8px 12px',
                    borderRadius: 'var(--radius-xs)',
                    fontSize: '13px',
                    fontWeight: isActive ? 600 : 500,
                    textDecoration: 'none',
                    color: isActive ? 'var(--color-primary)' : 'var(--color-text-primary)',
                    backgroundColor: isActive ? 'var(--color-primary-subtle)' : 'transparent',
                    borderLeft: isActive ? '3px solid var(--color-primary)' : '3px solid transparent'
                  })}
                >
                  <Icon size={15} />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          <div style={{ marginTop: 'auto', padding: '14px', borderTop: '1px solid var(--color-border)', fontSize: '11px', color: 'var(--color-text-secondary)' }}>
            <div><strong>DB Status:</strong> {dbInfo.connected ? 'Connected' : error ? 'Error / Stale' : 'Checking'}</div>
            <div style={{ marginTop: '4px' }}>
              <strong>Last Updated:</strong><br />
              {lastRefreshedAt ? lastRefreshedAt.toLocaleTimeString('en-IN') : 'Pending'}
            </div>
          </div>
        </aside>

        {/* Admin Viewport */}
        <main className="main-content">
          <ErrorBoundary fallbackTitle="Admin Dashboard Error">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '8px' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)', margin: 0 }}>
                {activeNavMeta.label}
              </h1>
              <span className="badge badge-neutral">Admin Telemetry</span>
            </div>
            {/* Connection / Stale Warning */}
            {error && (
              <div
                role="alert"
                style={{
                  padding: '12px 16px',
                  backgroundColor: 'var(--color-negative-bg)',
                  border: '1px solid var(--color-negative-subtle)',
                  borderRadius: '4px',
                  color: 'var(--color-negative)',
                  fontSize: '13px',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '10px',
                  marginBottom: '16px'
                }}
              >
                <AlertTriangle size={16} />
                <span><strong>Database Monitoring Warning:</strong> {error}. Displayed metrics may be stale.</span>
              </div>
            )}

            {/* Status Strip */}
            <div
              className="enterprise-card"
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '12px',
                padding: '14px 20px'
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                {dbInfo.connected ? (
                  <CheckCircle2 size={18} color="var(--color-positive)" />
                ) : (
                  <AlertTriangle size={18} color="var(--color-negative)" />
                )}
                <div>
                  <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                    PostgreSQL Database: {dbInfo.connected ? 'Connected & Verified' : 'Unavailable'}
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                    {dbInfo.version || 'Awaiting response'} {dbInfo.verification_duration_ms ? `• Latency: ${dbInfo.verification_duration_ms} ms` : ''}
                  </div>
                </div>
              </div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                Last verified: <strong>{lastRefreshedAt ? lastRefreshedAt.toLocaleString('en-IN') : 'Loading...'}</strong>
              </div>
            </div>

            {isLoading && !overview ? (
              <div className="enterprise-card" style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-secondary)' }}>
                Retrieving live PostgreSQL metrics...
              </div>
            ) : (
              <>
                {/* OVERVIEW SECTION */}
                {(activeSection === '/admin/overview' || activeSection === '/admin') && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                    <AdminOverviewAnalyticsPanel data={analyticsOverview} />

                    {/* Recent Activity Previews */}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '16px' }}>
                      <div className="enterprise-card" style={{ marginBottom: 0 }}>
                        <div className="card-header">
                          <span className="card-title">Recent Login Events</span>
                          <NavLink to="/admin/activity" style={{ fontSize: '12px', color: 'var(--color-primary)' }}>View all →</NavLink>
                        </div>
                        <table className="enterprise-table">
                          <thead>
                            <tr><th>Email</th><th>Status</th><th>Time</th></tr>
                          </thead>
                          <tbody>
                            {loginData.items.slice(0, 5).map((l) => (
                              <tr key={l.id}>
                                <td style={{ fontSize: '12px' }}>{l.attempted_email || '—'}</td>
                                <td>
                                  <span className={`badge ${l.login_status === 'SUCCESS' ? 'badge-success' : 'badge-danger'}`} style={{ fontSize: '10px' }}>
                                    {l.login_status}
                                  </span>
                                </td>
                                <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                                  {l.attempted_at ? new Date(l.attempted_at).toLocaleString('en-IN') : ''}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <div className="enterprise-card" style={{ marginBottom: 0 }}>
                        <div className="card-header">
                          <span className="card-title">Recent Searches</span>
                          <NavLink to="/admin/activity" style={{ fontSize: '12px', color: 'var(--color-primary)' }}>View all →</NavLink>
                        </div>
                        <table className="enterprise-table">
                          <thead>
                            <tr><th>User</th><th>Query</th><th>Selected</th><th>Status</th></tr>
                          </thead>
                          <tbody>
                            {searchData.items.slice(0, 5).map((s) => (
                              <tr key={s.id}>
                                <td style={{ fontSize: '12px' }}>{s.user_name}</td>
                                <td style={{ fontSize: '12px', fontWeight: 600 }}>{s.search_query}</td>
                                <td style={{ fontSize: '12px' }}>{s.stock_ticker ? `${s.stock_ticker}` : '—'}</td>
                                <td><span className="badge badge-neutral" style={{ fontSize: '10px' }}>{s.status}</span></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <div className="enterprise-card" style={{ marginBottom: 0 }}>
                        <div className="card-header">
                          <span className="card-title">Recent Comprehensive Workflows ({workflowData.total_count})</span>
                          <NavLink to="/admin/activity" style={{ fontSize: '12px', color: 'var(--color-primary)' }}>Audit all →</NavLink>
                        </div>
                        <table className="enterprise-table">
                          <thead>
                            <tr><th>Security</th><th>User</th><th>Status</th><th>Report DB</th><th style={{ textAlign: 'right' }}>Actions</th></tr>
                          </thead>
                          <tbody>
                            {workflowData.items.slice(0, 5).map((wf) => (
                              <tr key={wf.workflow_id}>
                                <td style={{ fontSize: '12px', fontWeight: 600 }}>{wf.ticker} ({wf.analysis_period?.toUpperCase()})</td>
                                <td style={{ fontSize: '12px' }}>{wf.user_name}</td>
                                <td><span className={`badge ${wf.execution_status === 'COMPLETED' ? 'badge-success' : wf.execution_status === 'PARTIAL' ? 'badge-warning' : 'badge-danger'}`} style={{ fontSize: '10px' }}>{wf.execution_status}</span></td>
                                <td><span className={`badge ${wf.is_report_persisted ? 'badge-success' : 'badge-neutral'}`} style={{ fontSize: '10px' }}>{wf.is_report_persisted ? 'Persisted' : 'None'}</span></td>
                                <td style={{ textAlign: 'right' }}>
                                  <div style={{ display: 'inline-flex', gap: '4px', alignItems: 'center' }}>
                                    <NavLink to={`/app/comprehensive-research?workflow_id=${encodeURIComponent(wf.workflow_id)}`} style={{ fontSize: '11px', color: 'var(--color-primary)', textDecoration: 'none', fontWeight: 600 }}>View</NavLink>
                                    {wf.is_report_persisted && (
                                      <button type="button" onClick={() => handleDownloadWorkflowPdf(wf)} disabled={Boolean(downloadingWfId)} className="btn btn-secondary" style={{ padding: '2px 6px', fontSize: '10px' }}>PDF</button>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                )}

                {/* AI & AGENT ANALYTICS */}
                {activeSection === '/admin/agents' && (
                  <AdminAgentsPanel data={analyticsAgents} />
                )}

                {/* COPILOT ANALYTICS */}
                {activeSection === '/admin/copilot' && (
                  <AdminCopilotPanel data={analyticsCopilot} />
                )}

                {/* DATA QUALITY & API GOVERNANCE */}
                {activeSection === '/admin/governance' && (
                  <AdminGovernancePanel data={analyticsGovernance} />
                )}

                {/* SYSTEM EVALUATION */}
                {activeSection === '/admin/evaluation' && (
                  <AdminEvaluationPanel data={analyticsEvaluation} />
                )}

                {/* USERS SECTION */}
                {activeSection === '/admin/users' && (
                  <div className="enterprise-card" style={{ marginBottom: 0 }}>
                    <div className="card-header">
                      <span className="card-title">Registered Users ({usersData.total_count})</span>
                    </div>
                    <div style={{ overflowX: 'auto' }}>
                      <table className="enterprise-table">
                        <thead>
                          <tr>
                            <th>ID</th>
                            <th>Full Name</th>
                            <th>Email</th>
                            <th>Organization</th>
                            <th>Role</th>
                            <th>Status</th>
                            <th>Registered</th>
                            <th>Last Login</th>
                          </tr>
                        </thead>
                        <tbody>
                          {usersData.items.map((u) => (
                            <tr key={u.id}>
                              <td className="tabular-nums">{u.id}</td>
                              <td style={{ fontWeight: 600 }}>{u.full_name}</td>
                              <td>{u.email}</td>
                              <td>{u.organization || '—'}</td>
                              <td><span className={`badge ${u.role === 'ADMIN' ? 'badge-warning' : 'badge-neutral'}`}>{u.role}</span></td>
                              <td><span className={`badge ${u.is_active ? 'badge-success' : 'badge-danger'}`}>{u.is_active ? 'ACTIVE' : 'DISABLED'}</span></td>
                              <td style={{ fontSize: '12px' }}>{u.created_at ? new Date(u.created_at).toLocaleString('en-IN') : '—'}</td>
                              <td style={{ fontSize: '12px' }}>{u.last_login_at ? new Date(u.last_login_at).toLocaleString('en-IN') : 'Never'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '12px' }}>
                      <button type="button" className="btn btn-secondary" disabled={usersPage === 0} onClick={() => setUsersPage((p) => p - 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Previous</button>
                      <button type="button" className="btn btn-secondary" disabled={(usersPage + 1) * pageSize >= usersData.total_count} onClick={() => setUsersPage((p) => p + 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Next</button>
                    </div>
                  </div>
                )}

                {/* DATABASE HEALTH & DATA SOURCES */}
                {activeSection === '/admin/database-health' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                    <div className="enterprise-card" style={{ marginBottom: 0 }}>
                      <div className="card-header">
                        <span className="card-title">Data Sources & Adapters</span>
                        {sourcesData.integrity_checks && (
                          <span className={`badge ${sourcesData.integrity_checks.overall_status === 'HEALTHY' ? 'badge-success' : sourcesData.integrity_checks.overall_status === 'DEGRADED' ? 'badge-danger' : 'badge-warning'}`}>
                            Health: {sourcesData.integrity_checks.overall_status}
                          </span>
                        )}
                      </div>
                      <table className="enterprise-table">
                        <thead>
                          <tr><th>Source</th><th>Category</th><th>Status</th><th>Global Records</th><th>Per-Stock Breakdown</th><th>Last Success / Failure</th><th>Notes</th></tr>
                        </thead>
                        <tbody>
                          {(sourcesData.sources || []).map((s) => (
                            <tr key={s.id}>
                              <td style={{ fontWeight: 600 }}>{s.name}</td>
                              <td><span className="badge badge-neutral">{s.category}</span></td>
                              <td><span className={`badge ${s.status === 'AVAILABLE' ? 'badge-success' : s.status === 'FAILED' ? 'badge-danger' : 'badge-warning'}`}>{s.status}</span></td>
                              <td className="tabular-nums">{s.global_stored_count ?? s.record_count}</td>
                              <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                                {(s.per_stock_counts || []).length > 0
                                  ? s.per_stock_counts.map((pc) => `${pc.ticker}: ${pc.count}`).join(' • ')
                                  : (s.last_stock_record_count != null ? `Latest: ${s.last_stock_record_count}` : '—')}
                              </td>
                              <td style={{ fontSize: '11px' }}>
                                <div>OK: {s.last_successful_retrieval ? new Date(s.last_successful_retrieval).toLocaleString('en-IN') : 'N/A'}</div>
                                {s.last_failed_retrieval && (
                                  <div style={{ color: 'var(--color-negative)' }}>Fail: {new Date(s.last_failed_retrieval).toLocaleString('en-IN')}</div>
                                )}
                              </td>
                              <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>{s.error_message || 'Operational'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {sourcesData.integrity_checks && (
                      <div className="enterprise-card" style={{ marginBottom: 0 }}>
                        <div className="card-header">
                          <span className="card-title">Automated Database Integrity Checks</span>
                          <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                            {sourcesData.integrity_checks.duration_ms} ms
                          </span>
                        </div>
                        <table className="enterprise-table">
                          <thead>
                            <tr><th>Check</th><th>Status</th><th>Diagnostic Details</th></tr>
                          </thead>
                          <tbody>
                            {(sourcesData.integrity_checks.checks || []).map((chk) => (
                              <tr key={chk.check_id}>
                                <td style={{ fontWeight: 600 }}>{chk.label}</td>
                                <td>
                                  <span className={`badge ${chk.status === 'PASS' ? 'badge-success' : chk.status === 'FAIL' ? 'badge-danger' : chk.status === 'INFO' ? 'badge-neutral' : 'badge-warning'}`}>
                                    {chk.status}
                                  </span>
                                </td>
                                <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>{chk.details}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    <div className="enterprise-card" style={{ marginBottom: 0 }}>
                      <div className="card-header">
                        <span className="card-title">Recent Ingestion Jobs & Research Tasks</span>
                      </div>
                      <table className="enterprise-table">
                        <thead>
                          <tr><th>Task ID</th><th>Security</th><th>User</th><th>Requested Agents</th><th>Status</th><th>Timestamp</th></tr>
                        </thead>
                        <tbody>
                          {(sourcesData.recent_research_tasks || []).map((t) => (
                            <tr key={t.id}>
                              <td className="tabular-nums">{t.id}</td>
                              <td style={{ fontWeight: 600 }}>{t.ticker}</td>
                              <td>{t.user_name}</td>
                              <td>{t.requested_agents}</td>
                              <td><span className="badge badge-success">{t.status}</span></td>
                              <td style={{ fontSize: '12px' }}>{t.created_at ? new Date(t.created_at).toLocaleString('en-IN') : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* LOGIN & SEARCH ACTIVITY */}
                {activeSection === '/admin/activity' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                    <div className="enterprise-card" style={{ marginBottom: 0 }}>
                      <div className="card-header">
                        <span className="card-title">Login Activity Audit ({loginData.total_count})</span>
                      </div>
                      <table className="enterprise-table">
                        <thead>
                          <tr><th>ID</th><th>User</th><th>Email Attempted</th><th>Outcome</th><th>Failure Category</th><th>Timestamp</th></tr>
                        </thead>
                        <tbody>
                          {loginData.items.map((l) => (
                            <tr key={l.id}>
                              <td className="tabular-nums">{l.id}</td>
                              <td>{l.user_name || '—'}</td>
                              <td>{l.attempted_email || '—'}</td>
                              <td><span className={`badge ${l.login_status === 'SUCCESS' ? 'badge-success' : 'badge-danger'}`}>{l.login_status}</span></td>
                              <td style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>{l.failure_category || '—'}</td>
                              <td style={{ fontSize: '12px' }}>{l.attempted_at ? new Date(l.attempted_at).toLocaleString('en-IN') : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '12px' }}>
                        <button type="button" className="btn btn-secondary" disabled={loginPage === 0} onClick={() => setLoginPage((p) => p - 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Previous</button>
                        <button type="button" className="btn btn-secondary" disabled={(loginPage + 1) * pageSize >= loginData.total_count} onClick={() => setLoginPage((p) => p + 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Next</button>
                      </div>
                    </div>

                    <div className="enterprise-card" style={{ marginBottom: 0 }}>
                      <div className="card-header">
                        <span className="card-title">Company Search Activity ({searchData.total_count})</span>
                      </div>
                      <table className="enterprise-table">
                        <thead>
                          <tr><th>ID</th><th>User</th><th>Query</th><th>Selected Stock</th><th>Results</th><th>Status</th><th>Timestamp</th></tr>
                        </thead>
                        <tbody>
                          {searchData.items.map((s) => (
                            <tr key={s.id}>
                              <td className="tabular-nums">{s.id}</td>
                              <td>{s.user_name} {s.user_email ? `(${s.user_email})` : ''}</td>
                              <td style={{ fontWeight: 600 }}>{s.search_query}</td>
                              <td>{s.stock_ticker ? `${s.stock_ticker} (${s.exchange})` : '—'}</td>
                              <td className="tabular-nums">{s.result_count}</td>
                              <td><span className="badge badge-neutral">{s.status}</span></td>
                              <td style={{ fontSize: '12px' }}>{s.searched_at ? new Date(s.searched_at).toLocaleString('en-IN') : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '12px' }}>
                        <button type="button" className="btn btn-secondary" disabled={searchPage === 0} onClick={() => setSearchPage((p) => p - 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Previous</button>
                        <button type="button" className="btn btn-secondary" disabled={(searchPage + 1) * pageSize >= searchData.total_count} onClick={() => setSearchPage((p) => p + 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Next</button>
                      </div>
                    </div>

                    <div className="enterprise-card" style={{ marginBottom: 0 }}>
                      <div className="card-header">
                        <span className="card-title">Comprehensive Research Reports Registry ({workflowData.total_count})</span>
                      </div>
                      <div style={{ overflowX: 'auto' }}>
                        <table className="enterprise-table">
                          <thead>
                            <tr>
                              <th>Workflow ID</th>
                              <th>Company &amp; Ticker</th>
                              <th>User</th>
                              <th>Period</th>
                              <th>Status</th>
                              <th>Report DB</th>
                              <th>Schema / Method</th>
                              <th>Generated</th>
                              <th style={{ textAlign: 'right' }}>Actions</th>
                            </tr>
                          </thead>
                          <tbody>
                            {workflowData.items.map((wf) => (
                              <tr key={wf.workflow_id}>
                                <td style={{ fontSize: '11px', fontFamily: 'monospace' }}>{wf.workflow_id}</td>
                                <td>
                                  <div style={{ fontWeight: 600, fontSize: '12px' }}>{wf.ticker}</div>
                                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{wf.company_name}</div>
                                </td>
                                <td style={{ fontSize: '12px' }}>{wf.user_name}</td>
                                <td style={{ fontSize: '12px' }}>{wf.analysis_period?.toUpperCase()}</td>
                                <td>
                                  <span className={`badge ${wf.execution_status === 'COMPLETED' ? 'badge-success' : wf.execution_status === 'PARTIAL' ? 'badge-warning' : 'badge-danger'}`}>
                                    {wf.execution_status}
                                  </span>
                                </td>
                                <td>
                                  <span className={`badge ${wf.is_report_persisted ? 'badge-success' : wf.execution_status === 'FAILED' ? 'badge-danger' : 'badge-neutral'}`}>
                                    {wf.is_report_persisted ? 'Persisted' : (wf.execution_status === 'COMPLETED' || wf.execution_status === 'PARTIAL') ? 'Missing' : 'N/A'}
                                  </span>
                                </td>
                                <td style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                                  v{wf.report_schema_version || '1.0'} • {wf.supervisor_version || 'legacy'}
                                </td>
                                <td style={{ fontSize: '12px' }}>
                                  {(wf.report_generated_at || wf.completed_at || wf.created_at)
                                    ? new Date(wf.report_generated_at || wf.completed_at || wf.created_at).toLocaleString('en-IN')
                                    : '—'}
                                </td>
                                <td style={{ textAlign: 'right' }}>
                                  <div style={{ display: 'inline-flex', gap: '6px', alignItems: 'center', justifyContent: 'flex-end' }}>
                                    <NavLink
                                      to={`/app/comprehensive-research?workflow_id=${encodeURIComponent(wf.workflow_id)}`}
                                      className="btn btn-secondary"
                                      style={{ padding: '3px 8px', fontSize: '11px', textDecoration: 'none', gap: '4px' }}
                                    >
                                      <span>View</span>
                                      <ExternalLink size={10} />
                                    </NavLink>
                                    {wf.is_report_persisted && (
                                      <button
                                        type="button"
                                        onClick={() => handleDownloadWorkflowPdf(wf)}
                                        disabled={Boolean(downloadingWfId)}
                                        className="btn btn-primary"
                                        style={{ padding: '3px 8px', fontSize: '11px', gap: '4px' }}
                                      >
                                        <Download size={10} />
                                        <span>{downloadingWfId === wf.workflow_id ? 'PDF...' : 'PDF'}</span>
                                      </button>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '12px' }}>
                        <button type="button" className="btn btn-secondary" disabled={workflowPage === 0} onClick={() => setWorkflowPage((p) => p - 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Previous</button>
                        <button type="button" className="btn btn-secondary" disabled={(workflowPage + 1) * pageSize >= workflowData.total_count} onClick={() => setWorkflowPage((p) => p + 1)} style={{ fontSize: '12px', padding: '4px 10px' }}>Next</button>
                      </div>
                    </div>
                  </div>
                )}

                {/* DEMO REQUESTS */}
                {activeSection === '/admin/demo-requests' && (
                  <div className="enterprise-card" style={{ marginBottom: 0 }}>
                    <div className="card-header">
                      <span className="card-title">Scheduled Demo Requests ({demoData.total_count})</span>
                    </div>
                    <div style={{ overflowX: 'auto' }}>
                      <table className="enterprise-table">
                        <thead>
                          <tr>
                            <th>Requester</th>
                            <th>Organization & Role</th>
                            <th>Preferred Slot</th>
                            <th>Requirements</th>
                            <th>Submitted</th>
                            <th>Status Management</th>
                          </tr>
                        </thead>
                        <tbody>
                          {demoData.items.map((d) => (
                            <tr key={d.id}>
                              <td>
                                <div style={{ fontWeight: 600 }}>{d.full_name}</div>
                                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{d.email}</div>
                              </td>
                              <td>
                                <div>{d.organization}</div>
                                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{d.professional_role}</div>
                              </td>
                              <td style={{ fontSize: '12px' }}>
                                <div>{d.preferred_datetime}</div>
                                <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>{d.timezone}</div>
                              </td>
                              <td style={{ maxWidth: '220px', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                                {d.requirements || '—'}
                              </td>
                              <td style={{ fontSize: '12px' }}>{d.created_at ? new Date(d.created_at).toLocaleString('en-IN') : '—'}</td>
                              <td>
                                <select
                                  aria-label={`Demo status for ${d.full_name}`}
                                  value={d.status}
                                  onChange={(e) => handleDemoStatusChange(d.id, e.target.value)}
                                  style={{
                                    padding: '4px 8px',
                                    fontSize: '12px',
                                    borderRadius: '4px',
                                    border: '1px solid var(--color-border)',
                                    backgroundColor: '#FFFFFF',
                                    fontWeight: 600
                                  }}
                                >
                                  <option value="PENDING">PENDING</option>
                                  <option value="REVIEWED">REVIEWED</option>
                                  <option value="CONFIRMED">CONFIRMED</option>
                                  <option value="CANCELLED">CANCELLED</option>
                                </select>
                              </td>
                            </tr>
                          ))}
                          {demoData.items.length === 0 && (
                            <tr>
                              <td colSpan={6} style={{ textAlign: 'center', padding: '24px', color: 'var(--color-text-muted)' }}>
                                No demo requests submitted yet.
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </>
            )}
          </ErrorBoundary>
        </main>
      </div>

      <style>{`
        .spin-animation {
          animation: spin 1s linear infinite;
        }
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}

export default AdminDashboard;
