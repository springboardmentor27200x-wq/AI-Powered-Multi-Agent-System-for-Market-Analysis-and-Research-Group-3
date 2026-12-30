import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';

const Plot = lazy(() => import('react-plotly.js'));
import '../admin.css';

const NAV_ITEMS = [
  ['overview', 'Dashboard Overview'],
  ['users', 'User Management'],
  ['activity', 'User Activity'],
  ['agents', 'AI Agent Monitoring'],
  ['research', 'Stock Research'],
  ['reports', 'Report Management'],
  ['chatbot', 'Chatbot Monitoring'],
  ['notifications', 'Notifications'],
  ['settings', 'System Settings'],
  ['audit', 'Administrator Audit Logs'],
];

export default function AdminPanel({ apiBaseUrl, token, theme, onToggleTheme, onLogout }) {
  const [active, setActive] = useState('overview');
  const [loadedSection, setLoadedSection] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const requestId = useRef(0);
  const data = loadedSection?.section === active ? loadedSection.payload : null;

  const headers = useMemo(() => ({
    Authorization: `Bearer ${token}`,
    'Content-Type': 'application/json',
  }), [token]);

  const fetchSection = useCallback(async (section = active, filters = {}) => {
    const currentRequestId = ++requestId.current;
    setLoading(true);
    setError('');
    try {
      let path = `/admin/${section}`;
      if (section === 'activity') path = '/admin/users?limit=100';
      if (section === 'users') {
        const selectedStatus = filters.statusFilter ?? 'all';
        path += `?search=${encodeURIComponent(filters.search ?? '')}&status_filter=${selectedStatus}&limit=50`;
      }
      if (section === 'reports' && filters.search !== undefined) {
        path += `?search=${encodeURIComponent(filters.search)}`;
      }
      const response = await fetch(`${apiBaseUrl}${path}`, { headers });
      const payload = await response.json();
      if (!response.ok) {
        if (response.status === 401) onLogout();
        throw new Error(payload.detail || 'Unable to load administrator data');
      }
      if (currentRequestId === requestId.current) {
        setLoadedSection({ section, payload });
      }
    } catch (err) {
      if (currentRequestId === requestId.current) {
        setError(err instanceof Error ? err.message : 'Unable to load administrator data');
      }
    } finally {
      if (currentRequestId === requestId.current) {
        setLoading(false);
      }
    }
  }, [active, apiBaseUrl, headers, onLogout]);

  useEffect(() => {
    Promise.resolve().then(() => fetchSection(active));
  }, [active, fetchSection]);

  const mutate = async (path, method = 'PATCH', body) => {
    try {
      const response = await fetch(`${apiBaseUrl}${path}`, {
        method,
        headers,
        body: body ? JSON.stringify(body) : undefined,
      });
      const payload = await response.json();
      if (!response.ok) {
        if (response.status === 401) onLogout();
        throw new Error(payload.detail || 'Action failed');
      }
      setError('');
      await fetchSection(active);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed');
      return false;
    }
  };

  const logout = async () => {
    try {
      await fetch(`${apiBaseUrl}/admin/logout`, { method: 'POST', headers });
    } catch (err) {
      console.warn('Unable to record administrator logout', err);
    }
    onLogout();
  };

  return (
    <div className="admin-shell" data-theme={theme}>
      <aside className="admin-sidebar">
        <div className="admin-brand">
          <span>EQUISENSE</span>
          <b>ADMIN</b>
        </div>
        <nav>
          {NAV_ITEMS.map(([id, label]) => (
            <button key={id} className={active === id ? 'active' : ''} onClick={() => setActive(id)}>
              {label}
            </button>
          ))}
        </nav>
        <button className="admin-profile" onClick={() => setActive('profile')}>My Profile</button>
        <button className="admin-logout" onClick={logout}>Logout</button>
      </aside>

      <main className="admin-main">
        <header className="admin-header">
          <div>
            <p>EquiSense Administration</p>
            <h1>{NAV_ITEMS.find((item) => item[0] === active)?.[1]}</h1>
          </div>
          <div className="admin-header-actions">
            <button
              className="theme-toggle"
              type="button"
              onClick={onToggleTheme}
              aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            >
              <span aria-hidden="true">{theme === 'light' ? '☾' : '☀'}</span>
            </button>
            <span className="admin-live">● System live</span>
          </div>
        </header>

        {loading ? <div className="admin-loading">Loading operational data...</div> : null}
        {error ? <div className="admin-error">{error}</div> : null}
        {!loading && data ? (
          <section className="admin-content">
            {active === 'overview' && <Overview data={data} theme={theme} />}
            {active === 'users' && (
              <Users
                data={data}
                search={search}
                setSearch={setSearch}
                statusFilter={statusFilter}
                setStatusFilter={setStatusFilter}
                refresh={(filters) => fetchSection('users', filters)}
                mutate={mutate}
                onViewActivity={() => setActive('activity')}
              />
            )}
            {active === 'activity' && <Activity apiBaseUrl={apiBaseUrl} headers={headers} data={data} />}
            {active === 'agents' && <Agents data={data} mutate={mutate} />}
            {active === 'research' && <Research data={data} />}
            {active === 'reports' && <Reports data={data} apiBaseUrl={apiBaseUrl} headers={headers} mutate={mutate} refresh={(filters) => fetchSection('reports', filters)} />}
            {active === 'chatbot' && <Chatbot data={data} mutate={mutate} />}
            {active === 'notifications' && <Notifications data={data} mutate={mutate} />}
            {active === 'settings' && <Settings data={data} mutate={mutate} />}
            {active === 'audit' && <Audit data={data} />}
            {active === 'profile' && <Profile apiBaseUrl={apiBaseUrl} headers={headers} />}
          </section>
        ) : null}
      </main>
    </div>
  );
}

function Overview({ data, theme }) {
  const cards = [
    ['Registered users', data.user_statistics.total],
    ['Active users', data.user_statistics.active],
    ['Currently logged in', data.user_statistics.currently_logged_in],
    ['Administrators', data.user_statistics.administrators ?? 0],
    ['Inactive users', data.user_statistics.inactive],
    ['Website/API activity', data.platform_statistics.api_requests],
    ['Stock searches', data.platform_statistics.stock_searches],
    ['Reports generated', data.platform_statistics.reports_generated],
    ['Chatbot interactions', data.platform_statistics.chatbot_interactions],
    ['Agent executions', data.platform_statistics.ai_agent_executions],
    ['Failed requests', data.system_statistics.failed_requests],
  ];
  const registration = data.user_statistics.registration_growth || [];
  const traffic = data.platform_statistics.daily_traffic || [];
  const stockActivity = data.platform_statistics.stock_activity || [];
  const reports = data.platform_statistics.daily_reports || [];
  const agentUsage = data.platform_statistics.agent_usage || [];
  const chartTextColor = theme === 'light' ? '#52645a' : theme === 'royal' ? '#F8FAFC' : '#dce8df';
  const chartGridColor = theme === 'light' ? 'rgba(82,100,90,.14)' : 'rgba(148,163,184,.16)';
  const plotTheme = {
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: { color: chartTextColor },
    margin: { l: 42, r: 12, t: 12, b: 38 },
  };
  return (
    <>
      <div className="admin-stat-grid">
        {cards.map(([label, value]) => (
          <article className="admin-stat-card" key={label}>
            <span>{label}</span>
            <strong>{value ?? 0}</strong>
          </article>
        ))}
      </div>
      <Suspense fallback={<div className="admin-loading">Loading analytics charts...</div>}>
      <div className="admin-chart-grid">
        <article className="admin-panel-card">
          <h2>User registration growth</h2>
          <Plot
            data={[{ x: registration.map((item) => item.date), y: registration.map((item) => item.count), type: 'scatter', mode: 'lines+markers', line: { color: '#536DFE', width: 3 }, fill: 'tozeroy', fillcolor: 'rgba(83,109,254,.12)' }]}
            layout={{ ...plotTheme, xaxis: { gridcolor: chartGridColor }, yaxis: { gridcolor: chartGridColor }, height: 250 }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
        <article className="admin-panel-card">
          <h2>Active vs inactive users</h2>
          <Plot
            data={[{ labels: ['Active', 'Inactive'], values: [data.user_statistics.active, data.user_statistics.inactive], type: 'pie', hole: 0.62, marker: { colors: ['#22C55E', '#64748B'] } }]}
            layout={{ ...plotTheme, height: 250, showlegend: true }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
        <article className="admin-panel-card">
          <h2>Daily website/API activity</h2>
          <Plot
            data={[{ x: traffic.map((item) => item.date), y: traffic.map((item) => item.count), type: 'bar', marker: { color: '#22D3EE' } }]}
            layout={{ ...plotTheme, xaxis: { gridcolor: chartGridColor }, yaxis: { gridcolor: chartGridColor }, height: 250 }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
        <article className="admin-panel-card">
          <h2>Stock activity</h2>
          <Plot
            data={[{ x: stockActivity.map((item) => item.date), y: stockActivity.map((item) => item.count), type: 'scatter', mode: 'lines', line: { color: '#8B5CF6', width: 3 }, fill: 'tozeroy' }]}
            layout={{ ...plotTheme, xaxis: { gridcolor: chartGridColor }, yaxis: { gridcolor: chartGridColor }, height: 250 }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
        <article className="admin-panel-card">
          <h2>AI agent usage</h2>
          <Plot
            data={[{ y: agentUsage.map((item) => item.name), x: agentUsage.map((item) => item.count), type: 'bar', orientation: 'h', marker: { color: '#536DFE' } }]}
            layout={{ ...plotTheme, height: 250, xaxis: { gridcolor: chartGridColor } }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
        <article className="admin-panel-card">
          <h2>Report generation</h2>
          <Plot
            data={[{ x: reports.map((item) => item.date), y: reports.map((item) => item.count), type: 'bar', marker: { color: '#22C55E' } }]}
            layout={{ ...plotTheme, xaxis: { gridcolor: chartGridColor }, yaxis: { gridcolor: chartGridColor }, height: 250 }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%' }}
          />
        </article>
      </div>
      </Suspense>
      <div className="admin-grid-two">
        <article className="admin-panel-card">
          <h2>Registration activity</h2>
          <div className="admin-registry">
            <span>Today <b>{data.user_statistics.registered_today}</b></span>
            <span>This week <b>{data.user_statistics.registered_week}</b></span>
            <span>This month <b>{data.user_statistics.registered_month}</b></span>
          </div>
        </article>
        <article className="admin-panel-card">
          <h2>System health</h2>
          {Object.entries(data.system_statistics).map(([key, value]) => (
            <div className="admin-status-row" key={key}><span>{key.replaceAll('_', ' ')}</span><b>{String(value)}</b></div>
          ))}
        </article>
      </div>
    </>
  );
}

function Users({ data, search, setSearch, statusFilter, setStatusFilter, refresh, mutate, onViewActivity }) {
  const createUser = async () => {
    const username = window.prompt('New username');
    if (!username) return;
    const email = window.prompt('User email');
    if (!email) return;
    const password = window.prompt('Temporary password (minimum 6 characters)');
    if (!password) return;
    await mutate('/admin/users', 'POST', { username, email, password });
  };

  return (
    <>
      <div className="admin-toolbar">
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => event.key === 'Enter' && refresh({ search })}
          placeholder="Search name or email"
        />
        <select value={statusFilter} onChange={(event) => {
          const value = event.target.value;
          setStatusFilter(value);
          refresh({ statusFilter: value, search });
        }}>
          <option value="all">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
        <button onClick={() => refresh({ search, statusFilter })}>Search</button>
        <button onClick={createUser}>Create user</button>
      </div>
      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead><tr><th>ID</th><th>User</th><th>Email</th><th>Registered</th><th>Last login</th><th>Status</th><th>Logins</th><th>Searches</th><th>Reports</th><th>Actions</th></tr></thead>
          <tbody>
            {data.items.map((user) => (
              <tr key={user.id}>
                <td>{user.id}</td><td>{user.username}</td><td>{user.email}</td>
                <td>{user.created_at ? new Date(user.created_at).toLocaleDateString() : '—'}</td>
                <td>{user.last_login_at ? new Date(user.last_login_at).toLocaleString() : 'Never'}</td>
                <td><span className={`admin-badge ${user.is_active ? 'success' : 'danger'}`}>{user.is_active ? 'Active' : 'Inactive'}</span></td>
                <td>{user.login_sessions}</td><td>{user.stock_searches}</td><td>{user.reports}</td>
                <td>
                  <button className="admin-mini" onClick={async () => {
                    const username = window.prompt('Username', user.username);
                    if (username === null) return;
                    const email = window.prompt('Email', user.email);
                    if (email === null) return;
                    await mutate(`/admin/users/${user.id}`, 'PATCH', { username, email });
                  }}>Edit</button>
                  <button
                    className="admin-mini"
                    onClick={() => mutate(`/admin/users/${user.id}`, 'PATCH', { is_active: !user.is_active })}
                  >
                    {user.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                  <button className="admin-mini" onClick={async () => {
                    const password = window.prompt(`New password for ${user.username} (minimum 6 characters)`);
                    if (password) await mutate(`/admin/users/${user.id}/password-reset`, 'POST', { password });
                  }}>Reset password</button>
                  <button className="admin-mini" onClick={onViewActivity}>Activity</button>
                  <button
                    className="admin-mini danger"
                    onClick={() => {
                      if (window.confirm(`Permanently delete ${user.username}?`)) mutate(`/admin/users/${user.id}`, 'DELETE');
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Activity({ apiBaseUrl, headers, data }) {
  const [userId, setUserId] = useState('');
  const [activity, setActivity] = useState(null);
  const [error, setError] = useState('');
  const load = async () => {
    if (!userId) return;
    try {
      setError('');
      const response = await fetch(`${apiBaseUrl}/admin/users/${userId}/activity`, { headers });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Unable to load user activity');
      setActivity(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load user activity');
    }
  };
  return (
    <article className="admin-panel-card">
      <div className="admin-inline">
        <select value={userId} onChange={(event) => setUserId(event.target.value)}>
          <option value="">Select a user</option>
          {data.items.map((user) => <option value={user.id} key={user.id}>{user.username} — {user.email}</option>)}
        </select>
        <button onClick={load}>View activity</button>
      </div>
      {error && <div className="admin-error">{error}</div>}
      {activity ? (
        <>
          <h2>{activity.user.username} — activity timeline</h2>
          <div className="admin-agent-metrics">
            <span>Researches <b>{activity.stock_history.reduce((sum, item) => sum + item.view_count, 0)}</b></span>
            <span>Login sessions <b>{activity.sessions.length}</b></span>
            <span>Events tracked <b>{activity.events.length}</b></span>
          </div>
          <h3>Recent stock research</h3>
          {activity.stock_history.map((item) => (
            <div className="admin-status-row" key={item.symbol}><span>{item.symbol}</span><b>{item.view_count} views · {item.last_viewed_at ? new Date(item.last_viewed_at).toLocaleString() : ''}</b></div>
          ))}
          <h3>Login sessions</h3>
          {activity.sessions.map((session, index) => (
            <div className="admin-status-row" key={`${session.logged_in_at}-${index}`}>
              <span>{session.is_active ? 'Active session' : 'Session'}</span>
              <b>{session.logged_in_at ? new Date(session.logged_in_at).toLocaleString() : '—'}{session.logged_out_at ? ` – ${new Date(session.logged_out_at).toLocaleString()}` : ''}</b>
            </div>
          ))}
          <h3>Activity timeline</h3>
          <div className="admin-timeline">
            {activity.events.map((event) => (
              <div key={event.id}><b>{event.type}</b><span>{event.status}</span><time>{event.created_at}</time></div>
            ))}
          </div>
        </>
      ) : <p>Enter a user ID to load server-recorded activity.</p>}
    </article>
  );
}

function Agents({ data, mutate }) {
  return (
    <div className="admin-card-grid">
      {data.map((agent) => (
        <article className="admin-agent-card" key={agent.name}>
          <div className="admin-agent-heading"><h2>{agent.display_name}</h2><span className={`admin-badge ${agent.enabled ? 'success' : 'danger'}`}>{agent.enabled ? 'Enabled' : 'Disabled'}</span></div>
          <p>{agent.description}</p>
          <div className="admin-agent-metrics">
            <span>Total <b>{agent.total_executions}</b></span>
            <span>Success <b>{agent.successful_executions}</b></span>
            <span>Failed <b>{agent.failed_executions}</b></span>
            <span>Avg ms <b>{agent.average_execution_ms ?? 'n/a'}</b></span>
          </div>
          <button onClick={() => mutate(`/admin/agents/${agent.name}`, 'PATCH', { value: !agent.enabled })}>
            {agent.enabled ? 'Disable agent' : 'Enable agent'}
          </button>
          {agent.recent.length > 0 && (
            <div className="admin-agent-history">
              <h3>Recent executions</h3>
              {agent.recent.map((execution, index) => (
                <div className="admin-status-row" key={`${execution.created_at}-${index}`}>
                  <span>{execution.symbol || 'Execution'} · {execution.status}</span>
                  <b>{execution.duration_ms ?? 'n/a'} ms</b>
                </div>
              ))}
            </div>
          )}
        </article>
      ))}
    </div>
  );
}

function Research({ data }) {
  return (
    <>
      <div className="admin-stat-grid">
        <article className="admin-stat-card"><span>Total searches</span><strong>{data.total_searches}</strong></article>
        <article className="admin-stat-card"><span>Completed analyses</span><strong>{data.completed}</strong></article>
        <article className="admin-stat-card"><span>Failed analyses</span><strong>{data.failed}</strong></article>
      </div>
      <div className="admin-grid-two">
        <article className="admin-panel-card"><h2>Most frequently searched stocks</h2>
          {data.frequent_stocks.map((item) => <div className="admin-status-row" key={item.symbol}><span>{item.symbol}</span><b>{item.count}</b></div>)}
        </article>
        <article className="admin-panel-card"><h2>Recent research</h2>
          {data.recent.map((item) => <div className="admin-status-row" key={item.id}><span>{item.symbol}</span><b>{item.status}</b></div>)}
        </article>
      </div>
    </>
  );
}

function Reports({ data, apiBaseUrl, headers, mutate, refresh }) {
  const [search, setSearch] = useState('');
  const [selectedReport, setSelectedReport] = useState(null);
  const [error, setError] = useState('');
  const openReport = async (id, download = false) => {
    try {
      setError('');
      const response = await fetch(`${apiBaseUrl}/admin/reports/${id}`, { headers });
      const report = await response.json();
      if (!response.ok) throw new Error(report.detail || 'Unable to load report');
      if (download) {
        const url = URL.createObjectURL(new Blob([JSON.stringify(report.report, null, 2)], { type: 'application/json' }));
        const link = document.createElement('a');
        link.href = url;
        link.download = `${report.title.replace(/[^a-z0-9-]+/gi, '-')}.json`;
        link.click();
        URL.revokeObjectURL(url);
      } else {
        setSelectedReport(report);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load report');
    }
  };
  return (
    <>
      <div className="admin-toolbar">
        <input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && refresh({ search })} placeholder="Search title, symbol, username or email" />
        <button onClick={() => refresh({ search })}>Search</button>
      </div>
      {error && <div className="admin-error">{error}</div>}
      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead><tr><th>ID</th><th>Title</th><th>Symbol</th><th>User</th><th>Status</th><th>Generated</th><th>Actions</th></tr></thead>
          <tbody>{data.map((report) => (
            <tr key={report.id}><td>{report.id}</td><td>{report.title}</td><td>{report.symbol}</td><td>{report.username}</td><td>{report.status}</td><td>{report.generated_at ? new Date(report.generated_at).toLocaleString() : '—'}</td>
              <td>
                <button className="admin-mini" onClick={() => openReport(report.id)}>View</button>
                <button className="admin-mini" onClick={() => openReport(report.id, true)}>Download JSON</button>
                <button className="admin-mini danger" onClick={() => window.confirm('Delete this report?') && mutate(`/admin/reports/${report.id}`, 'DELETE')}>Delete</button>
              </td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {selectedReport && (
        <div className="admin-modal-backdrop" role="presentation" onClick={() => setSelectedReport(null)}>
          <section className="admin-report-modal" role="dialog" aria-modal="true" aria-label="Report details" onClick={(event) => event.stopPropagation()}>
            <button className="admin-modal-close" onClick={() => setSelectedReport(null)}>Close</button>
            <h2>{selectedReport.title}</h2>
            <p>{selectedReport.executive_summary}</p>
            <pre>{JSON.stringify(selectedReport.report, null, 2)}</pre>
          </section>
        </div>
      )}
    </>
  );
}

function Chatbot({ data, mutate }) {
  return (
    <div className="admin-grid-two">
      <article className="admin-panel-card"><h2>Chatbot summary</h2>
        <div className="admin-status-row"><span>Status</span><b>{data.enabled ? 'Enabled' : 'Disabled'}</b></div>
        <div className="admin-status-row"><span>Total interactions</span><b>{data.total}</b></div>
        <div className="admin-status-row"><span>Failed requests</span><b>{data.failed}</b></div>
        <div className="admin-status-row"><span>Average response</span><b>{data.average_response_ms ?? 'n/a'} ms</b></div>
        <button className="admin-action" onClick={() => mutate('/admin/settings/chatbot_enabled', 'PATCH', { value: !data.enabled })}>
          {data.enabled ? 'Disable chatbot' : 'Enable chatbot'}
        </button>
      </article>
      <article className="admin-panel-card"><h2>Recent usage</h2>
        {data.recent.map((item, index) => <div className="admin-status-row" key={index}><span>{item.source}</span><b>{item.status}</b></div>)}
      </article>
    </div>
  );
}

function Notifications({ data, mutate }) {
  return (
    <>
      <button className="admin-action" onClick={() => mutate('/admin/notifications', 'DELETE')}>Clear read notifications</button>
      <div className="admin-notifications">
        {data.map((item) => (
          <article key={item.id} className={item.is_read ? '' : 'unread'}>
            <div><h2>{item.title}</h2><span className={`admin-badge ${item.severity}`}>{item.severity}</span></div>
            <p>{item.description}</p>
            <time>{item.created_at}</time>
            {!item.is_read && <button onClick={() => mutate(`/admin/notifications/${item.id}`, 'PATCH')}>Mark read</button>}
          </article>
        ))}
      </div>
    </>
  );
}

function Settings({ data, mutate }) {
  return (
    <div className="admin-settings">
      {data.map((setting) => (
        <article key={setting.key}>
          <div><h2>{setting.key.replaceAll('_', ' ')}</h2><p>Server-authoritative configuration</p></div>
          <label className="admin-toggle">
            <input type="checkbox" checked={Boolean(setting.value)} onChange={(event) => mutate(`/admin/settings/${setting.key}`, 'PATCH', { value: event.target.checked })} />
            <span />
          </label>
        </article>
      ))}
    </div>
  );
}

function Audit({ data }) {
  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>ID</th><th>Admin</th><th>Action</th><th>Target</th><th>Status</th><th>Timestamp</th></tr></thead>
        <tbody>{data.map((item) => (
          <tr key={item.id}><td>{item.id}</td><td>{item.admin_id}</td><td>{item.action}</td><td>{item.target}</td><td>{item.status}</td><td>{item.created_at}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function Profile({ apiBaseUrl, headers }) {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    fetch(`${apiBaseUrl}/admin/profile`, { headers })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Unable to load profile');
        if (active) setProfile(payload);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Unable to load profile');
      });
    return () => { active = false; };
  }, [apiBaseUrl, headers]);
  if (error) return <div className="admin-error">{error}</div>;
  if (!profile) return <div className="admin-loading">Loading administrator profile...</div>;
  return (
    <article className="admin-panel-card">
      <h2>{profile.username}</h2>
      <div className="admin-status-row"><span>Email</span><b>{profile.email || 'Not set'}</b></div>
      <div className="admin-status-row"><span>Role</span><b>{profile.role}</b></div>
      <div className="admin-status-row"><span>Created</span><b>{profile.created_at ? new Date(profile.created_at).toLocaleString() : '—'}</b></div>
      <div className="admin-status-row"><span>Last login</span><b>{profile.last_login_at ? new Date(profile.last_login_at).toLocaleString() : '—'}</b></div>
    </article>
  );
}
