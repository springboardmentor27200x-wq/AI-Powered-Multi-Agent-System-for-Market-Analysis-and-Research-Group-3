import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useAuth } from './AuthContext'
import { AuthProvider } from './AuthProvider'

function Account() {
  const { user, status } = useAuth()
  return <p>{user?.email ?? status}</p>
}

function renderAccount() {
  render(<AuthProvider><Account /></AuthProvider>)
}

const account = { id: 12, email: 'reader@example.com' }

describe('Workspace session recovery', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('retries a temporary failure opening a workspace without redirecting to login', async () => {
    const fetch = vi.fn().mockRejectedValueOnce(new Error('Network down'))
      .mockResolvedValueOnce(Response.json(account))
    vi.stubGlobal('fetch', fetch)
    renderAccount()
    fireEvent.click(await screen.findByRole('button', { name: 'Retry connection' }))
    expect(await screen.findByText(account.email)).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('keeps a session through a temporary refresh error and ends it on explicit rejection', async () => {
    vi.useFakeTimers()
    const fetch = vi.fn().mockResolvedValueOnce(Response.json(account))
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
    vi.stubGlobal('fetch', fetch)
    await act(async () => { renderAccount() })
    await act(async () => { await vi.advanceTimersByTimeAsync(12 * 60_000) })
    expect(screen.getByText(account.email)).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(12 * 60_000) })
    expect(screen.getByText('anonymous')).toBeTruthy()
  })
})
