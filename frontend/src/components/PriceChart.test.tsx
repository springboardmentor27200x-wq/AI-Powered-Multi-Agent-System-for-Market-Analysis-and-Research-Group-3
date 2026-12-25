import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Plotly from 'plotly.js-finance-dist-min'
import type { Bar } from '../lib/types'
import { PriceChart } from './PriceChart'

vi.mock('plotly.js-finance-dist-min', () => ({
  default: {
    react: vi.fn(),
    purge: vi.fn(),
  },
}))

const mockReact = vi.mocked(Plotly.react)

const SAMPLE_BARS: Bar[] = [
  { date: '2025-01-02', open: 100, high: 105, low: 99, close: 104, adj_close: 104, volume: 1200000, is_adjusted: true },
  { date: '2025-01-03', open: 104, high: 110, low: 103, close: 108, adj_close: 108, volume: 1500000, is_adjusted: true },
]

describe('PriceChart', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('defaults to line view with Line before Candlesticks and toggles to candlesticks', () => {
    render(<PriceChart bars={SAMPLE_BARS} currency="USD" />)

    const buttons = screen.getAllByRole('button')
    expect(buttons.map(btn => btn.textContent)).toEqual(['Line', 'Candlesticks'])

    const lineBtn = screen.getByRole('button', { name: 'Line' })
    const candlesBtn = screen.getByRole('button', { name: 'Candlesticks' })

    expect(lineBtn.getAttribute('aria-pressed')).toBe('true')
    expect(candlesBtn.getAttribute('aria-pressed')).toBe('false')
    expect(mockReact).toHaveBeenCalledTimes(1)
    expect((mockReact.mock.calls[0][1] as Array<{ type: string }>)[0].type).toBe('scatter')

    fireEvent.click(candlesBtn)

    expect(lineBtn.getAttribute('aria-pressed')).toBe('false')
    expect(candlesBtn.getAttribute('aria-pressed')).toBe('true')
    expect(mockReact).toHaveBeenCalledTimes(2)
    expect((mockReact.mock.calls[1][1] as Array<{ type: string }>)[0].type).toBe('candlestick')
  })

  it('renders empty message when no bars are provided', () => {
    render(<PriceChart bars={[]} currency="USD" />)
    expect(screen.getByRole('heading', { name: 'Price history' })).toBeTruthy()
    expect(screen.getByText(/No price bars are available for this window/i)).toBeTruthy()
  })
})
