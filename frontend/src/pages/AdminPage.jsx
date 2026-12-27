import { Fragment, useEffect, useState } from 'react'
import {
  Alert,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Collapse,
  Container,
  Grid,
  InputAdornment,
  Stack,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Typography,
} from '@mui/material'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'
import LockOutlinedIcon from '@mui/icons-material/LockOutlined'
import RefreshIcon from '@mui/icons-material/Refresh'
import SearchIcon from '@mui/icons-material/Search'
import ChevronRightIcon from '@mui/icons-material/ChevronRight'
import { useNavigate } from 'react-router-dom'
import { API_URL } from '../lib/api'

const ADMIN_TOKEN_KEY = 'stocksage_admin_token'

function fmtDate(val) {
  if (!val) return '-'
  return new Date(val).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function fmtShortDate(val) {
  if (!val) return '-'
  return new Date(val).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

function stanceColor(rec) {
  if (rec === 'BUY') return { bg: '#ecfdf5', fg: '#047857' }
  if (rec === 'SELL') return { bg: '#fef2f2', fg: '#b91c1c' }
  if (rec === 'HOLD') return { bg: '#fffbeb', fg: '#b45309' }
  return { bg: '#f1f5f9', fg: '#475569' }
}

function StatCard({ label, value, sub }) {
  return (
    <Card variant="outlined" sx={{ borderRadius: '12px', height: '100%' }}>
      <CardContent sx={{ py: 2, px: 2.25, '&:last-child': { pb: 2 } }}>
        <Typography variant="caption" sx={{ color: 'text.secondary', fontWeight: 600 }}>
          {label}
        </Typography>
        <Typography variant="h5" sx={{ fontWeight: 800, mt: 0.3, color: 'text.primary' }}>
          {value}
        </Typography>
        {sub && (
          <Typography variant="caption" sx={{ color: '#94a3b8' }}>
            {sub}
          </Typography>
        )}
      </CardContent>
    </Card>
  )
}

export default function AdminPage() {
  const navigate = useNavigate()
  const [adminToken, setAdminToken] = useState(() => sessionStorage.getItem(ADMIN_TOKEN_KEY) || '')
  const [password, setPassword] = useState('')
  const [unlocking, setUnlocking] = useState(false)

  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(Boolean(sessionStorage.getItem(ADMIN_TOKEN_KEY)))
  const [error, setError] = useState('')
  const [tab, setTab] = useState('users')
  const [userSearch, setUserSearch] = useState('')

  const [selectedUserId, setSelectedUserId] = useState(null)
  const [userDetail, setUserDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [expandedTaskId, setExpandedTaskId] = useState(null)

  const loadOverview = async (tokenOverride) => {
    const token = tokenOverride ?? adminToken
    if (!token) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const res = await fetch(`${API_URL}/api/admin/overview`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (res.status === 401) {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY)
        setAdminToken('')
        setData(null)
        throw new Error('Session expired. Please log in again.')
      }
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || `Failed (${res.status})`)
      }
      setData(await res.json())
    } catch (err) {
      setError(err.message || 'Failed to load admin data.')
    } finally {
      setLoading(false)
    }
  }

  const openUserDetail = async (userId) => {
    setSelectedUserId(userId)
    setUserDetail(null)
    setDetailError('')
    setExpandedTaskId(null)
    setDetailLoading(true)
    try {
      const res = await fetch(`${API_URL}/api/admin/users/${encodeURIComponent(userId)}`, {
        headers: { Authorization: `Bearer ${adminToken}` },
      })
      if (res.status === 401) {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY)
        setAdminToken('')
        setSelectedUserId(null)
        throw new Error('Session expired. Please log in again.')
      }
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || `Failed (${res.status})`)
      }
      setUserDetail(await res.json())
    } catch (err) {
      setDetailError(err.message || 'Could not load user activity.')
    } finally {
      setDetailLoading(false)
    }
  }

  useEffect(() => {
    if (adminToken) {
      loadOverview(adminToken)
    }
  }, [adminToken])

  const handleLogin = async (e) => {
    e.preventDefault()
    if (!password) return
    setUnlocking(true)
    setError('')
    try {
      const res = await fetch(`${API_URL}/api/admin/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || 'Incorrect admin password.')
      }
      const json = await res.json()
      sessionStorage.setItem(ADMIN_TOKEN_KEY, json.admin_token)
      setAdminToken(json.admin_token)
      setPassword('')
    } catch (err) {
      setError(err.message || 'Login failed.')
    } finally {
      setUnlocking(false)
    }
  }

  const handleLock = async () => {
    const token = adminToken
    sessionStorage.removeItem(ADMIN_TOKEN_KEY)
    setAdminToken('')
    setData(null)
    setSelectedUserId(null)
    setUserDetail(null)
    setError('')
    if (token) {
      fetch(`${API_URL}/api/admin/logout`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {})
    }
  }

  const handleRefresh = () => {
    loadOverview()
    if (selectedUserId) {
      openUserDetail(selectedUserId)
    }
  }

  const users = data?.users || []
  const query = userSearch.trim().toLowerCase()
  const filteredUsers = query
    ? users.filter(
        (u) =>
          (u.name || '').toLowerCase().includes(query) ||
          (u.email || '').toLowerCase().includes(query)
      )
    : users

  const tel = data?.telemetry || {}
  const recentRuns = tel.recent_runs || []
  const topTickers = data?.top_tickers || []
  const recs = data?.recommendations || {}

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: '#f8fafc', py: 4 }}>
      <Container maxWidth="lg">
        <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 3 }}>
          <Typography variant="h4" sx={{ fontWeight: 800 }}>
            Admin
          </Typography>
          <Stack direction="row" spacing={1}>
            {adminToken && (
              <>
                <Button variant="outlined" size="small" startIcon={<RefreshIcon />} onClick={handleRefresh} disabled={loading}>
                  Refresh
                </Button>
                <Button variant="outlined" size="small" color="warning" onClick={handleLock}>
                  Lock
                </Button>
              </>
            )}
            <Button variant="outlined" size="small" startIcon={<ArrowBackIcon />} onClick={() => navigate('/login')}>
              Back
            </Button>
          </Stack>
        </Stack>

        {!adminToken ? (
          <Card variant="outlined" sx={{ maxWidth: 400, mx: 'auto', mt: 6, borderRadius: '14px' }}>
            <CardContent sx={{ p: 3.5 }}>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 2 }}>
                <LockOutlinedIcon color="primary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Admin Login
                </Typography>
              </Stack>
              {error && (
                <Alert severity="error" sx={{ mb: 2, borderRadius: '8px' }}>
                  {error}
                </Alert>
              )}
              <form onSubmit={handleLogin}>
                <TextField
                  fullWidth
                  size="small"
                  type="password"
                  label="Password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  sx={{ mb: 2 }}
                  autoFocus
                />
                <Button type="submit" fullWidth variant="contained" disabled={unlocking || !password}>
                  {unlocking ? 'Checking...' : 'Login'}
                </Button>
              </form>
            </CardContent>
          </Card>
        ) : loading && !data ? (
          <Box sx={{ py: 8, textAlign: 'center' }}>
            <CircularProgress />
          </Box>
        ) : error ? (
          <Alert severity="warning" sx={{ borderRadius: '10px' }}>
            {error}
          </Alert>
        ) : (
          <>
            <Grid container spacing={2} sx={{ mb: 3 }}>
              <Grid item xs={6} md={3}>
                <StatCard label="Users" value={data?.total_users ?? 0} />
              </Grid>
              <Grid item xs={6} md={3}>
                <StatCard
                  label="Reports Generated"
                  value={data?.total_reports ?? 0}
                  sub={`${data?.completed_tasks ?? 0} / ${data?.total_tasks ?? 0} tasks completed`}
                />
              </Grid>
              <Grid item xs={6} md={3}>
                <StatCard label="Saved Stocks" value={data?.total_saved_stocks ?? 0} />
              </Grid>
              <Grid item xs={6} md={3}>
                <StatCard label="Sources Cited" value={data?.total_sources ?? 0} />
              </Grid>
            </Grid>

            {selectedUserId ? (
              <Card variant="outlined" sx={{ borderRadius: '14px' }}>
                <CardContent sx={{ p: 3 }}>
                  <Button
                    size="small"
                    startIcon={<ArrowBackIcon />}
                    onClick={() => {
                      setSelectedUserId(null)
                      setUserDetail(null)
                    }}
                    sx={{ mb: 2 }}
                  >
                    All Users
                  </Button>

                  {detailLoading ? (
                    <Box sx={{ py: 6, textAlign: 'center' }}>
                      <CircularProgress size={26} />
                    </Box>
                  ) : detailError ? (
                    <Alert severity="error">{detailError}</Alert>
                  ) : userDetail ? (
                    <>
                      <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" spacing={2} sx={{ mb: 3 }}>
                        <Stack direction="row" spacing={2} alignItems="center">
                          <Avatar sx={{ bgcolor: '#1a56db', width: 44, height: 44, fontWeight: 700 }}>
                            {(userDetail.user?.name || userDetail.user?.email || 'U')[0].toUpperCase()}
                          </Avatar>
                          <Box>
                            <Typography variant="h6" sx={{ fontWeight: 700, lineHeight: 1.2 }}>
                              {userDetail.user?.name}
                            </Typography>
                            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                              {userDetail.user?.email}
                            </Typography>
                          </Box>
                        </Stack>
                        <Stack direction="row" spacing={3} alignItems="center">
                          <Box>
                            <Typography variant="caption" sx={{ color: 'text.secondary' }}>Joined</Typography>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>{fmtShortDate(userDetail.user?.created_at)}</Typography>
                          </Box>
                          <Box>
                            <Typography variant="caption" sx={{ color: 'text.secondary' }}>Last Sign-In</Typography>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>{fmtDate(userDetail.user?.last_sign_in_at)}</Typography>
                          </Box>
                          <Box>
                            <Typography variant="caption" sx={{ color: 'text.secondary' }}>Market</Typography>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>{userDetail.user?.preferred_market || 'NSE'}</Typography>
                          </Box>
                        </Stack>
                      </Stack>

                      <Box sx={{ mb: 3 }}>
                        <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                          Watchlist ({(userDetail.saved_stocks || []).length})
                        </Typography>
                        {(userDetail.saved_stocks || []).length === 0 ? (
                          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                            No saved stocks.
                          </Typography>
                        ) : (
                          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                            {userDetail.saved_stocks.map((s) => (
                              <Chip
                                key={s.ticker_symbol}
                                label={`${s.ticker_symbol} · ${s.company_name || s.ticker_symbol}`}
                                size="small"
                                variant="outlined"
                              />
                            ))}
                          </Stack>
                        )}
                      </Box>

                      <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                        Research Activity ({(userDetail.tasks || []).length})
                      </Typography>
                      {(userDetail.tasks || []).length === 0 ? (
                        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                          No searches run yet.
                        </Typography>
                      ) : (
                        <Table size="small">
                          <TableHead>
                            <TableRow>
                              <TableCell>Stock</TableCell>
                              <TableCell>Period</TableCell>
                              <TableCell>Stance</TableCell>
                              <TableCell>Status</TableCell>
                              <TableCell align="right">Sources</TableCell>
                              <TableCell>Date</TableCell>
                            </TableRow>
                          </TableHead>
                          <TableBody>
                            {userDetail.tasks.map((task) => {
                              const sc = stanceColor(task.recommendation)
                              const isOpen = expandedTaskId === task.id
                              return (
                                <Fragment key={task.id}>
                                  <TableRow
                                    hover
                                    onClick={() => setExpandedTaskId(isOpen ? null : task.id)}
                                    sx={{ cursor: 'pointer' }}
                                  >
                                    <TableCell sx={{ fontWeight: 700 }}>{task.ticker_symbol}</TableCell>
                                    <TableCell>{(task.requested_period || '3mo').toUpperCase()}</TableCell>
                                    <TableCell>
                                      {task.recommendation ? (
                                        <Chip
                                          label={`${task.recommendation}${task.confidence_score != null ? ` ${Math.round(task.confidence_score * 100)}%` : ''}`}
                                          size="small"
                                          sx={{ height: 22, fontSize: '0.72rem', fontWeight: 700, bgcolor: sc.bg, color: sc.fg }}
                                        />
                                      ) : (
                                        '-'
                                      )}
                                    </TableCell>
                                    <TableCell>{task.status}</TableCell>
                                    <TableCell align="right">{task.source_count ?? 0}</TableCell>
                                    <TableCell>{fmtDate(task.created_at)}</TableCell>
                                  </TableRow>
                                  <TableRow key={`${task.id}-detail`}>
                                    <TableCell colSpan={6} sx={{ py: 0, border: isOpen ? undefined : 0 }}>
                                      <Collapse in={isOpen} timeout="auto" unmountOnExit>
                                        <Box sx={{ py: 1.5, px: 1, bgcolor: '#f8fafc', borderRadius: '8px', my: 0.75 }}>
                                          {task.summary && (
                                            <Typography variant="body2" sx={{ color: '#334155', mb: 1 }}>
                                              {task.summary}
                                            </Typography>
                                          )}
                                          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                                            {(task.agents || []).map((a) => (
                                              <Chip
                                                key={a.agent_name}
                                                size="small"
                                                variant="outlined"
                                                label={`${a.agent_name}: ${a.status}${a.execution_time_ms ? ` (${a.execution_time_ms}ms)` : ''}`}
                                                sx={{ fontSize: '0.72rem' }}
                                              />
                                            ))}
                                          </Stack>
                                        </Box>
                                      </Collapse>
                                    </TableCell>
                                  </TableRow>
                                </Fragment>
                              )
                            })}
                          </TableBody>
                        </Table>
                      )}
                    </>
                  ) : null}
                </CardContent>
              </Card>
            ) : (
              <Card variant="outlined" sx={{ borderRadius: '14px', overflow: 'hidden' }}>
                <Tabs
                  value={tab}
                  onChange={(_, v) => setTab(v)}
                  sx={{ px: 2.5, borderBottom: '1px solid #e2e8f0', minHeight: 44 }}
                >
                  <Tab value="users" label={`Users (${users.length})`} sx={{ textTransform: 'none', fontWeight: 600, minHeight: 44 }} />
                  <Tab value="metrics" label="Metrics" sx={{ textTransform: 'none', fontWeight: 600, minHeight: 44 }} />
                </Tabs>

                <Box sx={{ p: 2.5 }}>
                  {tab === 'users' ? (
                    <>
                      <TextField
                        size="small"
                        placeholder="Search by name or email"
                        value={userSearch}
                        onChange={(e) => setUserSearch(e.target.value)}
                        sx={{ mb: 2, width: { xs: '100%', sm: 280 } }}
                        InputProps={{
                          startAdornment: (
                            <InputAdornment position="start">
                              <SearchIcon fontSize="small" sx={{ color: '#94a3b8' }} />
                            </InputAdornment>
                          ),
                        }}
                      />
                      {filteredUsers.length === 0 ? (
                        <Typography variant="body2" sx={{ color: 'text.secondary', py: 3 }}>
                          No users found.
                        </Typography>
                      ) : (
                        <Table size="small">
                          <TableHead>
                            <TableRow>
                              <TableCell>Name</TableCell>
                              <TableCell>Email</TableCell>
                              <TableCell align="right">Reports</TableCell>
                              <TableCell align="right">Saved</TableCell>
                              <TableCell>Last Active</TableCell>
                              <TableCell align="right" />
                            </TableRow>
                          </TableHead>
                          <TableBody>
                            {filteredUsers.map((u) => (
                              <TableRow
                                key={u.id}
                                hover
                                onClick={() => openUserDetail(u.id)}
                                sx={{ cursor: 'pointer' }}
                              >
                                <TableCell>
                                  <Stack direction="row" spacing={1.25} alignItems="center">
                                    <Avatar sx={{ width: 28, height: 28, fontSize: '0.78rem', bgcolor: '#e0e7ff', color: '#1e40af', fontWeight: 700 }}>
                                      {(u.name || u.email || 'U')[0].toUpperCase()}
                                    </Avatar>
                                    <Typography variant="body2" sx={{ fontWeight: 600 }}>
                                      {u.name}
                                    </Typography>
                                  </Stack>
                                </TableCell>
                                <TableCell sx={{ color: 'text.secondary' }}>{u.email}</TableCell>
                                <TableCell align="right" sx={{ fontWeight: 600 }}>{u.task_count ?? 0}</TableCell>
                                <TableCell align="right">{u.saved_count ?? 0}</TableCell>
                                <TableCell sx={{ color: 'text.secondary' }}>{fmtDate(u.last_active_at || u.created_at)}</TableCell>
                                <TableCell align="right">
                                  <ChevronRightIcon fontSize="small" sx={{ color: '#94a3b8' }} />
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      )}
                    </>
                  ) : (
                    <Stack spacing={3}>
                      <Grid container spacing={2}>
                        <Grid item xs={12} md={6}>
                          <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.25 }}>
                            Most Researched Stocks
                          </Typography>
                          {topTickers.length === 0 ? (
                            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                              No searches yet.
                            </Typography>
                          ) : (
                            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                              {topTickers.map((t) => (
                                <Chip key={t.ticker_symbol} label={`${t.ticker_symbol} (${t.count})`} variant="outlined" />
                              ))}
                            </Stack>
                          )}
                        </Grid>
                        <Grid item xs={12} md={6}>
                          <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.25 }}>
                            Report Stances
                          </Typography>
                          {Object.keys(recs).length === 0 ? (
                            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                              No reports yet.
                            </Typography>
                          ) : (
                            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                              {Object.entries(recs).map(([rec, count]) => {
                                const sc = stanceColor(rec)
                                return (
                                  <Chip
                                    key={rec}
                                    label={`${rec}: ${count}`}
                                    sx={{ fontWeight: 700, bgcolor: sc.bg, color: sc.fg }}
                                  />
                                )
                              })}
                            </Stack>
                          )}
                        </Grid>
                      </Grid>

                      <Box>
                        <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.25 }}>
                          Performance & Cost
                        </Typography>
                        <Grid container spacing={1.5}>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Avg DB Time" value={data?.avg_run_ms ? `${data.avg_run_ms} ms` : '-'} />
                          </Grid>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Session Runs" value={tel.total_runs ?? 0} />
                          </Grid>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Avg Time" value={tel.avg_response_time_ms ? `${tel.avg_response_time_ms} ms` : '-'} />
                          </Grid>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Completion" value={tel.total_runs ? `${tel.avg_completion_rate_pct}%` : '-'} />
                          </Grid>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Completeness" value={tel.total_runs ? `${tel.avg_report_completeness_pct}%` : '-'} />
                          </Grid>
                          <Grid item xs={6} sm={4} md={2}>
                            <StatCard label="Est. Cost / Report" value={tel.total_runs ? `$${tel.avg_cost_usd}` : '-'} />
                          </Grid>
                        </Grid>
                      </Box>

                      <Box>
                        <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                          Recent Session Runs ({data?.model || 'N/A'})
                        </Typography>
                        {recentRuns.length === 0 ? (
                          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                            No runs in this session yet.
                          </Typography>
                        ) : (
                          <Table size="small">
                            <TableHead>
                              <TableRow>
                                <TableCell>Stock</TableCell>
                                <TableCell>Period</TableCell>
                                <TableCell>Time</TableCell>
                                <TableCell>Completeness</TableCell>
                                <TableCell>Sources</TableCell>
                                <TableCell>Tokens</TableCell>
                                <TableCell>Cost</TableCell>
                                <TableCell>Stance</TableCell>
                              </TableRow>
                            </TableHead>
                            <TableBody>
                              {recentRuns.map((run, idx) => (
                                <TableRow key={`${run.symbol}-${idx}`}>
                                  <TableCell sx={{ fontWeight: 700 }}>{run.symbol}</TableCell>
                                  <TableCell>{run.period.toUpperCase()}</TableCell>
                                  <TableCell>{run.total_execution_ms} ms</TableCell>
                                  <TableCell>{run.report_completeness_pct}%</TableCell>
                                  <TableCell>{run.source_count}</TableCell>
                                  <TableCell>{run.total_tokens}</TableCell>
                                  <TableCell>${run.estimated_cost_usd}</TableCell>
                                  <TableCell>
                                    <Chip label={run.recommendation || '-'} size="small" />
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        )}
                      </Box>
                    </Stack>
                  )}
                </Box>
              </Card>
            )}
          </>
        )}
      </Container>
    </Box>
  )
}
