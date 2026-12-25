export type Period = '1Y' | '2Y' | '5Y'
export type Market = 'US' | 'IN'

export interface User {
  id: number
  email: string
  full_name: string | null
  market_pref: Market
  default_period: Period
  created_at: string
}

export interface Instrument {
  id: number
  symbol: string
  name: string
  exchange: 'NSE' | 'BSE' | 'NYSE' | 'NASDAQ'
  market: Market
  currency: string
  display: string
}

export interface InstrumentDetail extends Instrument {
  timezone: string
  sector: string | null
  provider_symbol: string
  is_active: boolean
}

export interface Bar {
  date: string
  open: number
  high: number
  low: number
  close: number
  adj_close: number | null
  volume: number
  is_adjusted: boolean
}

export interface QualityFinding {
  code: string
  severity: 'info' | 'warning' | 'error'
  count: number
  message: string
  dates: string[]
}

export interface QualityReport {
  id: number
  status: 'ok' | 'degraded' | 'failed'
  provider: string
  period: Period
  rows_fetched: number
  rows_stored: number
  rows_dropped: number
  rows_quarantined: number
  duplicates_removed: number
  window_start: string | null
  window_end: string | null
  findings: QualityFinding[]
  created_at: string
}

export interface PriceSeries {
  instrument: Instrument
  period: Period
  price_basis: string
  source: string
  captured_at: string | null
  provider_mode: string
  cached: boolean
  bars: Bar[]
  quality: QualityReport
}

export interface FieldError {
  field: string
  message: string
}

export interface ResearchSource {
  title: string
  url: string
  publisher: string | null
  published_at: string | null
  updated_at: string | null
  retrieved_at: string
}

export interface ResearchResult {
  status: 'success' | 'partial' | 'unavailable'
  request: { as_of: string }
  findings: string[]
  limitations: string[]
  sources: ResearchSource[]
}

export interface HealthStatus {
  status: string
  version: string
  database: string
  provider_mode: 'live'
  report_ai_configured?: boolean
}

export interface PeerComparisonRow {
  symbol: string
  name: string
  exchange: string
  market: string
  fiscal_year_end: string
  net_margin: number | null
  revenue_growth: number | null
  roe: number | null
  debt_to_equity: number | null
  price_to_annual_earnings: number | null
  price_to_book: number | null
}

export interface SectorBenchmark {
  sector: string
  peer_count: number
  median_net_margin: number | null
  median_revenue_growth: number | null
  median_roe: number | null
  median_debt_to_equity: number | null
  median_pe: number | null
  median_pb: number | null
  peers: PeerComparisonRow[]
  sources: ResearchSource[]
}

export interface WatchlistItem {
  id: number
  instrument: InstrumentDetail
  created_at: string
}

export interface WatchlistResponse {
  items: WatchlistItem[]
}

export interface SectorPeersResponse {
  instrument_id: number
  sector: string | null
  peers: InstrumentDetail[]
}

export interface FundamentalSnapshot {
  ratios: Record<string, number>
  fiscal_year_end: string | null
  currency: string | null
  peer_symbol: string | null
  peer_margin: number | null
  sector_benchmark: SectorBenchmark | null
}

export interface TechnicalSnapshot {
  as_of: string | null
  sma: number | null
  ema: number | null
  rsi: number | null
  macd: number | null
  macd_signal: number | null
  macd_histogram: number | null
  annualized_volatility: number | null
  latest_close: number | null
  trend: string | null
}

export interface RiskSnapshot {
  annualized_volatility: number | null
  maximum_drawdown: number | null
  currency: string | null
}

export interface NewsSnapshot {
  total: number
  positive: number
  negative: number
  neutral: number
}

export interface ReportMetrics {
  fundamentals: FundamentalSnapshot | null
  technical: TechnicalSnapshot | null
  risk: RiskSnapshot | null
  news: NewsSnapshot | null
}

export interface ResearchBrief {
  generated_at: string
  mode: 'live'
  price_source: string | null
  fundamentals: ResearchResult & {
    ratios: Record<string, number>
    fiscal_year_end: string | null
    peer_symbol?: string | null
    peer_margin?: number | null
    sector_benchmark?: SectorBenchmark | null
  }
  technical: ResearchResult & {
    annualized_volatility: number | null
    latest: { date: string; sma: number | null; ema: number | null; rsi: number | null; macd: number | null } | null
  }
  news: ResearchResult & {
    articles: { summary: string; sentiment: 'positive' | 'negative' | 'neutral'; source: ResearchSource;
      event_type: string; context: string | null; official: boolean }[]
  }
  risk: ResearchResult & { annualized_volatility: number | null; maximum_drawdown: number | null }
}

export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed'

export interface AgentProgress {
  agent: string
  status: TaskStatus
  quality: 'success' | 'partial' | 'unavailable' | null
  attempts: number
  error: string | null
}

export interface TaskProgress {
  elapsed_ms: number | null
  model_usage: {
    input_tokens: number
    output_tokens: number
    estimated_cost_usd: number | null
  } | null
  task_id: number
  status: TaskStatus
  agents: AgentProgress[]
  error: string | null
  report_id: number | null
  skipped_sections?: string[]
  scope_note?: string | null
}

export interface ReportSummary {
  report_id: number
  task_id: number
  ticker: string
  company: string
  period: Period
  created_at: string
  summary: string | null
}

export interface ReportList {
  items: ReportSummary[]
  next_before_id: number | null
}

export interface SavedEvidence {
  section: 'overview' | 'fundamental' | 'technical' | 'news' | 'risk' | 'conflicts'
  kind: 'fact' | 'calculated_metric'
  text: string
  source_ids: number[]
}

export interface SavedInterpretation {
  text: string
  evidence_ids: number[]
}

export interface SavedReportContent {
  overview: InstrumentDetail
  quality: Record<string, 'success' | 'partial' | 'unavailable'>
  company: string
  ticker: string
  period: Period
  question: string | null
  provider_mode: string
  model: string
  synthesis_mode?: 'ai' | 'deterministic'
  fallback_reason?: string | null
  skipped_sections?: string[]
  scope_note?: string | null
  metrics?: ReportMetrics | null
  evidence: Record<string, SavedEvidence>
  limitations: Record<string, string[]>
  sources: Record<string, ResearchSource>
  interpretations: SavedInterpretation[]
}

export interface SavedReport {
  report_id: number
  task_id: number
  created_at: string
  content: SavedReportContent
}

export const PERIODS: Period[] = ['1Y', '2Y', '5Y']
