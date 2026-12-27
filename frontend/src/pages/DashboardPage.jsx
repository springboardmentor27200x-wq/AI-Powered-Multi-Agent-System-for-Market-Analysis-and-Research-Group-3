import { useEffect, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  Drawer,
  Grid,
  IconButton,
  Link,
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
  useMediaQuery,
  useTheme,
} from '@mui/material'
import { useNavigate, useSearchParams } from 'react-router-dom'
import OpenInNewIcon from '@mui/icons-material/OpenInNew'
import ChatBubbleOutlineIcon from '@mui/icons-material/ChatBubbleOutline'
import HistoryIcon from '@mui/icons-material/History'
import BookmarkBorderIcon from '@mui/icons-material/BookmarkBorder'
import BookmarkIcon from '@mui/icons-material/Bookmark'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline'
import PictureAsPdfOutlinedIcon from '@mui/icons-material/PictureAsPdfOutlined'
import LogoutIcon from '@mui/icons-material/Logout'
import CloseIcon from '@mui/icons-material/Close'
import SearchIcon from '@mui/icons-material/Search'
import GearAnimation from '../components/GearAnimation'
import StockChart from '../components/StockChart'
import AgentChatSidebar from '../components/AgentChatSidebar'
import { API_URL } from '../lib/api'
import { exportComprehensiveStockPdf } from '../lib/pdfExport'
import { getActiveAccessToken, supabase } from '../lib/supabaseClient'

function fmtVal(val, suffix = '') {
  if (val === null || val === undefined) return 'N/A'
  return `${val}${suffix}`
}

function fmtCrores(val) {
  if (!val) return 'N/A'
  const cr = val / 1e7
  return `₹${cr.toLocaleString('en-IN', { maximumFractionDigits: 0 })} Cr`
}

function sentimentColor(sentiment) {
  if (sentiment === 'positive') return { bg: '#ecfdf5', fg: '#059669' }
  if (sentiment === 'negative') return { bg: '#fef2f2', fg: '#dc2626' }
  return { bg: '#f1f5f9', fg: '#475569' }
}

function MetricRow({ label, value }) {
  return (
    <Box
      sx={{
        display: 'flex',
        justifyContent: 'space-between',
        py: 0.9,
        borderBottom: '1px solid #f1f5f9',
      }}
    >
      <Typography variant="body2" sx={{ color: 'text.secondary', fontSize: '0.84rem' }}>
        {label}
      </Typography>
      <Typography variant="body2" sx={{ fontWeight: 600, fontSize: '0.84rem', color: 'text.primary' }}>
        {value}
      </Typography>
    </Box>
  )
}

function KpiTile({ label, value, sub, accent }) {
  return (
    <Box
      sx={{
        p: 2,
        borderRadius: '12px',
        bgcolor: '#ffffff',
        border: '1px solid #e2e8f0',
      }}
    >
      <Typography variant="caption" sx={{ color: 'text.secondary', fontWeight: 600, display: 'block', mb: 0.4 }}>
        {label}
      </Typography>
      <Typography variant="h6" sx={{ fontWeight: 800, color: accent || 'text.primary', fontSize: '1.1rem' }}>
        {value}
      </Typography>
      {sub && (
        <Typography variant="caption" sx={{ color: '#94a3b8', fontSize: '0.72rem' }}>
          {sub}
        </Typography>
      )}
    </Box>
  )
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const theme = useTheme()
  const isDesktop = useMediaQuery(theme.breakpoints.up('lg'))
  const [searchParams, setSearchParams] = useSearchParams()

  const initialSymbol =
    searchParams.get('symbol') ||
    localStorage.getItem('stocksage_last_symbol') ||
    'INFY'

  const [symbol, setSymbol] = useState(initialSymbol)
  const [tickerInput, setTickerInput] = useState(initialSymbol)
  const [period, setPeriod] = useState(() => localStorage.getItem('stocksage_pref_period') || '3mo')
  const [dataTab, setDataTab] = useState('metrics')
  const [researchData, setResearchData] = useState(null)
  const [snapshotLoading, setSnapshotLoading] = useState(true)
  const [agentsLoading, setAgentsLoading] = useState(true)
  const [error, setError] = useState('')
  const [mobileChatOpen, setMobileChatOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [drawerTab, setDrawerTab] = useState('history')
  const [historyItems, setHistoryItems] = useState([])
  const [watchlistItems, setWatchlistItems] = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyNote, setHistoryNote] = useState('')
  const [savingWatchlist, setSavingWatchlist] = useState(false)
  const [exportingPdf, setExportingPdf] = useState(false)

  useEffect(() => {
    localStorage.setItem('stocksage_pref_period', period)
  }, [period])

  useEffect(() => {
    let active = true
    const loadWatchlist = async () => {
      const token = await getActiveAccessToken()
      if (!token) return
      try {
        const wlRes = await fetch(`${API_URL}/api/watchlist`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        if (active && wlRes.ok) {
          const wl = await wlRes.json()
          setWatchlistItems(wl.items || [])
        }
      } catch {
        // Ignore silent background fetch
      }
    }
    loadWatchlist()
    return () => { active = false }
  }, [])

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    const cleanUpper = symbol.trim().toUpperCase()

    // Reuse technical chart data fetched on SearchResultModal so the chart renders immediately
    let preseeded = false
    try {
      const rawPreview = sessionStorage.getItem('stocksage_tech_preview')
      if (rawPreview) {
        const parsed = JSON.parse(rawPreview)
        const ageMs = Date.now() - (parsed.storedAt || 0)
        const matchesSym =
          parsed.query === cleanUpper ||
          parsed.symbol === cleanUpper ||
          parsed.symbol === `${cleanUpper}.NS`
        if (ageMs < 120000 && matchesSym && parsed.period === period && parsed.technical) {
          setResearchData({
            resolved: {
              symbol: cleanUpper,
              yfinance_symbol: parsed.technical.symbol || `${cleanUpper}.NS`,
              company_name: cleanUpper,
              exchange: 'NSE',
            },
            period,
            technical: parsed.technical,
          })
          preseeded = true
        }
      }
    } catch {
      // Ignore malformed preview cache
    }

    if (!preseeded) {
      setResearchData(null)
    }
    setSnapshotLoading(!preseeded)
    setAgentsLoading(true)
    setError('')

    const loadSnapshotFast = async () => {
      try {
        const res = await fetch(
          `${API_URL}/api/analysis/snapshot?symbol=${encodeURIComponent(symbol)}&period=${period}`,
          { signal: controller.signal }
        )
        if (!res.ok) return
        const snap = await res.json()
        if (active) {
          setResearchData((prev) => {
            const sameTarget =
              prev?.resolved?.yfinance_symbol === snap?.resolved?.yfinance_symbol &&
              prev?.period === period
            return {
              ...snap,
              agents: sameTarget ? prev?.agents : undefined,
              report: sameTarget ? prev?.report : undefined,
              task_id: sameTarget ? prev?.task_id : undefined,
              persisted: sameTarget ? prev?.persisted : false,
              source_documents: sameTarget ? prev?.source_documents : undefined,
              execution_log: sameTarget ? prev?.execution_log : undefined,
              news: sameTarget && prev?.agents ? prev.news : snap.news,
            }
          })
          setSnapshotLoading(false)
        }
      } catch {
        // Fallback: /api/agents/analyze will populate all fields if snapshot fails
      }
    }

    const loadAgents = async () => {
      try {
        const token = await getActiveAccessToken()
        const headers = token ? { Authorization: `Bearer ${token}` } : {}
        const res = await fetch(
          `${API_URL}/api/agents/analyze?symbol=${encodeURIComponent(symbol)}&period=${period}`,
          { headers, signal: controller.signal }
        )
        if (!res.ok) {
          const errJson = await res.json().catch(() => ({}))
          throw new Error(errJson.detail || `Server responded with ${res.status}`)
        }
        const json = await res.json()
        if (active) {
          setResearchData(json)
          localStorage.setItem('stocksage_last_symbol', symbol)
        }
      } catch (err) {
        if (active && err.name !== 'AbortError') {
          setError(err.message || 'Could not reach backend research API.')
        }
      } finally {
        if (active) {
          setSnapshotLoading(false)
          setAgentsLoading(false)
        }
      }
    }

    loadSnapshotFast()
    loadAgents()

    return () => {
      active = false
      controller.abort()
    }
  }, [symbol, period])

  const openHistoryDrawer = async (initialTab = 'history') => {
    setDrawerTab(initialTab)
    setHistoryOpen(true)
    const token = await getActiveAccessToken()
    if (!token) {
      setHistoryItems([])
      setHistoryNote('Sign in to save stocks and revisit past research reports.')
      return
    }
    setHistoryLoading(true)
    setHistoryNote('')
    try {
      const [histRes, wlRes] = await Promise.all([
        fetch(`${API_URL}/api/history?limit=20`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${API_URL}/api/watchlist`, { headers: { Authorization: `Bearer ${token}` } }),
      ])
      if (histRes.status === 401 || wlRes.status === 401) {
        throw new Error('Session expired — please sign in again.')
      }
      if (histRes.ok) {
        const data = await histRes.json()
        setHistoryItems(data.items || [])
      }
      if (wlRes.ok) {
        const wlData = await wlRes.json()
        setWatchlistItems(wlData.items || [])
      }
    } catch (err) {
      setHistoryNote(err.message || 'Could not load saved data.')
    } finally {
      setHistoryLoading(false)
    }
  }

  const resolvedTicker = (researchData?.resolved?.symbol || symbol || '').trim().toUpperCase()
  const isSavedInWatchlist = watchlistItems.some((w) => w.ticker_symbol?.toUpperCase() === resolvedTicker)

  const handleToggleWatchlist = async () => {
    const token = await getActiveAccessToken()
    if (!token) {
      openHistoryDrawer('watchlist')
      return
    }
    setSavingWatchlist(true)
    try {
      if (isSavedInWatchlist) {
        const res = await fetch(`${API_URL}/api/watchlist/${encodeURIComponent(resolvedTicker)}`, {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${token}` },
        })
        if (res.ok) {
          setWatchlistItems((prev) => prev.filter((w) => w.ticker_symbol?.toUpperCase() !== resolvedTicker))
        }
      } else {
        const res = await fetch(`${API_URL}/api/watchlist`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
          body: JSON.stringify({
            ticker_symbol: resolvedTicker,
            company_name: researchData?.resolved?.company_name || resolvedTicker,
          }),
        })
        if (res.ok) {
          const data = await res.json()
          if (data.item) {
            setWatchlistItems((prev) => [data.item, ...prev.filter((w) => w.ticker_symbol?.toUpperCase() !== resolvedTicker)])
          }
        }
      }
    } finally {
      setSavingWatchlist(false)
    }
  }

  const handleRemoveWatchlistItem = async (e, ticker) => {
    e.stopPropagation()
    const token = await getActiveAccessToken()
    if (!token) return
    const res = await fetch(`${API_URL}/api/watchlist/${encodeURIComponent(ticker)}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    })
    if (res.ok) {
      setWatchlistItems((prev) => prev.filter((w) => w.ticker_symbol !== ticker))
    }
  }

  const handleSwitchSymbol = (nextSym) => {
    const clean = nextSym.trim().toUpperCase()
    if (!clean) return
    setSymbol(clean)
    setTickerInput(clean)
    setSearchParams({ symbol: clean })
  }

  const handleDownloadPdf = async () => {
    if (!researchData?.report && !researchData?.agents) return
    setExportingPdf(true)
    try {
      await exportComprehensiveStockPdf(researchData, symbol)
    } finally {
      setExportingPdf(false)
    }
  }

  const handleLogout = async () => {
    try {
      if (supabase) await supabase.auth.signOut()
    } catch {
      // Clear local session regardless
    }
    localStorage.removeItem('stocksage_token')
    localStorage.removeItem('stocksage_user')
    navigate('/login')
  }

  const tech = researchData?.technical
  const fund = researchData?.fundamentals
  const risk = researchData?.risk
  const agentNews = researchData?.agents?.news?.articles || []
  const newsList = agentNews.length ? agentNews : (researchData?.news || [])
  const histFin = fund?.historical_financials || []

  const riskAccent =
    risk?.risk_level === 'HIGH'
      ? '#dc2626'
      : risk?.risk_level === 'MODERATE'
      ? '#d97706'
      : '#059669'

  return (
    <Box
      sx={{
        height: '100vh',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        backgroundColor: '#f8fafc',
      }}
    >
      {/* Top Bar */}
      <Box
        sx={{
          px: { xs: 2, md: 3 },
          py: 1.25,
          borderBottom: '1px solid',
          borderColor: 'divider',
          backgroundColor: '#ffffff',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1.5,
          flexShrink: 0,
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap">
          <Typography
            sx={{ fontWeight: 800, fontSize: '1.1rem', color: 'primary.main', cursor: 'pointer' }}
            onClick={() => navigate('/')}
          >
            StockSage
          </Typography>

          <TextField
            size="small"
            value={tickerInput}
            onChange={(e) => setTickerInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSwitchSymbol(tickerInput)}
            placeholder="Ticker (e.g. INFY)"
            sx={{ width: 155, '& .MuiInputBase-root': { height: 32, fontSize: '0.8rem' } }}
            InputProps={{
              endAdornment: (
                <IconButton size="small" onClick={() => handleSwitchSymbol(tickerInput)}>
                  <SearchIcon sx={{ fontSize: 16 }} />
                </IconButton>
              ),
            }}
          />

          {watchlistItems.length > 0 && (
            <Stack direction="row" spacing={0.6} sx={{ display: { xs: 'none', md: 'flex' } }}>
              {watchlistItems.slice(0, 6).map((w) => {
                const s = (w.ticker_symbol || '').toUpperCase()
                return (
                  <Chip
                    key={s}
                    label={s}
                    size="small"
                    clickable
                    color={symbol.toUpperCase() === s ? 'primary' : 'default'}
                    variant={symbol.toUpperCase() === s ? 'filled' : 'outlined'}
                    onClick={() => handleSwitchSymbol(s)}
                    sx={{ fontWeight: 600, fontSize: '0.7rem', height: 26 }}
                  />
                )
              })}
            </Stack>
          )}
        </Stack>

        <Stack direction="row" spacing={1} alignItems="center">
          {!isDesktop && (
            <Button
              variant="contained"
              size="small"
              startIcon={<ChatBubbleOutlineIcon />}
              onClick={() => setMobileChatOpen(true)}
            >
              Agents
            </Button>
          )}
          <Button
            variant="outlined"
            size="small"
            disabled={exportingPdf || agentsLoading || (!researchData?.report && !researchData?.agents)}
            startIcon={<PictureAsPdfOutlinedIcon />}
            onClick={handleDownloadPdf}
            sx={{ borderColor: '#cbd5e1', color: 'text.secondary' }}
          >
            {exportingPdf ? 'Building PDF...' : 'Download PDF'}
          </Button>
          <Button
            variant={isSavedInWatchlist ? 'contained' : 'outlined'}
            size="small"
            disabled={savingWatchlist}
            startIcon={isSavedInWatchlist ? <BookmarkIcon /> : <BookmarkBorderIcon />}
            onClick={handleToggleWatchlist}
            sx={!isSavedInWatchlist ? { borderColor: '#cbd5e1', color: 'text.secondary' } : undefined}
          >
            {isSavedInWatchlist ? 'Saved' : 'Save'}
          </Button>
          <Button
            variant="outlined"
            size="small"
            startIcon={<HistoryIcon />}
            onClick={() => openHistoryDrawer('history')}
            sx={{ borderColor: '#cbd5e1', color: 'text.secondary' }}
          >
            History
          </Button>
          <Button
            variant="outlined"
            size="small"
            startIcon={<LogoutIcon />}
            onClick={handleLogout}
            sx={{ borderColor: '#cbd5e1', color: 'text.secondary' }}
          >
            Log out
          </Button>
        </Stack>
      </Box>

      {/* Left pane: stock overview, chart, and data tabs */}
      <Box sx={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        <Box sx={{ flex: 1, overflowY: 'auto', px: { xs: 2, md: 3.5 }, py: 3 }}>
          <Box
            sx={{
              mb: 2.5,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-end',
              flexWrap: 'wrap',
              gap: 2,
            }}
          >
            <Box>
              <Typography variant="caption" sx={{ fontWeight: 700, color: 'primary.main', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
                {researchData?.resolved?.exchange || 'NSE'} · {fund?.sector || researchData?.resolved?.sector || 'Equity'}
              </Typography>
              <Typography variant="h3" sx={{ fontSize: { xs: '1.75rem', md: '2.2rem' }, color: 'text.primary', mt: 0.3 }}>
                {researchData?.resolved?.company_name || symbol.toUpperCase()}
                <Box component="span" sx={{ fontSize: '0.95rem', color: 'text.secondary', ml: 1.5, fontFamily: 'Inter, sans-serif', fontWeight: 600 }}>
                  {researchData?.resolved?.yfinance_symbol || `${symbol.toUpperCase()}.NS`}
                </Box>
              </Typography>
            </Box>

            {tech?.latest_price != null && (
              <Box sx={{ textAlign: { xs: 'left', sm: 'right' } }}>
                <Typography variant="h4" sx={{ fontWeight: 800, color: 'text.primary' }}>
                  ₹{tech.latest_price.toLocaleString('en-IN')}
                </Typography>
                {tech.period_return_pct != null && (
                  <Chip
                    label={`${tech.period_return_pct >= 0 ? '+' : ''}${tech.period_return_pct}% (${period.toUpperCase()})`}
                    size="small"
                    sx={{
                      mt: 0.4,
                      fontWeight: 700,
                      fontSize: '0.75rem',
                      bgcolor: tech.period_return_pct >= 0 ? '#ecfdf5' : '#fef2f2',
                      color: tech.period_return_pct >= 0 ? '#059669' : '#dc2626',
                    }}
                  />
                )}
              </Box>
            )}
          </Box>

          {error && (
            <Alert severity="error" sx={{ mb: 3, borderRadius: '10px' }}>
              {error} — Ensure the FastAPI backend is running on {API_URL}.
            </Alert>
          )}

          {snapshotLoading ? (
            <Box sx={{ py: 10, textAlign: 'center', bgcolor: '#ffffff', borderRadius: '14px', border: '1px solid #e2e8f0' }}>
              <GearAnimation />
              <Typography variant="h6" sx={{ mt: 2, fontWeight: 700 }}>
                Loading Market Data for {symbol.toUpperCase()}...
              </Typography>
              <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
                Preparing price charts, ratios, risk metrics & news while agents synthesize insights
              </Typography>
            </Box>
          ) : researchData ? (
            <>
              {/* Key metrics summary */}
              <Grid container spacing={1.5} sx={{ mb: 2.5 }}>
                <Grid item xs={6} sm={3}>
                  <KpiTile
                    label="P/E Ratio"
                    value={fmtVal(fund?.valuation?.pe_ratio)}
                    sub={`P/B ${fmtVal(fund?.valuation?.pb_ratio)}`}
                  />
                </Grid>
                <Grid item xs={6} sm={3}>
                  <KpiTile
                    label="Return on Equity"
                    value={fmtVal(fund?.profitability?.roe_pct, '%')}
                    sub={`Net Margin ${fmtVal(fund?.profitability?.net_margin_pct, '%')}`}
                  />
                </Grid>
                <Grid item xs={6} sm={3}>
                  <KpiTile
                    label="RSI (14)"
                    value={fmtVal(tech?.indicators?.rsi14)}
                    sub={(tech?.signals?.overall_trend || 'N/A').replace('_', ' ').toUpperCase()}
                  />
                </Grid>
                <Grid item xs={6} sm={3}>
                  <KpiTile
                    label="Risk Profile"
                    value={risk?.risk_level || 'N/A'}
                    sub={`Max DD ${fmtVal(risk?.metrics?.max_drawdown_pct, '%')}`}
                    accent={riskAccent}
                  />
                </Grid>
              </Grid>

              {/* Chart Surface */}
              <Box
                sx={{
                  p: { xs: 2, md: 2.5 },
                  mb: 2.5,
                  bgcolor: '#ffffff',
                  borderRadius: '14px',
                  border: '1px solid #e2e8f0',
                }}
              >
                <StockChart
                  chartData={tech?.chart_data || []}
                  symbol={researchData.resolved.yfinance_symbol}
                  period={period}
                  onPeriodChange={setPeriod}
                />
                <Typography variant="caption" sx={{ display: 'block', mt: 1, color: '#94a3b8' }}>
                  {tech?.disclaimer}
                </Typography>
              </Box>

              {/* Ratios, financial history, and news tabs */}
              <Box
                sx={{
                  bgcolor: '#ffffff',
                  borderRadius: '14px',
                  border: '1px solid #e2e8f0',
                  overflow: 'hidden',
                }}
              >
                <Tabs
                  value={dataTab}
                  onChange={(_, v) => setDataTab(v)}
                  sx={{ px: 2.5, borderBottom: '1px solid #e2e8f0', minHeight: 44 }}
                >
                  <Tab value="metrics" label="Indicators & Ratios" sx={{ textTransform: 'none', fontWeight: 600, minHeight: 44 }} />
                  <Tab value="history" label="Financial History" sx={{ textTransform: 'none', fontWeight: 600, minHeight: 44 }} />
                  <Tab value="news" label={`News & Sources (${newsList.length})`} sx={{ textTransform: 'none', fontWeight: 600, minHeight: 44 }} />
                </Tabs>

                <Box sx={{ p: 3 }}>
                  {dataTab === 'metrics' && (
                    <Grid container spacing={4}>
                      <Grid item xs={12} md={4}>
                        <Typography variant="overline" sx={{ fontWeight: 800, color: 'primary.main', display: 'block', mb: 1 }}>
                          Technicals
                        </Typography>
                        <MetricRow label="SMA (20)" value={fmtVal(tech?.indicators?.sma20)} />
                        <MetricRow label="SMA (50)" value={fmtVal(tech?.indicators?.sma50)} />
                        <MetricRow label="EMA (20)" value={fmtVal(tech?.indicators?.ema20)} />
                        <MetricRow label="MACD / Signal" value={`${fmtVal(tech?.indicators?.macd)} / ${fmtVal(tech?.indicators?.macd_signal)}`} />
                        <MetricRow label="Volatility (Ann.)" value={fmtVal(tech?.indicators?.annualized_volatility_pct, '%')} />
                      </Grid>

                      <Grid item xs={12} md={4}>
                        <Typography variant="overline" sx={{ fontWeight: 800, color: 'primary.main', display: 'block', mb: 1 }}>
                          Fundamentals
                        </Typography>
                        <MetricRow label="Market Cap" value={fmtCrores(fund?.valuation?.market_cap)} />
                        <MetricRow label="Operating Margin" value={fmtVal(fund?.profitability?.operating_margin_pct, '%')} />
                        <MetricRow label="Debt / Equity" value={fmtVal(fund?.financial_stability?.debt_to_equity)} />
                        <MetricRow label="Current Ratio" value={fmtVal(fund?.financial_stability?.current_ratio)} />
                        <MetricRow label="Rev Growth (YoY)" value={fmtVal(fund?.growth?.revenue_growth_yoy_pct, '%')} />
                      </Grid>

                      <Grid item xs={12} md={4}>
                        <Typography variant="overline" sx={{ fontWeight: 800, color: 'primary.main', display: 'block', mb: 1 }}>
                          Quantitative Risk
                        </Typography>
                        <MetricRow label="Max Drawdown" value={fmtVal(risk?.metrics?.max_drawdown_pct, '%')} />
                        <MetricRow label="Peak → Trough" value={`${fmtVal(risk?.metrics?.peak_price)} → ${fmtVal(risk?.metrics?.trough_price)}`} />
                        <MetricRow label="Current Drawdown" value={fmtVal(risk?.metrics?.current_drawdown_pct, '%')} />
                        <MetricRow label="95% Daily VaR" value={fmtVal(risk?.metrics?.var_95_daily_pct, '%')} />
                        <MetricRow label="Sharpe Proxy" value={fmtVal(risk?.metrics?.sharpe_proxy)} />
                      </Grid>
                    </Grid>
                  )}

                  {dataTab === 'history' && (
                    histFin.length > 0 ? (
                      <Table size="small">
                        <TableHead>
                          <TableRow>
                            <TableCell sx={{ fontWeight: 700, color: 'text.secondary', pl: 0 }}>Fiscal Period</TableCell>
                            <TableCell align="right" sx={{ fontWeight: 700, color: 'text.secondary' }}>Total Revenue</TableCell>
                            <TableCell align="right" sx={{ fontWeight: 700, color: 'text.secondary', pr: 0 }}>Net Income</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {histFin.map((row) => (
                            <TableRow key={row.period}>
                              <TableCell sx={{ pl: 0, fontWeight: 600 }}>{row.period}</TableCell>
                              <TableCell align="right">{fmtCrores(row.revenue)}</TableCell>
                              <TableCell align="right" sx={{ pr: 0 }}>{fmtCrores(row.net_income)}</TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    ) : (
                      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                        Multi-year income statements unavailable from yfinance for this symbol.
                      </Typography>
                    )
                  )}

                  {dataTab === 'news' && (
                    newsList.length === 0 ? (
                      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                        No recent news headlines retrieved for this symbol.
                      </Typography>
                    ) : (
                      <Stack divider={<Divider />} spacing={1.5}>
                        {newsList.map((item, idx) => {
                          const sColor = sentimentColor(item.sentiment)
                          return (
                            <Box key={idx} sx={{ pt: idx ? 1 : 0 }}>
                              <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={1.5}>
                                <Box>
                                  <Link
                                    href={item.source_url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    underline="hover"
                                    sx={{ fontWeight: 600, fontSize: '0.88rem', color: 'text.primary', display: 'inline-flex', alignItems: 'center', gap: 0.5 }}
                                  >
                                    {item.title}
                                    <OpenInNewIcon sx={{ fontSize: 13 }} />
                                  </Link>
                                  {item.takeaway && item.takeaway !== item.title && (
                                    <Typography variant="body2" sx={{ color: 'text.secondary', fontSize: '0.81rem', mt: 0.35 }}>
                                      {item.takeaway}
                                    </Typography>
                                  )}
                                  <Typography variant="caption" sx={{ display: 'block', color: '#94a3b8', mt: 0.3 }}>
                                    {item.publisher} · {item.published_at ? item.published_at.slice(0, 10) : 'Recent'}
                                  </Typography>
                                </Box>
                                {item.sentiment && (
                                  <Chip
                                    label={item.sentiment.toUpperCase()}
                                    size="small"
                                    sx={{ height: 20, fontSize: '0.64rem', fontWeight: 700, bgcolor: sColor.bg, color: sColor.fg, flexShrink: 0 }}
                                  />
                                )}
                              </Stack>
                            </Box>
                          )
                        })}
                      </Stack>
                    )
                  )}
                </Box>
              </Box>
            </>
          ) : null}
        </Box>

        {/* Right sidebar: agent reports and follow-up Q&A */}
        {isDesktop ? (
          <Box
            sx={{
              width: { lg: 500, xl: 560 },
              borderLeft: '1px solid',
              borderColor: 'divider',
              height: '100%',
              flexShrink: 0,
            }}
          >
            <AgentChatSidebar symbol={symbol} researchData={researchData} loading={agentsLoading} />
          </Box>
        ) : (
          <Drawer
            anchor="right"
            open={mobileChatOpen}
            onClose={() => setMobileChatOpen(false)}
            PaperProps={{ sx: { width: '92vw', maxWidth: 500 } }}
          >
            <AgentChatSidebar symbol={symbol} researchData={researchData} loading={agentsLoading} />
          </Drawer>
        )}
      </Box>

      {/* Saved history and watchlist drawer */}
      <Drawer
        anchor="left"
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        PaperProps={{ sx: { width: '90vw', maxWidth: 390, p: 2.5 } }}
      >
        <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
          <Typography variant="h6" sx={{ fontWeight: 700, fontSize: '1.05rem' }}>
            Workspace Library
          </Typography>
          <IconButton size="small" onClick={() => setHistoryOpen(false)}>
            <CloseIcon fontSize="small" />
          </IconButton>
        </Stack>
        <Tabs
          value={drawerTab}
          onChange={(_, v) => setDrawerTab(v)}
          sx={{ mb: 2, borderBottom: '1px solid #e2e8f0', minHeight: 38 }}
        >
          <Tab value="history" label={`History (${historyItems.length})`} sx={{ textTransform: 'none', fontWeight: 600, minHeight: 38 }} />
          <Tab value="watchlist" label={`Watchlist (${watchlistItems.length})`} sx={{ textTransform: 'none', fontWeight: 600, minHeight: 38 }} />
        </Tabs>

        {historyLoading ? (
          <Box sx={{ py: 6, textAlign: 'center' }}>
            <CircularProgress size={24} />
          </Box>
        ) : historyNote ? (
          <Box sx={{ py: 2 }}>
            <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
              {historyNote}
            </Typography>
            <Button variant="contained" size="small" onClick={() => navigate('/login')}>
              Sign in
            </Button>
          </Box>
        ) : drawerTab === 'watchlist' ? (
          watchlistItems.length === 0 ? (
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              No saved stocks yet. Click Save in the top bar to bookmark an NSE stock.
            </Typography>
          ) : (
            <Stack spacing={1.25}>
              {watchlistItems.map((item) => (
                <Box
                  key={item.id || item.ticker_symbol}
                  onClick={() => {
                    handleSwitchSymbol(item.ticker_symbol)
                    setHistoryOpen(false)
                  }}
                  sx={{
                    p: 1.5,
                    borderRadius: '10px',
                    border: '1px solid #e2e8f0',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    '&:hover': { borderColor: '#1a56db', bgcolor: '#f8fafc' },
                  }}
                >
                  <Box>
                    <Typography variant="body2" sx={{ fontWeight: 700 }}>
                      {item.ticker_symbol}
                    </Typography>
                    <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                      {item.company_name || item.ticker_symbol}
                    </Typography>
                  </Box>
                  <IconButton size="small" onClick={(e) => handleRemoveWatchlistItem(e, item.ticker_symbol)}>
                    <DeleteOutlineIcon fontSize="small" />
                  </IconButton>
                </Box>
              ))}
            </Stack>
          )
        ) : historyItems.length === 0 ? (
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
            No saved research runs yet. Run any stock analysis while signed in to record history.
          </Typography>
        ) : (
          <Stack spacing={1.25}>
            {historyItems.map((item) => (
              <Box
                key={item.id}
                onClick={() => {
                  if (item.requested_period) setPeriod(item.requested_period)
                  handleSwitchSymbol(item.ticker_symbol)
                  setHistoryOpen(false)
                }}
                sx={{
                  p: 1.5,
                  borderRadius: '10px',
                  border: '1px solid #e2e8f0',
                  cursor: 'pointer',
                  '&:hover': { borderColor: '#1a56db', bgcolor: '#f8fafc' },
                }}
              >
                <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 0.5 }}>
                  <Typography variant="body2" sx={{ fontWeight: 700 }}>
                    {item.ticker_symbol} · {(item.requested_period || '3mo').toUpperCase()}
                  </Typography>
                  {item.recommendation && (
                    <Chip
                      label={item.recommendation}
                      size="small"
                      sx={{ height: 20, fontSize: '0.68rem', fontWeight: 700 }}
                    />
                  )}
                </Stack>
                {item.summary && (
                  <Typography variant="caption" sx={{ display: 'block', color: 'text.secondary', mb: 0.5 }}>
                    {item.summary.slice(0, 110)}{item.summary.length > 110 ? '...' : ''}
                  </Typography>
                )}
                <Typography variant="caption" sx={{ color: '#94a3b8', fontSize: '0.7rem' }}>
                  {item.created_at ? new Date(item.created_at).toLocaleString('en-IN') : ''}
                </Typography>
              </Box>
            ))}
          </Stack>
        )}
      </Drawer>
    </Box>
  )
}
