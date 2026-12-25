import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from './AppShell'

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


function renderShell() {
  return render(
    <MemoryRouter initialEntries={['/research']}>
      <AppShell>
        <div>Workspace content</div>
      </AppShell>
    </MemoryRouter>,
  )
}

describe('AppShell', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('explains close timing without claiming real-time prices', () => {
    renderShell()
    expect(screen.getByText(/Prices can be delayed/)).toBeTruthy()
    expect(screen.getByText(/Educational research only/)).toBeTruthy()
  })

  it('opens, filters, and closes the Investing 101 / Glossary drawer', async () => {
    renderShell()

    fireEvent.click(screen.getByRole('button', { name: 'Investing 101' }))

    const dialog = screen.getByRole('dialog', { name: 'Plain-English Glossary' })
    expect(dialog).toBeTruthy()
    expect(screen.getByText('Investing Basics')).toBeTruthy()
    expect(screen.getByText('Fundamentals')).toBeTruthy()
    expect(screen.getByText('Technical Indicators')).toBeTruthy()
    expect(screen.getByText('Risk & Data Quality')).toBeTruthy()

    const searchInput = screen.getByPlaceholderText(/Search terms/i)
    fireEvent.change(searchInput, { target: { value: 'drawdown' } })
    expect(screen.getByText('Maximum Drawdown')).toBeTruthy()
    expect(screen.queryByText('Net Margin')).toBeNull()

    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Plain-English Glossary' })).toBeNull()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Investing 101' }))
    expect(screen.getByRole('dialog', { name: 'Plain-English Glossary' })).toBeTruthy()

    // Clear search and filter by category pill
    fireEvent.change(screen.getByPlaceholderText(/Search terms/i), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Indicators' }))
    expect(screen.getByText('RSI (14-day Relative Strength Index)')).toBeTruthy()
    expect(screen.queryByText('Net Margin')).toBeNull()

    // Searching for a Fundamentals term while Indicators is active offers a category reset
    fireEvent.change(screen.getByPlaceholderText(/Search terms/i), { target: { value: 'margin' } })
    expect(screen.getByText(/No terms in Technical Indicators match “margin”\./i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Show all categories' }))
    expect(screen.getByText('Net Margin')).toBeTruthy()

    fireEvent.change(screen.getByPlaceholderText(/Search terms/i), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'All' }))
    expect(screen.getByText('Net Margin')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Close glossary' }))
    expect(screen.queryByRole('dialog', { name: 'Plain-English Glossary' })).toBeNull()
  })
})
