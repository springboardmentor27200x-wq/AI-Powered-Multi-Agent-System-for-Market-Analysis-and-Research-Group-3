import type { FieldError } from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

/** Paths that must never trigger the silent-refresh interceptor. */
const NO_RETRY_PREFIXES = [
  '/api/auth/login',
  '/api/auth/register',
  '/api/auth/refresh',
  '/api/auth/logout',
]

interface ErrorEnvelope {
  code?: string
  message?: string
  details?: FieldError[] | null
}

export class ApiError extends Error {
  status: number
  code: string
  details: FieldError[] | null

  retryAfterSeconds?: number

  constructor(status: number, code: string, message: string, details: FieldError[] | null, retryAfterSeconds?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.retryAfterSeconds = retryAfterSeconds
  }
}

let unauthorizedHandler: (() => void) | null = null
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn
}

let refreshInFlight: Promise<boolean> | null = null

export async function refreshOnce(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${API_BASE}/api/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
    })
      .then(response => {
        if (response.ok) return true
        if (response.status === 401 || response.status === 403) return false
        throw new ApiError(response.status, 'refresh_unavailable', 'Session check interrupted. Please retry.', null, retryDelay(response))
      })
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

function retryDelay(response: Response): number | undefined {
  const value = response.headers?.get('Retry-After')
  if (!value) return undefined
  if (/^\d+$/.test(value)) return Number(value)
  const at = Date.parse(value)
  return Number.isFinite(at) ? Math.max(0, Math.ceil((at - Date.now()) / 1000)) : undefined
}

function shouldRetry(path: string): boolean {
  return !NO_RETRY_PREFIXES.some((prefix) => path.startsWith(prefix))
}

export async function apiFetch<T>(path: string, init?: RequestInit, retry = true): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers ?? {}),
    },
  })

  if (response.status === 401 && !init?.signal?.aborted && retry && shouldRetry(path)) {
    const refreshed = await refreshOnce()
    if (refreshed) {
      return apiFetch<T>(path, init, false)
    }
    if (!init?.signal?.aborted) unauthorizedHandler?.()
  }

  if (!response.ok) {
    let payload: { error?: ErrorEnvelope } = {}
    try {
      payload = await response.json()
    } catch {
      // non-JSON error body
    }
    const error = payload.error ?? {}
    throw new ApiError(
      response.status,
      error.code ?? 'request_failed',
      error.message ?? `Request failed with status ${response.status}`,
      error.details ?? null,
      retryDelay(response),
    )
  }

  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}
