import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, setUnauthorizedHandler } from './api'

function response(status: number, body?: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response
}

describe('apiFetch', () => {
  afterEach(() => {
    setUnauthorizedHandler(null)
    vi.unstubAllGlobals()
  })

  it('raises the API error envelope', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        response(400, { error: { code: 'bad_request', message: 'Bad input' } }),
      ),
    )

    await expect(apiFetch('/api/example')).rejects.toMatchObject({
      status: 400,
      code: 'bad_request',
      message: 'Bad input',
    })
  })

  it('returns undefined for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(204)))
    await expect(apiFetch('/api/example')).resolves.toBeUndefined()
  })

  it('refreshes once and retries a 401', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(response(204))
      .mockResolvedValueOnce(response(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(apiFetch('/api/example')).resolves.toEqual({ ok: true })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('surfaces retry delays without replaying a rate-limited request', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, {
      status: 429, headers: { 'Retry-After': '13' },
    }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(apiFetch('/api/research', { method: 'POST' })).rejects.toMatchObject({
      status: 429, retryAfterSeconds: 13,
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('keeps the session when a refresh is temporarily unavailable', async () => {
    const onLogout = vi.fn()
    setUnauthorizedHandler(onLogout)
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(response(503)))
    await expect(apiFetch('/api/reports')).rejects.toMatchObject({
      status: 503, code: 'refresh_unavailable',
    })
    expect(onLogout).not.toHaveBeenCalled()
  })
})
