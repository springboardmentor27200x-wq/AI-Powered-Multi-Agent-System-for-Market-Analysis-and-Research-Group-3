import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../lib/api'
import { Reports } from './Reports'

vi.mock('../lib/api', async importOriginal => {
  const actual = await importOriginal<typeof import('../lib/api')>()
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

const mockApiFetch = vi.mocked(apiFetch)

describe('Reports page', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state with Search a stock CTA', async () => {
    mockApiFetch.mockResolvedValueOnce({ items: [] })

    render(
      <MemoryRouter>
        <Reports />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { name: 'No saved reports yet' })).toBeTruthy()
    const cta = screen.getByRole('link', { name: 'Search a stock' })
    expect(cta.getAttribute('href')).toBe('/research')
  })

  it('renders report count and filters reports when more than 3 exist', async () => {
    mockApiFetch.mockResolvedValueOnce({
      items: [
        { report_id: 1, ticker: 'AAPL', company: 'Apple Inc.', period: '2Y', created_at: '2025-05-01T12:00:00Z', summary: 'Strong margins' },
        { report_id: 2, ticker: 'MSFT', company: 'Microsoft Corp.', period: '1Y', created_at: '2025-05-02T12:00:00Z', summary: 'Cloud growth' },
        { report_id: 3, ticker: 'NVDA', company: 'NVIDIA Corp.', period: '5Y', created_at: '2025-05-03T12:00:00Z', summary: 'AI demand' },
        { report_id: 4, ticker: 'RELIANCE', company: 'Reliance Industries Ltd.', period: '2Y', created_at: '2025-05-04T12:00:00Z', summary: 'Energy and retail' },
      ],
    })

    render(
      <MemoryRouter>
        <Reports />
      </MemoryRouter>,
    )

    expect(await screen.findByText('4 reports')).toBeTruthy()
    const filterInput = screen.getByPlaceholderText(/Filter by ticker/i)
    fireEvent.change(filterInput, { target: { value: 'reliance' } })

    expect(screen.getByText(/RELIANCE · Reliance Industries Ltd\./)).toBeTruthy()
    expect(screen.queryByText(/AAPL · Apple Inc\./)).toBeNull()
  })
})

it('keeps newer entries when loading the rest of the history', async () => {
  const entry = { period: '1Y', created_at: '2025-05-01T12:00:00Z', company: 'Example' }
  mockApiFetch
    .mockResolvedValueOnce({ items: [{ ...entry, report_id: 5, ticker: 'AAPL' }], next_before_id: 5 })
    .mockResolvedValueOnce({ items: [{ ...entry, report_id: 3, ticker: 'MSFT' }], next_before_id: null })
  render(<MemoryRouter><Reports /></MemoryRouter>)
  fireEvent.click(await screen.findByRole('button', { name: 'Load older reports' }))
  expect(await screen.findByText(/MSFT · Example/)).toBeTruthy()
  expect(screen.getByText(/AAPL · Example/)).toBeTruthy()
  expect(screen.queryByText('Load older reports')).toBeNull()
  expect(mockApiFetch).toHaveBeenCalledWith('/api/reports?before_id=5')
})
