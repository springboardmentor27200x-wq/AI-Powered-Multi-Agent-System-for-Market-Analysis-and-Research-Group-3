import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, apiFetch, refreshOnce, setUnauthorizedHandler } from '../lib/api'
import type { User } from '../lib/types'
import { AuthContext } from './AuthContext'
import type { AuthContextValue, AuthStatus } from './AuthContext'

const REFRESH_INTERVAL_MS = 12 * 60 * 1000

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [sessionError, setSessionError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const markAnonymous = useCallback(() => {
    setUser(null)
    setStatus('anonymous')
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(markAnonymous)
    return () => setUnauthorizedHandler(null)
  }, [markAnonymous])

  useEffect(() => {
    const controller = new AbortController()
    apiFetch<User>('/api/auth/me', { signal: controller.signal })
      .then(me => {
        if (controller.signal.aborted) return
        setUser(me)
        setStatus('authenticated')
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) markAnonymous()
        else setSessionError(true)
      })
    return () => controller.abort()
  }, [markAnonymous, attempt])

  // Share a single rotation with the API interceptor if a request expires mid-refresh.
  useEffect(() => {
    if (status !== 'authenticated') return
    let active = true
    const timer = window.setInterval(() => {
      refreshOnce()
        .then(valid => { if (active && !valid) markAnonymous() })
        .catch(() => { /* The next API request can retry a transient failure. */ })
    }, REFRESH_INTERVAL_MS)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [status, markAnonymous])

  const login = useCallback(async (email: string, password: string) => {
    const me = await apiFetch<User>(
      '/api/auth/login',
      { method: 'POST', body: JSON.stringify({ email, password }) },
      false,
    )
    setUser(me)
    setStatus('authenticated')
  }, [])

  const register = useCallback(async (email: string, password: string, fullName?: string) => {
    const me = await apiFetch<User>(
      '/api/auth/register',
      {
        method: 'POST',
        body: JSON.stringify({ email, password, full_name: fullName || null }),
      },
      false,
    )
    setUser(me)
    setStatus('authenticated')
  }, [])

  const logout = useCallback(async () => {
    await apiFetch<void>('/api/auth/logout', { method: 'POST' }, false)
    markAnonymous()
  }, [markAnonymous])

  const updateMe = useCallback(
    async (changes: Partial<Pick<User, 'full_name' | 'market_pref' | 'default_period'>>) => {
      const me = await apiFetch<User>('/api/auth/me', {
        method: 'PATCH',
        body: JSON.stringify(changes),
      })
      setUser(current => current?.id === me.id ? me : current)
    },
    [],
  )

  const value = useMemo<AuthContextValue>(
    () => ({ user, status, login, register, logout, updateMe }),
    [user, status, login, register, logout, updateMe],
  )

  if (status === 'loading') {
    return (
      <main className="flex min-h-full items-center justify-center p-4">
        <section className="panel max-w-sm space-y-3 p-5">
          {sessionError ? <>
            <p role="alert" className="text-sm">Cannot reach the sign-in service. Check your connection and try again.</p>
            <button type="button" className="btn-primary" onClick={() => {
              setSessionError(false)
              setAttempt(value => value + 1)
            }}>
              Retry connection
            </button>
          </> : <p role="status" className="text-sm">Checking your session…</p>}
        </section>
      </main>
    )
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
