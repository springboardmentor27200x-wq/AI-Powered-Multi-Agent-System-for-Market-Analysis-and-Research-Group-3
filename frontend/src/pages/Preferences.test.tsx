import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { Preferences } from './Preferences'

const updateMe = vi.fn()

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: { email: 'reader@example.com', market_pref: 'IN', default_period: '5Y' },
    updateMe,
  }),
}))

describe('Research preferences', () => {
  it('starts with account defaults, retains edits after failures, and retries the save', async () => {
    updateMe.mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce(undefined)
    render(<MemoryRouter><Preferences /></MemoryRouter>)

    const market = screen.getByLabelText('Preferred market') as HTMLSelectElement
    const period = screen.getByLabelText('Default analysis period') as HTMLSelectElement
    const save = screen.getByRole('button', { name: 'Save preferences' }) as HTMLButtonElement
    expect(market.value).toBe('IN')
    expect(period.value).toBe('5Y')
    expect(save.disabled).toBe(true)
    fireEvent.change(market, { target: { value: 'US' } })
    fireEvent.change(period, { target: { value: '1Y' } })
    fireEvent.click(save)
    expect(save.disabled).toBe(true)
    expect((await screen.findByRole('alert')).textContent).toContain('Could not save')
    expect(market.value).toBe('US')
    expect(period.value).toBe('1Y')
    fireEvent.click(save)
    expect((await screen.findByRole('status')).textContent).toContain('Preferences saved')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(updateMe).toHaveBeenCalledTimes(2)
    expect(updateMe).toHaveBeenLastCalledWith({ market_pref: 'US', default_period: '1Y' })
  })
})
