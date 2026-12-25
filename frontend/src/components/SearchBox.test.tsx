import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from '../lib/api'
import { SearchBox } from './SearchBox'

vi.mock('../lib/api', async importOriginal => ({
  ...await importOriginal<typeof import('../lib/api')>(),
  apiFetch: vi.fn(),
}))
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ user: { id: 25 } }) }))

const lookup = vi.mocked(apiFetch)
const listing = { id: 101, symbol: 'TCS', name: 'Tata Consultancy Services', market: 'IN', exchange: 'BSE', currency: 'INR' }

function showSearch() {
  render(
    <MemoryRouter initialEntries={['/research']}>
      <Routes>
        <Route path="/research" element={<SearchBox size="lg" />} />
        <Route path="/research/101" element={<h1>TCS BSE</h1>} />
      </Routes>
    </MemoryRouter>,
  )
  return screen.getByRole('combobox')
}

async function tick(ms = 300) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

describe('Live listing discovery', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => {
    vi.useRealTimers()
    lookup.mockReset()
    localStorage.clear()
  })

  it('debounces input, supports exchange-qualified tickers and cancels obsolete requests', async () => {
    lookup.mockImplementationOnce(() => new Promise(() => {}))
      .mockResolvedValueOnce({ items: [listing], total: 1 })
    const input = showSearch()
    fireEvent.click(screen.getByRole('button', { name: 'India' }))
    fireEvent.change(input, { target: { value: 'Ta' } })
    fireEvent.change(input, { target: { value: 'Tata' } })
    await tick()
    expect(lookup).toHaveBeenCalledTimes(1)
    expect(lookup.mock.calls[0][0]).toContain('market=IN')
    fireEvent.change(input, { target: { value: 'TCS.BO' } })
    expect(lookup.mock.calls[0][1]?.signal?.aborted).toBe(true)
    await tick()
    expect(lookup.mock.calls[1][0]).toContain('q=TCS.BO')
    expect(screen.getByRole('option').textContent).toContain('BSE')
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.getByRole('heading', { name: 'TCS BSE' })).toBeTruthy()
  })

  it('shows known matches during outages and permits retry without retyping the query', async () => {
    lookup.mockResolvedValueOnce({ items: [listing], total: 1, provider_unavailable: true })
      .mockResolvedValueOnce({ items: [], total: 0 })
    showSearch()
    fireEvent.click(screen.getByRole('button', { name: /TCS.BO/ }))
    await tick()
    expect(screen.getByRole('status').textContent).toContain('known listings only')
    expect(screen.getByRole('option')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry search' }))
    await tick()
    expect(screen.getByRole('status').textContent).toContain('No matching stocks')
    expect(lookup.mock.calls[0][0]).toEqual(lookup.mock.calls[1][0])
  })

  it('waits for Retry-After and only sends the most recent query after cooldown', async () => {
    lookup.mockRejectedValueOnce(new ApiError(429, 'busy', 'Please retry', null, 10))
      .mockResolvedValueOnce({ items: [], total: 0 })
    const input = showSearch()
    fireEvent.change(input, { target: { value: 'AAPL' } })
    await tick()
    expect(screen.getByText(/Try again in 10s/)).toBeTruthy()
    fireEvent.change(input, { target: { value: 'XYZ.NS' } })
    await tick(9000)
    expect(lookup).toHaveBeenCalledTimes(1)
    await tick(1000)
    expect(lookup.mock.calls[1][0]).toContain('q=XYZ.NS')
  })
})
