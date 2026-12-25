import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError, apiFetch } from '../lib/api'
import type { Instrument, Market } from '../lib/types'

interface SearchResponse {
  items: Instrument[]
  total: number
  provider_unavailable?: boolean
}

type SearchResult = SearchResponse & { term: string; market?: Market; error?: string }

function searchFeedback(result: SearchResult | null, seconds: number) {
  if (seconds) return `Search is busy. Try again in ${seconds}s.`
  if (!result) return 'Searching listings…'
  if (result.error) return result.error
  const count = result.items.length
  if (result.provider_unavailable) return count
    ? 'Live search is unavailable. Showing known listings only.'
    : 'Live search is unavailable. Try again shortly.'
  if (!count) return result.market
    ? 'No matching stocks in this market. Change the market or ticker.'
    : 'No matching stocks. Try a company name or exchange suffix.'
  if (result.total > count) return `Showing ${count} of ${result.total} matches. Add more letters to narrow the search.`
  return `${count} matching ${count === 1 ? 'listing' : 'listings'}`
}

const searchTips = [
  ['Apple', 'Company name'],
  ['RELIANCE.NS', 'NSE ticker'],
  ['TCS.BO', 'BSE ticker'],
]

interface SearchBoxProps {
  size?: 'md' | 'lg'
  intro?: ReactNode
}

type RecentStock = Pick<Instrument, 'id' | 'symbol' | 'exchange'>
const recentLimit = 4

function readRecent(key: string): RecentStock[] | null {
  try {
    const entries: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
    if (!Array.isArray(entries)) return []
    return entries.filter(entry => entry && Number.isInteger(entry.id) && entry.id > 0
      && typeof entry.symbol === 'string' && typeof entry.exchange === 'string').slice(0, recentLimit)
  } catch {
    return null
  }
}

export function SearchBox({ size = 'md', intro }: SearchBoxProps) {
  const navigate = useNavigate()
  const inputId = useId()
  const resultsId = `${inputId}-results`
  const input = useRef<HTMLInputElement>(null)
  const { user } = useAuth()
  const recentKey = `stock-research:recent-searches:${user?.id}`
  const [market, setMarket] = useState<Market>()
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<SearchResult | null>(null)
  const { seconds, waiting, backOff } = useRetryAfter()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [recent, setRecent] = useState(() => readRecent(recentKey) ?? [])
  const term = query.trim()
  const debounced = useDebouncedValue(term, 300)
  const current = result?.term === query.trim() && result.market === market ? result : null
  const items = current?.items ?? []
  const expanded = open && items.length > 0
  const loading = open && Boolean(term) && current === null && !waiting
  const box = useRef<HTMLDivElement | null>(null)
  const large = size === 'lg'

  useEffect(() => {
    if (!open || !debounced || debounced !== term || waiting || current) return
    const controller = new AbortController()
    const params = new URLSearchParams({ q: debounced, limit: '25' })
    if (market) params.set('market', market)

    apiFetch<SearchResponse>(`/api/instruments/search?${params.toString()}`, {
      signal: controller.signal,
    })
      .then((data) => {
        if (controller.signal.aborted) return
        setResult({ term: debounced, market, ...data })
        setActive(0)
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        backOff(error)
        setResult({
          term: debounced, market, items: [], total: 0,
          error: error instanceof ApiError ? error.message : 'Stock search is temporarily unavailable.',
        })
      })
    return () => controller.abort()
  }, [debounced, market, term, open, current, waiting, backOff])

  useEffect(() => {
    function onDocumentClick(event: MouseEvent) {
      if (box.current && !box.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocumentClick)
    return () => document.removeEventListener('mousedown', onDocumentClick)
  }, [])

  function choose({ id, symbol, exchange }: RecentStock) {
    const previous = readRecent(recentKey) ?? recent
    const nextRecent = [{ id, symbol, exchange }, ...previous.filter(item => item.id !== id)].slice(0, recentLimit)
    setRecent(nextRecent)
    try {
      localStorage.setItem(recentKey, JSON.stringify(nextRecent))
    } catch {
      // Search can continue without storage.
    }
    setOpen(false)
    setQuery('')
    setResult(null)
    navigate(`/research/${id}`)
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Escape') {
      setOpen(false)
      return
    }
    if (items.length === 0) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const down = event.key === 'ArrowDown'
      const next = down
        ? Math.min((expanded ? active : -1) + 1, items.length - 1)
        : Math.max((expanded ? active : items.length) - 1, 0)
      setOpen(true)
      setActive(next)
      document.getElementById(`${resultsId}-${next}`)?.scrollIntoView({ block: 'nearest' })
    } else if (event.key === 'Enter' && expanded) {
      event.preventDefault()
      choose(items[active])
    }
  }

  function updateQuery(value: string) {
    if (value.trim() !== term) setResult(null)
    setQuery(value)
    setOpen(true)
  }

  return (
    <div className={large ? 'grid items-start gap-5 md:grid-cols-[minmax(0,1fr)_minmax(16rem,0.6fr)] md:gap-7' : 'w-full max-w-md'}>
      <div className="min-w-0">
        {intro && <div className="mb-3">{intro}</div>}
        {large && (
          <div role="group" aria-label="Search market" className="mb-2 flex flex-wrap items-center gap-1.5">
            {([
              [undefined, 'All markets'],
              ['US', 'US'],
              ['IN', 'India'],
            ] as const).map(([value, label]) => (
              <button key={label} type="button" aria-pressed={market === value} onClick={() => {
                if (market !== value) setResult(null)
                setMarket(value)
                if (query.trim()) input.current?.focus()
              }} className="min-h-11 min-w-11 rounded-md px-3 text-xs font-semibold text-muted hover:bg-paper aria-pressed:bg-accent-soft aria-pressed:text-accent">
                {label}
              </button>
            ))}
          </div>
        )}
        <div ref={box} className="relative" onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
        }}>
          <label htmlFor={inputId} className="sr-only">
            Search stocks
          </label>

          <svg
            viewBox="0 0 20 20"
            aria-hidden="true"
            className={`pointer-events-none absolute top-1/2 -translate-y-1/2 text-faint ${
              large ? 'left-3.5 size-[18px]' : 'left-3 size-4'
            }`}
          >
            <circle cx="9" cy="9" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <path
              d="m13.2 13.2 3.3 3.3"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </svg>

          <input
            id={inputId}
            ref={input}
            type="text"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={expanded}
            aria-controls={expanded ? resultsId : undefined}
            aria-activedescendant={expanded ? `${resultsId}-${active}` : undefined}
            aria-busy={loading}
            value={query}
            autoComplete="off"
            spellCheck={false}
            enterKeyHint="search"
            maxLength={64}
            placeholder={large ? 'Ticker or company name' : 'Search another stock'}
            onChange={(event) => updateQuery(event.target.value)}
            onFocus={() => setOpen(true)}
            onKeyDown={onKeyDown}
            className={`field ${large ? 'min-h-13 py-3 pl-11 sm:text-base' : 'py-2.5 pl-9'} ${query ? 'pr-20' : 'pr-3'}`}
          />

          {loading && (
            <span
              aria-hidden="true"
              className="absolute top-1/2 right-16 size-2.5 -translate-y-1/2 animate-pulse rounded-full bg-accent motion-reduce:animate-none"
            />
          )}

          {query && <button type="button" onClick={() => { updateQuery(''); input.current?.focus() }}
            aria-label="Clear search" className="absolute inset-y-1 right-1 rounded-sm px-2.5 text-xs font-semibold text-accent hover:bg-accent-soft">
            Clear
          </button>}

          {open && term && (
            <div className="absolute z-30 mt-2 w-full overflow-hidden rounded-lg border border-rule bg-panel shadow-lg">
              <div role="status" className="px-3.5 py-2.5 text-xs leading-relaxed text-muted">
                {searchFeedback(current, seconds)}
                {!waiting && (current?.error || current?.provider_unavailable) && (
                  <button type="button" className="text-link ml-2" onMouseDown={event => event.preventDefault()}
                    onClick={() => { setResult(null); input.current?.focus() }}>
                    Retry search
                  </button>
                )}
              </div>
              {expanded && <ul id={resultsId} role="listbox" aria-label="Matching stocks"
                className="max-h-[min(40dvh,20rem)] divide-y divide-rule overflow-y-auto overscroll-contain border-t border-rule">
              {items.map((item, index) => (
                <li key={item.id} id={`${resultsId}-${index}`} role="option" aria-selected={index === active}
                  onMouseEnter={() => setActive(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(item)}
                  className={`flex min-h-12 cursor-pointer items-center justify-between gap-3 px-3.5 py-2 text-sm ${
                    index === active ? 'bg-accent-soft' : 'bg-panel'
                  }`}>
                  <span className="min-w-0 wrap-anywhere">
                    <span className="tnum font-semibold text-ink">{item.symbol}</span>{' '}
                    <span className="ml-1 text-xs text-muted">{item.name}</span>
                  </span>
                  <span className="tnum shrink-0 text-right text-xs text-muted">
                    {item.exchange}<span className="block">{item.currency}</span>
                  </span>
                </li>
              ))}
              </ul>}
            </div>
          )}
        </div>
      </div>

      {large && (
        <div className="min-w-0 rounded-lg bg-paper px-4 py-3.5 sm:px-5">
          <h2 className="mb-1 text-sm font-semibold text-ink">Find a listing</h2>
          <p className="mb-2 text-xs text-muted">Try a company name or add an exchange suffix to an Indian ticker.</p>
          <ul className="divide-y divide-rule border-y border-rule">
            {searchTips.map(([example, label]) => (
              <li key={example}>
                <button type="button" onClick={() => {
                  setMarket(undefined)
                  updateQuery(example)
                  input.current?.focus()
                }} className="flex min-h-11 w-full items-center justify-between gap-2 rounded-sm text-left hover:bg-accent-soft">
                  <span className="text-xs text-muted">{label}</span>
                  <span className="text-link text-sm">{example}</span>
                </button>
              </li>
            ))}
          </ul>
          {recent.length > 0 && <div className="mt-4 flex flex-wrap items-center gap-2">
            <h2 className="basis-full text-sm font-semibold text-ink">Recent searches</h2>
            {recent.map(item => (
              <button key={item.id} type="button" onClick={() => choose(item)}
                className="btn-quiet tnum min-h-10 disabled:opacity-60">
                {item.symbol} <span className="ml-1 text-muted">{item.exchange}</span>
              </button>
            ))}
          </div>}
        </div>
      )}
    </div>
  )
}
