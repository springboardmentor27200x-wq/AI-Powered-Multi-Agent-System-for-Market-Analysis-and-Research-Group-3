import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from '../lib/api'
import type { InstrumentDetail, PriceSeries } from '../lib/types'
import { Research } from './Research'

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

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 1,
      email: 'investor@example.com',
      full_name: 'New Investor',
      market_pref: 'US',
      default_period: '2Y',
      created_at: '2025-01-01T00:00:00Z',
    },
    status: 'authenticated',
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    updateMe: vi.fn(),
  }),
}))

const mockApiFetch = vi.mocked(apiFetch)

const AAPL: InstrumentDetail = {
  id: 1,
  symbol: 'AAPL',
  name: 'Apple Inc.',
  exchange: 'NASDAQ',
  market: 'US',
  currency: 'USD',
  display: 'AAPL · Apple Inc. (NASDAQ)',
  timezone: 'America/New_York',
  sector: 'Information Technology',
  provider_symbol: 'AAPL',
  is_active: true,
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
    { date: '2023-05-01', open: 100, high: 102, low: 100, close: 100, adj_close: 100, volume: 1000000, is_adjusted: true },
    { date: '2025-05-01', open: 124, high: 130, low: 120, close: 125, adj_close: 125, volume: 1500000, is_adjusted: true },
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
    window_start: '2023-05-01',
    window_end: '2025-05-01',
    findings: [],
    created_at: '2025-05-01T12:00:00',
  },
}

describe('Research page', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('renders Before You Invest modal trigger and WatchlistPanel on landing screen', async () => {
    mockApiFetch.mockResolvedValue({ items: [] })

    render(
      <MemoryRouter initialEntries={['/research']}>
        <Routes>
          <Route path="/research" element={<Research />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { name: 'Research a stock' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' })).toBeTruthy()
    expect(await screen.findByText(/No saved stocks yet\./i)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' }))
    expect(screen.getByRole('dialog', { name: 'Before You Invest: How to Use This Tool' })).toBeTruthy()
  })

  it('renders total period return, position in range, WatchlistButton, BeforeYouInvestModal, and opens the report form on demand', async () => {
    mockApiFetch.mockImplementation(async (path: string) => {
      if (path === '/api/instruments/1') return AAPL
      if (path.startsWith('/api/instruments/1/prices')) return SAMPLE_SERIES
      if (path === '/api/watchlist') return { items: [] }
      if (path === '/api/health') {
        return {
          status: 'ok',
          version: '0.1.0',
          database: 'ok',
          provider_mode: 'live',
          report_ai_configured: false,
        }
      }
      throw new Error(`Unexpected path: ${path}`)
    })

    render(
      <MemoryRouter initialEntries={['/research/1']}>
        <Routes>
          <Route path="/research/:instrumentId" element={<Research />} />
        </Routes>
      </MemoryRouter>,
    )

    await screen.findByTestId('price-chart')
    const chart = screen.getByRole('region', { name: 'Price history' })
    const title = screen.getByRole('heading', { level: 1, name: 'AAPL' })
    const overview = screen.getByRole('region', { name: 'Stock overview' })
    const brief = screen.getByRole('region', { name: 'Research brief' })
    expect(overview.contains(title)).toBe(true)
    expect(overview.compareDocumentPosition(chart) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(chart.compareDocumentPosition(brief) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(chart.contains(screen.getByRole('button', { name: '5Y' }))).toBe(true)
    expect(screen.getByRole('link', { name: 'Go to analysis' }).getAttribute('href')).toBe(`#${brief.id}`)

    expect(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Save to watchlist/i })).toBeTruthy()
    const saveReport = screen.getByRole('button', { name: 'Save report' })
    expect(brief.contains(saveReport)).toBe(true)
    expect(saveReport.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByRole('heading', { name: 'Save a research report' })).toBeNull()

    fireEvent.click(saveReport)
    expect(saveReport.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByRole('heading', { name: 'Save a research report' })).toBeTruthy()
    fireEvent.change(screen.getByRole('textbox', { name: /Research question/i }), { target: { value: 'Price momentum' } })

    fireEvent.click(saveReport)
    expect(screen.queryByRole('heading', { name: 'Save a research report' })).toBeNull()
    fireEvent.click(saveReport)
    const question = screen.getByRole('textbox', { name: /Research question/i }) as HTMLInputElement
    expect(question.value).toBe('Price momentum')

    const priceDetails = screen.getByText('Price details and data quality')
    expect(priceDetails.closest('details')?.open).toBe(false)
    fireEvent.click(priceDetails)
    expect(priceDetails.closest('details')?.open).toBe(true)

    // Period return (100 -> 125 = +25.00%) & Position in range ((125 - 100) / (130 - 100) = 83%)
    await waitFor(() => {
      expect(screen.getByText('Period return (2Y)')).toBeTruthy()
      expect(screen.getByText('+25.00%')).toBeTruthy()
      expect(screen.getByText('Position in range')).toBeTruthy()
      expect(screen.getByText('83% (Near period high)')).toBeTruthy()
    })

    // Switching period keeps the existing chart visible while updating
    fireEvent.click(screen.getByRole('button', { name: '5Y' }))
    expect(screen.getByText('Updating 5Y prices…')).toBeTruthy()
    expect(screen.getByText('Period return (2Y)')).toBeTruthy()
  })

  it('shows retrieval time and clears stale prices when an explicit refresh fails', async () => {
    mockApiFetch.mockImplementation(async (path: string) => {
      if (path === '/api/instruments/1') return AAPL
      if (path === '/api/instruments/1/prices?period=2Y&refresh=false') return SAMPLE_SERIES
      if (path === '/api/instruments/1/prices?period=2Y&refresh=true') {
        throw new ApiError(503, 'provider_unavailable', 'Provider is unavailable.', null)
      }
      if (path === '/api/watchlist') return { items: [] }
      throw new Error(`Unexpected path: ${path}`)
    })
    render(
      <MemoryRouter initialEntries={['/research/1']}>
        <Routes>
          <Route path="/research/:instrumentId" element={<Research />} />
        </Routes>
      </MemoryRouter>,
    )
    const attribution = await screen.findByText(/yfinance · Cached · Retrieved/)
    expect(attribution.querySelector('time')?.getAttribute('datetime')).toBe(SAMPLE_SERIES.captured_at)
    fireEvent.click(screen.getByRole('button', { name: 'Refresh prices' }))
    expect(await screen.findByText(/The price feed is unavailable/)).toBeTruthy()
    expect(screen.queryByTestId('price-chart')).toBeNull()
    expect(screen.getByRole('button', { name: 'Run research' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retry price data' })).toBeTruthy()
  })

  it('hides stale previous-period series when a period switch fails', async () => {
    mockApiFetch.mockImplementation(async (path: string) => {
      if (path === '/api/instruments/1') return AAPL
      if (path === '/api/instruments/1/prices?period=2Y&refresh=false') return SAMPLE_SERIES
      if (path === '/api/instruments/1/prices?period=5Y&refresh=false') {
        throw new Error('Network down')
      }
      if (path === '/api/watchlist') return { items: [] }
      if (path === '/api/health') {
        return {
          status: 'ok',
          version: '0.1.0',
          database: 'ok',
          provider_mode: 'live',
          report_ai_configured: false,
        }
      }
      throw new Error(`Unexpected path: ${path}`)
    })

    render(
      <MemoryRouter initialEntries={['/research/1']}>
        <Routes>
          <Route path="/research/:instrumentId" element={<Research />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Period return (2Y)')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '5Y' }))

    expect(await screen.findByText('Cannot reach the API.')).toBeTruthy()
    expect(screen.queryByText('Period return (2Y)')).toBeNull()
  })
})
