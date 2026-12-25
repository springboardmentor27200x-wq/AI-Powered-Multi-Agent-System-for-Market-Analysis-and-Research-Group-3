import { useEffect, useId, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiFetch } from '../lib/api'
import type { ReportList } from '../lib/types'

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function Reports() {
  const [reports, setReports] = useState<ReportList | null>(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')
  const filterId = useId()
  const [loadingMore, setLoadingMore] = useState(false)

  async function loadOlder() {
    if (!reports?.next_before_id || loadingMore) return
    setLoadingMore(true)
    setError('')
    try {
      const older = await apiFetch<ReportList>(`/api/reports?before_id=${reports.next_before_id}`)
      setReports({ ...older, items: [...reports.items, ...older.items] })
    } catch {
      setError('Could not load older reports. Try again.')
    } finally {
      setLoadingMore(false)
    }
  }

  useEffect(() => {
    let active = true
    apiFetch<ReportList>('/api/reports')
      .then(data => {
        if (active) setReports(data)
      })
      .catch((caught: unknown) => {
        if (!active) return
        setError(caught instanceof ApiError ? caught.message : 'Could not load saved reports.')
      })
    return () => {
      active = false
    }
  }, [])

  const filteredItems = useMemo(() => {
    if (!reports) return []
    const q = filter.trim().toLowerCase()
    if (!q) return reports.items
    return reports.items.filter(item =>
      item.ticker.toLowerCase().includes(q)
      || item.company.toLowerCase().includes(q)
      || (item.summary?.toLowerCase().includes(q) ?? false),
    )
  }, [filter, reports])

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-rule pb-5">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-serif text-4xl leading-tight tracking-tight text-ink">Saved reports</h1>
            {reports && reports.items.length > 0 && (
              <span className="tnum rounded-md border border-rule bg-panel px-2.5 py-0.5 text-xs font-medium text-muted">
                {reports.items.length} {reports.items.length === 1 ? 'report' : 'reports'}{reports.next_before_id ? ' loaded' : ''}
              </span>
            )}
          </div>
        </div>
        {(Boolean(error) || (reports && reports.items.length > 0)) && <Link to="/research" className="btn-quiet min-h-11">New research</Link>}
      </header>

      {error && <p role="alert" className="form-error">{error}</p>}

      {!reports && !error && (
        <div role="status" className="space-y-3" aria-busy="true">
          <p className="sr-only">Loading saved reports…</p>
          {[0, 1, 2].map(card => (
            <div key={card} className="panel space-y-2.5 p-4">
              <div className="flex items-center justify-between gap-4">
                <div className="h-5 w-48 animate-pulse rounded bg-rule motion-reduce:animate-none" />
                <div className="h-3 w-28 animate-pulse rounded bg-rule/70 motion-reduce:animate-none" />
              </div>
              <div className="h-3 w-36 animate-pulse rounded bg-rule/70 motion-reduce:animate-none" />
              <div className="h-4 w-5/6 animate-pulse rounded bg-rule/60 motion-reduce:animate-none" />
            </div>
          ))}
        </div>
      )}

      {reports && reports.items.length === 0 && (
        <section className="panel p-6">
          <h2 className="font-serif text-xl">No saved reports yet</h2>
          <p className="mt-2 text-sm text-muted">Open a stock and choose <strong className="font-semibold text-ink">Save report</strong> to create your first report.</p>
          <Link to="/research" className="btn-primary mt-4">Search a stock</Link>
        </section>
      )}

      {reports && reports.items.length > 3 && (
        <div className="flex max-w-lg items-center gap-2">
          <label htmlFor={filterId} className="sr-only">Filter saved reports</label>
          <input
            id={filterId}
            type="search"
            value={filter}
            onChange={event => setFilter(event.target.value)}
            placeholder="Filter by ticker, company, or summary…"
            className="field px-3 py-2"
          />
          {filter && (
            <button type="button" onClick={() => setFilter('')} className="btn-quiet min-h-11 shrink-0">
              Clear
            </button>
          )}
        </div>
      )}

      {reports && reports.items.length > 0 && filteredItems.length === 0 && (
        <p className="panel p-5 text-sm text-muted">
          No loaded reports match “{filter.trim()}”.
        </p>
      )}

      {reports && filteredItems.length > 0 && (
        <ul className="panel divide-y divide-rule">
          {filteredItems.map(item => (
            <li key={item.report_id}>
              <Link
                to={`/reports/${item.report_id}`}
                className="group block px-4 py-4 transition-colors hover:bg-accent-soft/45 focus-visible:outline-offset-[-2px] sm:px-6 sm:py-5"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="font-serif text-xl text-ink group-hover:text-accent">{item.ticker} · {item.company}</h2>
                  <time className="text-xs text-muted" dateTime={item.created_at}>
                    {dateTime.format(new Date(item.created_at))}
                  </time>
                </div>
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted">
                  <span className="tnum rounded bg-paper px-2 py-0.5 font-medium text-ink group-hover:bg-panel">
                    {item.period} window
                  </span>
                  <span>Report #{item.report_id}</span>
                </div>
                {item.summary && (
                  <p className="mt-2 line-clamp-2 max-w-prose wrap-anywhere text-sm leading-relaxed text-muted">{item.summary}</p>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {reports?.next_before_id && (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className="btn-quiet min-h-11" disabled={loadingMore}
            onClick={() => void loadOlder()}>
            {loadingMore ? 'Loading…' : 'Load older reports'}
          </button>
          <p className="text-xs text-muted">The filter applies to loaded reports.</p>
        </div>
      )}
    </div>
  )
}
