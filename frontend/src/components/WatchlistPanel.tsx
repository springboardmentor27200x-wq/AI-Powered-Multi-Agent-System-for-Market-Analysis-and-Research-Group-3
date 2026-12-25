import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiFetch } from '../lib/api'
import type { InstrumentDetail, WatchlistItem, WatchlistResponse } from '../lib/types'

export interface WatchlistButtonProps {
  instrumentId: number
  symbol?: string
  inWatchlist?: boolean
  initialSaved?: boolean
  onChange?: (saved: boolean) => void
  variant?: 'default' | 'hero'
  className?: string
}

export function WatchlistButton({
  instrumentId,
  symbol,
  inWatchlist,
  initialSaved,
  onChange,
  variant = 'default',
  className = '',
}: WatchlistButtonProps) {
  const [internalSaved, setInternalSaved] = useState(initialSaved ?? false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  const isControlled = inWatchlist !== undefined
  const saved = isControlled ? inWatchlist : internalSaved

  useEffect(() => {
    if (isControlled || initialSaved !== undefined) return
    let active = true
    apiFetch<WatchlistResponse>('/api/watchlist')
      .then(data => {
        if (!active) return
        setInternalSaved(data.items.some(item => item.instrument.id === instrumentId))
      })
      .catch(() => {
        // Leave default state if watchlist cannot be preloaded
      })
    return () => {
      active = false
    }
  }, [instrumentId, initialSaved, isControlled])

  async function handleToggle() {
    if (pending) return
    setPending(true)
    setError('')
    try {
      if (saved) {
        await apiFetch<void>(`/api/watchlist/${instrumentId}`, { method: 'DELETE' })
        if (!isControlled) setInternalSaved(false)
        onChange?.(false)
      } else {
        await apiFetch<WatchlistItem>('/api/watchlist', {
          method: 'POST',
          body: JSON.stringify({ instrument_id: instrumentId }),
        })
        if (!isControlled) setInternalSaved(true)
        onChange?.(true)
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not update watchlist.')
    } finally {
      setPending(false)
    }
  }

  const buttonTone = variant === 'hero'
    ? saved
      ? 'border-mint bg-mint text-pine hover:bg-mint/90'
      : 'border-mint/35 bg-white/10 text-white hover:bg-white/18'
    : saved
      ? 'border-accent/40 bg-accent-soft text-accent hover:bg-accent-soft/80'
      : 'border-rule bg-panel text-ink hover:bg-paper'

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <button
        type="button"
        aria-pressed={saved}
        disabled={pending}
        onClick={() => void handleToggle()}
        title={symbol ? `${saved ? 'Remove' : 'Save'} ${symbol}` : undefined}
        className={`inline-flex min-h-11 items-center gap-1.5 rounded-md border px-3 py-2 text-xs font-semibold transition-colors disabled:opacity-60 ${buttonTone} ${className}`.trim()}
      >
        <span aria-hidden="true">{saved ? '★' : '☆'}</span>
        <span>{saved ? 'In watchlist' : 'Save to watchlist'}</span>
      </button>
      {error && (
        <span role="alert" className={`text-xs ${variant === 'hero' ? 'text-loss-soft' : 'text-loss'}`}>
          {error}
        </span>
      )}
    </div>
  )
}

export interface WatchlistPanelProps {
  onSelect?: (instrument: InstrumentDetail) => void
  className?: string
}

export function WatchlistPanel({ onSelect, className = '' }: WatchlistPanelProps) {
  const [items, setItems] = useState<WatchlistItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [removingId, setRemovingId] = useState<number | null>(null)

  const loadWatchlist = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await apiFetch<WatchlistResponse>('/api/watchlist')
      setItems(data.items)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not load your watchlist.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    apiFetch<WatchlistResponse>('/api/watchlist')
      .then(data => {
        if (!active) return
        setItems(data.items)
        setError('')
      })
      .catch((caught: unknown) => {
        if (!active) return
        setError(caught instanceof ApiError ? caught.message : 'Could not load your watchlist.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  async function handleRemove(instrumentId: number) {
    if (removingId !== null) return
    setRemovingId(instrumentId)
    setError('')
    try {
      await apiFetch<void>(`/api/watchlist/${instrumentId}`, { method: 'DELETE' })
      setItems(current => current.filter(item => item.instrument.id !== instrumentId))
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not remove stock from watchlist.')
    } finally {
      setRemovingId(null)
    }
  }

  return (
    <section
      aria-labelledby="watchlist-heading"
      className={`panel p-5 sm:p-6 ${className}`.trim()}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 id="watchlist-heading" className="font-serif text-2xl text-ink">
            Your watchlist
          </h2>
        </div>
        {items.length > 0 && (
          <span className="tnum rounded-md bg-paper px-2.5 py-1 text-xs font-medium text-muted">
            {items.length} saved
          </span>
        )}
      </div>

      {error && (
        <div role="alert" className="form-error mt-4 flex flex-wrap items-center justify-between gap-2">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void loadWatchlist()}
            className="btn-quiet min-h-8"
          >
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div role="status" className="mt-4 space-y-2.5" aria-busy="true">
          <p className="sr-only">Loading saved watchlist…</p>
          {[0, 1].map(row => (
            <div key={row} className="flex items-center justify-between gap-3 rounded-lg border border-rule px-4 py-3">
              <div className="space-y-2">
                <div className="h-4 w-40 animate-pulse rounded bg-rule motion-reduce:animate-none" />
                <div className="h-3 w-28 animate-pulse rounded bg-rule/70 motion-reduce:animate-none" />
              </div>
              <div className="h-8 w-20 animate-pulse rounded bg-rule/70 motion-reduce:animate-none" />
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="mt-3 flex items-start gap-3 border-t border-rule pt-4">
          <span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft text-xl leading-none text-accent">☆</span>
          <div className="min-w-0 text-sm">
            <p className="font-semibold text-ink">No saved stocks yet.</p>
            <p className="mt-0.5 text-muted">Open a stock and choose <strong className="font-semibold text-ink">Save to watchlist</strong> to find it here.</p>
          </div>
        </div>
      ) : (
        <ul className="mt-3 divide-y divide-rule border-t border-rule">
          {items.map(item => {
            const inst = item.instrument
            return (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3 last:pb-0"
              >
                <div className="min-w-0 flex-1">
                  {inst.is_active === false ? (
                    <p className="text-sm text-muted">{inst.symbol} · {inst.name} · Listing inactive</p>
                  ) : <Link
                    to={`/research/${inst.id}`}
                    onClick={() => onSelect?.(inst)}
                    className="group inline-flex flex-wrap items-baseline gap-x-2 gap-y-0.5 rounded-sm focus-visible:outline-2"
                  >
                    <span className="tnum font-serif text-lg font-semibold text-ink group-hover:text-accent group-hover:underline">
                      {inst.symbol}
                    </span>
                    <span className="text-sm font-medium text-ink">{inst.name}</span>
                  </Link>}
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted">
                    <span>{inst.exchange}</span>
                    {inst.sector && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span>{inst.sector}</span>
                      </>
                    )}
                    <span aria-hidden="true">·</span>
                    <span>{inst.currency}</span>
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={removingId === inst.id}
                    aria-label={`Remove ${inst.symbol} from watchlist`}
                    onClick={() => void handleRemove(inst.id)}
                    className="btn-quiet min-h-9 text-loss hover:border-loss/40 hover:bg-loss-soft"
                  >
                    {removingId === inst.id ? 'Removing…' : 'Remove'}
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
