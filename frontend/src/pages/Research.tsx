import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { BeforeYouInvestModal } from '../components/BeforeYouInvestModal'
import { QualityPanel } from '../components/QualityPanel'
import { ResearchBrief } from '../components/ResearchBrief'
import { RunSavedReport } from '../components/RunSavedReport'
import { SearchBox } from '../components/SearchBox'
import { WatchlistButton, WatchlistPanel } from '../components/WatchlistPanel'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError, apiFetch } from '../lib/api'
import { PERIODS } from '../lib/types'
import type { InstrumentDetail, Period, PriceSeries } from '../lib/types'

const PriceChart = lazy(() => import('../components/PriceChart').then(module => ({ default: module.PriceChart })))

const PRICE = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const VOLUME = new Intl.NumberFormat(undefined, {
  notation: 'compact',
  maximumFractionDigits: 1,
})

function formatDay(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

export function Research() {
  const { instrumentId } = useParams<{ instrumentId?: string }>()
  return <ResearchWorkspace key={instrumentId} instrumentId={instrumentId} />
}

function ResearchWorkspace({ instrumentId }: { instrumentId?: string }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [request, setRequest] = useState<{ period: Period; refresh: boolean }>({
    period: user?.default_period ?? '2Y', refresh: false,
  })
  const { period } = request
  const { waiting, seconds, backOff } = useRetryAfter()
  const [composerOpen, setComposerOpen] = useState<boolean | null>(null)
  const priceDetails = useRef<HTMLDetailsElement>(null)
  const [instrument, setInstrument] = useState<InstrumentDetail | null>(null)
  const [loaded, setLoaded] = useState<{ request: typeof request; series: PriceSeries } | null>(null)
  const [failure, setFailure] = useState<{ request: typeof request; code: string; message: string } | null>(null)

  const error = failure?.request === request ? failure : null
  const loading = Boolean(instrumentId) && !error && loaded?.request !== request
  const series = error ? null : loaded?.series ?? null
  const refreshingSeries = loading && Boolean(series)
  const stalePrices = series?.quality.findings.some(finding => finding.code === 'stale_data')

  useEffect(() => {
    if (!instrumentId) return
    const controller = new AbortController()
    const { signal } = controller

    async function load() {
      try {
        if (!instrument) {
          const detail = await apiFetch<InstrumentDetail>(`/api/instruments/${instrumentId}`, { signal })
          if (!signal.aborted) setInstrument(detail)
          return
        }
        const params = new URLSearchParams({ period: request.period, refresh: String(request.refresh) })
        const prices = await apiFetch<PriceSeries>(`/api/instruments/${instrumentId}/prices?${params}`, { signal })
        if (!signal.aborted) setLoaded({ request, series: prices })
      } catch (caught) {
        if (signal.aborted) return
        backOff(caught)
        if (caught instanceof ApiError) {
          setFailure({ request, code: caught.code, message: caught.message })
        } else {
          setFailure({ request, code: 'network_error', message: 'Cannot reach the API.' })
        }
      }
    }

    void load()
    return () => controller.abort()
  }, [instrumentId, instrument, request, backOff])

  function refreshPrices() {
    if (!loading && !waiting) setRequest({ period, refresh: true })
  }

  const openReport = useCallback((reportId: number) => {
    navigate(`/reports/${reportId}`)
  }, [navigate])

  const quote = useMemo(() => {
    if (!series || series.bars.length === 0) return null
    const bars = series.bars
    const first = bars[0]
    const last = bars[bars.length - 1]
    const previous = bars.length > 1 ? bars[bars.length - 2] : null
    const change = previous && previous.close > 0 ? last.close - previous.close : null
    const pct = change !== null && previous ? (change / previous.close) * 100 : null
    const totalReturnChange = bars.length >= 2 && first.close > 0 ? last.close - first.close : null
    const totalReturnPct = totalReturnChange !== null && first.close > 0
      ? (totalReturnChange / first.close) * 100
      : null
    const high = Math.max(...bars.map((bar) => bar.high))
    const low = Math.min(...bars.map((bar) => bar.low))
    const rangePositionPct = high > low
      ? Math.min(100, Math.max(0, ((last.close - low) / (high - low)) * 100))
      : null
    const rangeLabel = rangePositionPct === null
      ? 'Flat range'
      : rangePositionPct >= 80
        ? 'Near period high'
        : rangePositionPct <= 20
          ? 'Near period low'
          : 'Mid-range'
    const avgVolume = bars.reduce((sum, bar) => sum + bar.volume, 0) / bars.length
    return {
      last,
      change,
      pct,
      totalReturnChange,
      totalReturnPct,
      high,
      low,
      rangePositionPct,
      rangeLabel,
      avgVolume,
    }
  }, [series])

  if (!instrumentId) {
    return (
      <div className="mx-auto max-w-5xl space-y-5">
        <section className="panel px-5 py-6 sm:px-7 sm:py-8" aria-labelledby="search-heading">
          <SearchBox size="lg"
            intro={<>
              <h1 id="search-heading" className="font-serif text-4xl leading-tight tracking-tight sm:text-5xl">Research a stock</h1>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-muted">
                Search by company or ticker across Nasdaq, NYSE, NSE and BSE.
              </p>
            </>}
          />
        </section>
        <WatchlistPanel />
        <BeforeYouInvestModal />
      </div>
    )
  }

  const periodControl = (
    <div role="group" aria-label="Research period" className="flex gap-0.5 rounded-md bg-paper p-0.5 text-xs">
      {PERIODS.map(option => (
        <button key={option} type="button" aria-pressed={period === option} disabled={waiting}
          onClick={() => { if (period !== option) setRequest({ period: option, refresh: false }) }}
          className="tnum min-h-9 min-w-9 rounded px-2.5 font-semibold text-muted hover:text-ink aria-pressed:bg-accent-soft aria-pressed:text-accent">
          {option}
        </button>
      ))}
    </div>
  )

  return (
    <div className="space-y-4 sm:space-y-5">
      <SearchBox />
      {instrument && (
        <section aria-label="Stock overview" className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-baseline gap-x-2">
              <h1 className="font-serif text-4xl leading-tight tracking-tight wrap-anywhere">{instrument.symbol}</h1>
              <span className="rounded border border-rule bg-panel px-1.5 py-0.5 text-xs font-medium text-muted">{instrument.exchange}</span>
            </div>
            <p className="mt-1 wrap-anywhere text-sm text-muted">
              {instrument.name}{instrument.sector && ` · ${instrument.sector}`}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:pt-1">
            <a href="#research-brief" className="text-link inline-flex min-h-11 items-center px-2 text-sm">Go to analysis</a>
            <WatchlistButton key={instrument.id} instrumentId={instrument.id} symbol={instrument.symbol} />
          </div>
          {quote && (
            <div className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 text-xs text-muted">
              <span className="tnum text-2xl font-semibold leading-none text-ink">{PRICE.format(quote.last.close)} <small className="text-xs font-medium text-muted">{instrument.currency}</small></span>
              {quote.change !== null && quote.pct !== null && (
                <span title="Change from previous close" className={`tnum font-semibold ${quote.change >= 0 ? 'text-gain' : 'text-loss'}`}>
                  {quote.change >= 0 ? '+' : ''}{PRICE.format(quote.change)}
                  {' '}({quote.change >= 0 ? '+' : ''}{quote.pct.toFixed(2)}%)
                  <span className="sr-only"> from previous close</span>
                </span>
              )}
              <span>Close on <time dateTime={quote.last.date}>{formatDay(quote.last.date)}</time></span>
              {series && (
                <span>
                  {series.source} · {series.cached && 'Cached · '}Retrieved{' '}
                  {series.captured_at
                    ? <time dateTime={series.captured_at}>{new Date(series.captured_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</time>
                    : 'at an unknown time'}
                </span>
              )}
              <button type="button" className="text-link min-h-10 disabled:opacity-60" onClick={refreshPrices} disabled={loading || waiting}>
                {waiting ? `Retry in ${seconds}s` : 'Refresh prices'}
              </button>
              {series?.quality.status !== 'ok' && (
                <a href="#price-details" className="font-semibold text-warn underline underline-offset-2"
                  onClick={() => { if (priceDetails.current) priceDetails.current.open = true }}>
                  {stalePrices ? 'Price data stale' : 'Data flagged'}
                </a>
              )}
            </div>
          )}
        </section>
      )}

      {series ? (
        <Suspense fallback={
          <section className="panel space-y-3 p-4" aria-label="Price history">
            <h2 className="font-serif text-2xl leading-tight text-ink">Price history</h2>
            <p role="status" className="text-sm text-muted">Loading price chart…</p>
          </section>
        }>
          <PriceChart bars={series.bars} currency={series.instrument.currency} periodControl={periodControl}>
            {refreshingSeries && <p role="status" className="mt-2 text-xs text-muted">Updating {period} prices…</p>}
            <details ref={priceDetails} id="price-details" className="mt-3 scroll-mt-4 border-t border-rule lg:scroll-mt-20">
              <summary className="min-h-10 cursor-pointer py-2.5 text-sm font-semibold text-ink">Price details and data quality</summary>
              <div className="space-y-3 py-2">
                {quote && (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 xl:grid-cols-6">
                    <div>
                      <dt className="text-xs text-muted">Window high</dt>
                      <dd className="tnum mt-0.5 text-sm font-semibold">{PRICE.format(quote.high)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted">Window low</dt>
                      <dd className="tnum mt-0.5 text-sm font-semibold">{PRICE.format(quote.low)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted">Period return ({series.period})</dt>
                      <dd
                        className={`tnum mt-0.5 text-sm font-semibold ${
                          quote.totalReturnPct === null
                            ? 'text-ink'
                            : quote.totalReturnPct >= 0
                              ? 'text-gain'
                              : 'text-loss'
                        }`}
                      >
                        {quote.totalReturnPct === null
                          ? '—'
                          : `${quote.totalReturnPct >= 0 ? '+' : ''}${quote.totalReturnPct.toFixed(2)}%`}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted">Position in range</dt>
                      <dd className="mt-0.5">
                        <span className="tnum text-sm font-semibold text-ink">
                          {quote.rangePositionPct === null
                            ? quote.rangeLabel
                            : `${Math.round(quote.rangePositionPct)}% (${quote.rangeLabel})`}
                        </span>
                        {quote.rangePositionPct !== null && (
                          <div
                            aria-hidden="true"
                            className="relative mt-2 h-1.5 w-full rounded-full bg-rule/70"
                          >
                            <div
                              className="h-full rounded-full bg-accent/70"
                              style={{ width: `${quote.rangePositionPct}%` }}
                            />
                            <span
                              className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-panel bg-accent shadow-xs"
                              style={{ left: `clamp(5px, ${quote.rangePositionPct}%, calc(100% - 5px))` }}
                            />
                          </div>
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted">Average volume</dt>
                      <dd className="tnum mt-0.5 text-sm font-semibold">{VOLUME.format(quote.avgVolume)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted">Sessions</dt>
                      <dd className="tnum mt-0.5 text-sm font-semibold">{series.bars.length}</dd>
                    </div>
                  </dl>
                )}
                <p className="text-xs leading-relaxed text-muted">
                  The price chart uses raw closes. Technical indicators use adjusted closes.
                  {series.cached && ' These prices were retrieved earlier and served from the cache.'}
                </p>
                <QualityPanel quality={series.quality} />
              </div>
            </details>
          </PriceChart>
        </Suspense>
      ) : (loading || error) && (
        <section className="panel space-y-3 p-4" aria-label="Price history">
          <header className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-serif text-2xl leading-tight text-ink">Price history</h2>
            {instrument && periodControl}
          </header>
          {loading && <p role="status" className="text-sm text-muted">Fetching and validating prices…</p>}
          {error && (
            <div role="alert" className="form-error">
              <p className="font-medium">{error.message}</p>
              {error.code === 'provider_unavailable' && (
                <p className="mt-1">The price feed is unavailable. You can still check financials and news below.</p>
              )}
              {error.code === 'instrument_not_found' ? (
                <p className="mt-1">Search for another stock to continue.</p>
              ) : (
                <button type="button" onClick={refreshPrices} disabled={waiting} className="btn-quiet mt-3">
                  {waiting ? `Retry in ${seconds}s` : 'Retry price data'}
                </button>
              )}
            </div>
          )}
        </section>
      )}

      {instrument && (
        <ResearchBrief key={instrument.id} instrument={instrument} period={period} series={series}
          saveAction={
            <button type="button" aria-expanded={Boolean(composerOpen)} aria-controls="save-research-report"
              onClick={() => setComposerOpen(!composerOpen)}
              className="btn-quiet min-h-11 text-sm">
              Save report
            </button>
          }>
          <div id="save-research-report" hidden={!composerOpen}>
            {composerOpen !== null && <RunSavedReport instrumentId={instrument.id} period={period} onCreated={openReport} />}
          </div>
        </ResearchBrief>
      )}
      <BeforeYouInvestModal />
    </div>
  )
}
