import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from '../lib/api'
import type { InstrumentDetail, WatchlistItem } from '../lib/types'
import { WatchlistButton, WatchlistPanel } from './WatchlistPanel'

vi.mock('../lib/api', async importOriginal => {
  const actual = await importOriginal<typeof import('../lib/api')>()
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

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

const RELIANCE: InstrumentDetail = {
  id: 2,
  symbol: 'RELIANCE',
  name: 'Reliance Industries Ltd.',
  exchange: 'NSE',
  market: 'IN',
  currency: 'INR',
  display: 'RELIANCE · Reliance Industries Ltd. (NSE)',
  timezone: 'Asia/Kolkata',
  sector: 'Energy',
  provider_symbol: 'RELIANCE.NS',
  is_active: true,
}

const WATCHLIST_ITEMS: WatchlistItem[] = [
  { id: 10, instrument: AAPL, created_at: '2025-05-01T10:00:00Z' },
  { id: 11, instrument: RELIANCE, created_at: '2025-05-01T09:00:00Z' },
]

describe('WatchlistPanel', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('keeps delisted stocks removable without linking to unavailable research', async () => {
    mockApiFetch.mockResolvedValueOnce({
      items: [{ ...WATCHLIST_ITEMS[0], instrument: { ...AAPL, is_active: false } }],
    })
    render(<MemoryRouter><WatchlistPanel /></MemoryRouter>)
    expect(await screen.findByText(/Listing inactive/)).toBeTruthy()
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByRole('button', { name: 'Remove AAPL from watchlist' })).toBeTruthy()
  })

  it('loads and displays saved stocks and removes an item via DELETE', async () => {
    mockApiFetch
      .mockResolvedValueOnce({ items: WATCHLIST_ITEMS })
      .mockResolvedValueOnce(undefined)

    render(
      <MemoryRouter>
        <WatchlistPanel />
      </MemoryRouter>,
    )

    expect(await screen.findByText('AAPL')).toBeTruthy()
    expect(screen.getByText('Apple Inc.')).toBeTruthy()
    expect(screen.getByText('Information Technology')).toBeTruthy()
    expect(screen.getByText('RELIANCE')).toBeTruthy()
    expect(screen.getByText('Energy')).toBeTruthy()

    const links = screen.getAllByRole('link', { name: /AAPL|Open/ })
    expect(links.some(link => link.getAttribute('href') === '/research/1')).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: 'Remove AAPL from watchlist' }))

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith('/api/watchlist/1', { method: 'DELETE' })
      expect(screen.queryByText('AAPL')).toBeNull()
    })
    expect(screen.getByText('RELIANCE')).toBeTruthy()
  })

  it('shows empty state when watchlist is empty', async () => {
    mockApiFetch.mockResolvedValueOnce({ items: [] })

    render(
      <MemoryRouter>
        <WatchlistPanel />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/No saved stocks yet\./i)).toBeTruthy()
  })

  it('shows an error alert and retries loading', async () => {
    mockApiFetch
      .mockRejectedValueOnce(new ApiError(500, 'server_error', 'Watchlist failed', null))
      .mockResolvedValueOnce({ items: [WATCHLIST_ITEMS[0]] })

    render(
      <MemoryRouter>
        <WatchlistPanel />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('Watchlist failed')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('AAPL')).toBeTruthy()
  })
})

describe('WatchlistButton', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('toggles saved state via POST and DELETE', async () => {
    mockApiFetch
      .mockResolvedValueOnce({ items: [] })
      .mockResolvedValueOnce(WATCHLIST_ITEMS[0])
      .mockResolvedValueOnce(undefined)

    const onChange = vi.fn()
    render(<WatchlistButton instrumentId={1} symbol="AAPL" onChange={onChange} />)

    const button = await screen.findByRole('button', { name: /Save to watchlist/i })
    expect(button.getAttribute('aria-pressed')).toBe('false')

    fireEvent.click(button)

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith('/api/watchlist', {
        method: 'POST',
        body: JSON.stringify({ instrument_id: 1 }),
      })
      expect(button.getAttribute('aria-pressed')).toBe('true')
    })
    expect(screen.getByRole('button', { name: /In watchlist/i })).toBeTruthy()
    expect(onChange).toHaveBeenCalledWith(true)

    fireEvent.click(button)

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith('/api/watchlist/1', { method: 'DELETE' })
      expect(button.getAttribute('aria-pressed')).toBe('false')
    })
    expect(onChange).toHaveBeenCalledWith(false)
  })
})
