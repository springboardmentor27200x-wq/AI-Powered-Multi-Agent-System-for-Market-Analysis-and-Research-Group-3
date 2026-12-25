import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../lib/api'
import type { Instrument, PriceSeries, ResearchBrief as Brief } from '../lib/types'
import { ResearchBrief } from './ResearchBrief'

vi.mock('plotly.js-finance-dist-min', () => ({
  default: {
    react: vi.fn(),
    purge: vi.fn(),
  },
}))

vi.mock('../lib/api', async importOriginal => {
  const actual = await importOriginal<typeof import('../lib/api')>()
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

const mockApiFetch = vi.mocked(apiFetch)

const AAPL: Instrument = {
  id: 1,
  symbol: 'AAPL',
  name: 'Apple Inc.',
  exchange: 'NASDAQ',
  market: 'US',
  currency: 'USD',
  display: 'AAPL · Apple Inc. (NASDAQ)',
}

const RELIANCE: Instrument = {
  id: 2,
  symbol: 'RELIANCE',
  name: 'Reliance Industries Ltd.',
  exchange: 'NSE',
  market: 'IN',
  currency: 'INR',
  display: 'RELIANCE · Reliance Industries Ltd. (NSE)',
}

const SAMPLE_SERIES: PriceSeries = {
  instrument: AAPL,
  period: '2Y',
  price_basis: 'raw',
  source: 'yfinance',
  captured_at: '2025-05-01T12:00:00Z',
  provider_mode: 'live',
  cached: true,
  bars: [
    { date: '2025-04-30', open: 205, high: 210, low: 204, close: 208, adj_close: 208, volume: 1000000, is_adjusted: true },
    { date: '2025-05-01', open: 208, high: 214, low: 207, close: 212, adj_close: 212, volume: 1200000, is_adjusted: true },
  ],
  quality: {
    id: 1,
    status: 'ok',
    provider: 'yfinance',
    period: '2Y',
    rows_fetched: 2,
    rows_stored: 2,
    rows_dropped: 0,
    rows_quarantined: 0,
    duplicates_removed: 0,
    window_start: '2025-04-30',
    window_end: '2025-05-01',
    findings: [],
    created_at: '2025-05-01T12:00:00',
  },
}

const SAMPLE_BRIEF: Brief = {
  generated_at: '2025-05-01T12:00:00Z',
  mode: 'live',
  price_source: 'yfinance',
  fundamentals: {
    status: 'success',
    request: { as_of: '2025-05-01' },
    findings: ['Annual net income grew strongly.'],
    limitations: [],
    sources: [],
    ratios: {
      revenue_growth: 0.14,
      net_margin: 0.25,
      roe: 0.32,
      debt_to_equity: 0.4,
      price_to_annual_earnings: 28,
      price_to_book: 12,
    },
    fiscal_year_end: '2024-09-28',
    sector_benchmark: {
      sector: 'Information Technology',
      peer_count: 1,
      median_net_margin: 0.22,
      median_revenue_growth: 0.11,
      median_roe: 0.28,
      median_debt_to_equity: 0.45,
      median_pe: 26,
      median_pb: 8,
      peers: [
        {
          symbol: 'MSFT',
          name: 'Microsoft Corp.',
          exchange: 'NASDAQ',
          market: 'US',
          fiscal_year_end: '2024-06-30',
          net_margin: 0.22,
          revenue_growth: 0.11,
          roe: 0.28,
          debt_to_equity: 0.45,
          price_to_annual_earnings: 26,
          price_to_book: 8,
        },
      ],
      sources: [],
    },
  },
  technical: {
    status: 'success',
    request: { as_of: '2025-05-01' },
    findings: ['Upward trend on 2025-05-01: adjusted close 212.00'],
    limitations: [],
    sources: [],
    annualized_volatility: 0.24,
    latest: {
      date: '2025-05-01',
      sma: 205,
      ema: 215,
      rsi: 62,
      macd: 1.5,
    },
  },
  news: {
    status: 'success',
    request: { as_of: '2025-05-01' },
    findings: [],
    limitations: [],
    sources: [],
    articles: [
      {
        summary: 'Apple beats estimates',
        sentiment: 'positive',
        event_type: 'earnings',
        context: null,
        official: false,
        source: {
          title: 'Apple beats estimates',
          url: 'https://example.com/news/1',
          publisher: 'Reuters',
          published_at: '2025-05-01T10:00:00Z',
          updated_at: null,
          retrieved_at: '2025-05-01T12:00:00Z',
        },
      },
    ],
  },
  risk: {
    status: 'success',
    request: { as_of: '2025-05-01' },
    findings: [
      'Diverging signals: fundamental (annual revenue growth 14.0%) and technical (MACD -1.2 on 2025-05-01). Annual financial statements show expanding revenue, whereas recent price momentum (MACD) has turned negative.',
    ],
    limitations: [],
    sources: [],
    annualized_volatility: 0.24,
    maximum_drawdown: -0.22,
  },
}

describe('ResearchBrief', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('displays plain-English definitions, status badges, specific conflicts, peer comparison, and USD risk examples', async () => {
    mockApiFetch
      .mockResolvedValueOnce(SAMPLE_BRIEF)
      .mockResolvedValueOnce({ indicators: [], limitations: [], status: 'unavailable' })

    render(
      <ResearchBrief
        instrument={AAPL}
        period="2Y"
        series={SAMPLE_SERIES}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Run research' }))

    const conflicts = await screen.findAllByText(/Diverging signals: fundamental/i)
    expect(conflicts.length).toBeGreaterThanOrEqual(1)
    expect(screen.queryByText('The agents found conflicting signals.')).toBeNull()

    // Fundamentals plain-English definitions & badges
    expect(screen.getByText('Strong growth')).toBeTruthy()
    expect(screen.getByText('High margin')).toBeTruthy()
    expect(screen.getByText(/Share of every dollar\/rupee of sales kept as net profit/i)).toBeTruthy()

    // Sector Peer Comparison table
    expect(screen.getByText(/Sector peer comparison · Information Technology/i)).toBeTruthy()
    expect(screen.getByText('Sector median')).toBeTruthy()
    expect(screen.getByText('MSFT')).toBeTruthy()

    // Technical tab: SMA/EMA compare against latestClose=212 -> SMA 205 (above), EMA 215 (below)
    fireEvent.click(screen.getByRole('tab', { name: 'Technical' }))
    expect(screen.getByText('Price above avg')).toBeTruthy()
    expect(screen.getByText('Price below avg')).toBeTruthy()
    expect(screen.getByText('Balanced (30–70)')).toBeTruthy()
    expect(screen.getByText('Positive momentum')).toBeTruthy()

    await waitFor(() => {
      expect(screen.getByText(/Compares the daily price to its 20-day simple \(SMA\)/i)).toBeTruthy()
    })

    // Risk tab: concrete USD monetary examples ($1,000)
    fireEvent.click(screen.getByRole('tab', { name: 'Risk' }))
    const riskPanel = screen.getByRole('tabpanel', { name: 'Risk' })
    expect(within(riskPanel).getByText('Notable drop')).toBeTruthy()
    expect(within(riskPanel).getByText('Moderate swings')).toBeTruthy()
    expect(within(riskPanel).getByText(/A \$1,000 investment at the peak would have fallen by \$220 to \$780/i)).toBeTruthy()
    expect(within(riskPanel).getByText(/On a \$1,000 investment, 24% annualized volatility represents typical 1-year swings of roughly ±\$240/i)).toBeTruthy()
  })

  it('uses INR 10,000 concrete risk examples and clean empty peer benchmark message', async () => {
    const inrBrief: Brief = {
      ...SAMPLE_BRIEF,
      fundamentals: {
        ...SAMPLE_BRIEF.fundamentals,
        sector_benchmark: {
          sector: 'Energy',
          peer_count: 0,
          median_net_margin: null,
          median_revenue_growth: null,
          median_roe: null,
          median_debt_to_equity: null,
          median_pe: null,
          median_pb: null,
          peers: [],
          sources: [],
        },
      },
    }
    mockApiFetch.mockResolvedValueOnce(inrBrief)

    render(
      <ResearchBrief
        instrument={RELIANCE}
        period="2Y"
        series={null}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Run research' }))

    expect(await screen.findByText(/No comparable sector financials are available for this period\./i)).toBeTruthy()

    // Technical without series falls back to "Reference" badge for SMA/EMA
    fireEvent.click(screen.getByRole('tab', { name: 'Technical' }))
    expect(screen.getAllByText('Reference')).toHaveLength(2)

    // Risk with INR currency uses 10,000 stake
    fireEvent.click(screen.getByRole('tab', { name: 'Risk' }))
    expect(screen.getByText(/Concrete example: A .*10,000 investment at the peak/i)).toBeTruthy()
  })
})
