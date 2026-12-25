import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { QualityReport } from '../lib/types'
import { QualityPanel } from './QualityPanel'

function makeQuality(overrides: Partial<QualityReport> = {}): QualityReport {
  return {
    id: 1,
    status: 'ok',
    provider: 'yfinance',
    period: '2Y',
    rows_fetched: 250,
    rows_stored: 250,
    rows_dropped: 0,
    rows_quarantined: 0,
    duplicates_removed: 0,
    window_start: '2023-05-01',
    window_end: '2025-05-01',
    findings: [],
    created_at: '2025-05-01T12:00:00',
    ...overrides,
  }
}

describe('QualityPanel', () => {
  it('renders plain-English ok trust summary and keeps raw audit details collapsed in <details>', () => {
    const { container } = render(<QualityPanel quality={makeQuality()} />)

    expect(
      screen.getByText(/Trustworthy price history: All 250 trading sessions passed completeness and price-integrity checks\./i),
    ).toBeTruthy()

    const details = container.querySelector('details')
    expect(details).toBeTruthy()
    expect(details?.open).toBe(false)
    expect(screen.getByText(/Validation audit details/i)).toBeTruthy()
    expect(screen.getByText('250 of 250')).toBeTruthy()
  })

  it('renders degraded trust summary with plain-English caveats', () => {
    render(
      <QualityPanel
        quality={makeQuality({
          status: 'degraded',
          rows_fetched: 250,
          rows_stored: 245,
          rows_dropped: 3,
          rows_quarantined: 2,
          findings: [
            {
              code: 'stale_data',
              severity: 'warning',
              count: 1,
              message: 'Latest close is 14 days old.',
              dates: ['2025-04-17'],
            },
          ],
        })}
      />,
    )

    expect(
      screen.getByText(
        /Use with extra care: 245 sessions loaded, with data caveats \(stale prices, 3 dropped rows, 2 quarantined rows\)\./i,
      ),
    ).toBeTruthy()
    expect(screen.getByText(/Validation audit details \(1 findings\)/i)).toBeTruthy()
  })

  it('renders failed trust summary', () => {
    render(<QualityPanel quality={makeQuality({ status: 'failed', rows_stored: 0 })} />)

    expect(
      screen.getByText(
        /Do not rely on these prices: Validation failed because no clean, usable price history could be verified\./i,
      ),
    ).toBeTruthy()
  })
})
