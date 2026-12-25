import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../lib/api'

/** Block repeated submissions while a provider or the API asks us to back off. */
export function useRetryAfter() {
  const [seconds, setSeconds] = useState(0)
  const waiting = seconds > 0

  useEffect(() => {
    if (!waiting) return
    const timer = window.setInterval(() => setSeconds(value => Math.max(value - 1, 0)), 1000)
    return () => window.clearInterval(timer)
  }, [waiting])

  const backOff = useCallback((error: unknown) => {
    if (error instanceof ApiError && (error.status === 429 || error.retryAfterSeconds)) {
      setSeconds(Math.ceil(error.retryAfterSeconds || 5))
    }
  }, [])

  return { seconds, waiting, backOff }
}
