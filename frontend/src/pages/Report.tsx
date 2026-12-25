import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BeforeYouInvestModal } from '../components/BeforeYouInvestModal'
import { ExplainedMetrics, SectorPeerComparison } from '../components/ResearchBrief'
import type { ExplainedMetricRow } from '../components/ResearchBrief'
import { SourceLink } from '../components/SourceLink'
import { ApiError, apiFetch } from '../lib/api'
import { downloadMarkdown } from '../lib/reportMarkdown'
import {
  evaluateDrawdownBadge,
  evaluateFundamentalBadge,
  evaluateTechnicalBadge,
  evaluateVolatilityBadge,
  formatDrawdownExample,
  formatMetricValue,
  formatVolatilityExample,
  FUNDAMENTAL_METRICS,
  RISK_DEFINITIONS,
  TECHNICAL_DEFINITIONS,
} from '../lib/investingMetrics'
import type { SavedReport } from '../lib/types'

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const shortDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' })
const statusStyles: Record<'success' | 'partial' | 'unavailable', string> = {
  success: 'bg-gain-soft text-gain',
  partial: 'bg-warn-soft text-warn',
  unavailable: 'bg-loss-soft text-loss',
}

export function Report() {
  const { reportId } = useParams<{ reportId?: string }>()
  const [loadedReport, setLoadedReport] = useState<{ id: string; data: SavedReport } | null>(null)
  const [loadError, setLoadError] = useState<{ id: string; message: string } | null>(null)

  const report = reportId && loadedReport?.id === reportId ? loadedReport.data : null
  const error = reportId && loadError?.id === reportId ? loadError.message : ''

  useEffect(() => {
    if (!reportId) return
    let active = true
    apiFetch<SavedReport>(`/api/reports/${reportId}`)
      .then(data => {
        if (!active) return
        setLoadedReport({ id: reportId, data })
        setLoadError(null)
      })
      .catch((caught: unknown) => {
        if (!active) return
        setLoadError({
          id: reportId,
          message: caught instanceof ApiError ? caught.message : 'Could not load the saved report.',
        })
      })
    return () => {
      active = false
    }
  }, [reportId])

  if (!reportId || error) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Link to="/reports" className="text-sm font-semibold text-accent hover:underline">← Saved reports</Link>
        <p role="alert" className="form-error">{error || 'Report not found.'}</p>
      </div>
    )
  }

  if (!report) {
    return (
      <div role="status" className="mx-auto max-w-6xl space-y-5" aria-busy="true">
        <p className="sr-only">Loading saved report…</p>
        <div className="h-4 w-32 animate-pulse rounded bg-rule motion-reduce:animate-none" />
        <div className="panel overflow-hidden">
          <div className="space-y-3 bg-accent-soft/50 px-5 py-5">
            <div className="h-3 w-28 animate-pulse rounded bg-rule motion-reduce:animate-none" />
            <div className="h-8 w-72 animate-pulse rounded bg-rule motion-reduce:animate-none" />
            <div className="h-3 w-64 animate-pulse rounded bg-rule/80 motion-reduce:animate-none" />
          </div>
          <div className="grid gap-6 border-t border-rule p-5 lg:grid-cols-2">
            <div className="space-y-3">
              <div className="h-20 animate-pulse rounded-lg bg-paper motion-reduce:animate-none" />
              <div className="h-20 animate-pulse rounded-lg bg-paper motion-reduce:animate-none" />
            </div>
            <div className="space-y-3">
              <div className="h-32 animate-pulse rounded-lg bg-paper motion-reduce:animate-none" />
              <div className="h-32 animate-pulse rounded-lg bg-paper motion-reduce:animate-none" />
            </div>
          </div>
        </div>
      </div>
    )
  }

  const content = report.content
  const evidence = Object.entries(content.evidence)
    .sort(([left], [right]) => Number(left) - Number(right))

  const isDeterministic =
    content.synthesis_mode === 'deterministic' || content.model === 'deterministic-fallback'
  const skippedSections = content.skipped_sections ?? []
  const metrics = content.metrics ?? null
  const fallbackCurrency =
    metrics?.risk?.currency ??
    metrics?.fundamentals?.currency ??
    content.overview?.currency ??
    'USD'

  const fundamentalRows: ExplainedMetricRow[] = metrics?.fundamentals
    ? FUNDAMENTAL_METRICS.flatMap(({ key, label, format, definition }) => {
        const value = metrics.fundamentals?.ratios[key]
        if (value === undefined) return []
        return [{
          key,
          label,
          formattedValue: formatMetricValue(value, format),
          definition,
          badge: evaluateFundamentalBadge(key, value),
        }]
      })
    : []

  const technicalRows: ExplainedMetricRow[] = metrics?.technical
    ? [
        ...(metrics.technical.sma !== null ? [{
          key: 'sma',
          label: TECHNICAL_DEFINITIONS.sma.label,
          formattedValue: formatMetricValue(metrics.technical.sma, 'number'),
          definition: TECHNICAL_DEFINITIONS.sma.definition,
          badge: evaluateTechnicalBadge('sma', metrics.technical.sma, metrics.technical.latest_close),
        }] : []),
        ...(metrics.technical.ema !== null ? [{
          key: 'ema',
          label: TECHNICAL_DEFINITIONS.ema.label,
          formattedValue: formatMetricValue(metrics.technical.ema, 'number'),
          definition: TECHNICAL_DEFINITIONS.ema.definition,
          badge: evaluateTechnicalBadge('ema', metrics.technical.ema, metrics.technical.latest_close),
        }] : []),
        ...(metrics.technical.rsi !== null ? [{
          key: 'rsi',
          label: TECHNICAL_DEFINITIONS.rsi.label,
          formattedValue: formatMetricValue(metrics.technical.rsi, 'number'),
          definition: TECHNICAL_DEFINITIONS.rsi.definition,
          badge: evaluateTechnicalBadge('rsi', metrics.technical.rsi),
        }] : []),
        ...(metrics.technical.macd !== null ? [{
          key: 'macd',
          label: TECHNICAL_DEFINITIONS.macd.label,
          formattedValue: formatMetricValue(metrics.technical.macd, 'number'),
          definition: TECHNICAL_DEFINITIONS.macd.definition,
          badge: evaluateTechnicalBadge('macd', metrics.technical.macd),
        }] : []),
        ...(metrics.technical.annualized_volatility !== null ? [{
          key: 'annualized_volatility',
          label: TECHNICAL_DEFINITIONS.annualized_volatility.label,
          formattedValue: formatMetricValue(metrics.technical.annualized_volatility, 'percent'),
          definition: TECHNICAL_DEFINITIONS.annualized_volatility.definition,
          badge: evaluateTechnicalBadge('annualized_volatility', metrics.technical.annualized_volatility),
        }] : []),
      ]
    : []

  const riskRows: ExplainedMetricRow[] = metrics?.risk
    ? [
        ...(metrics.risk.annualized_volatility !== null ? [{
          key: 'annualized_volatility',
          label: RISK_DEFINITIONS.annualized_volatility.label,
          formattedValue: formatMetricValue(metrics.risk.annualized_volatility, 'percent'),
          definition: RISK_DEFINITIONS.annualized_volatility.definition,
          badge: evaluateVolatilityBadge(metrics.risk.annualized_volatility),
          example: formatVolatilityExample(metrics.risk.annualized_volatility, fallbackCurrency),
        }] : []),
        ...(metrics.risk.maximum_drawdown !== null ? [{
          key: 'maximum_drawdown',
          label: RISK_DEFINITIONS.maximum_drawdown.label,
          formattedValue: formatMetricValue(metrics.risk.maximum_drawdown, 'percent'),
          definition: RISK_DEFINITIONS.maximum_drawdown.definition,
          badge: evaluateDrawdownBadge(metrics.risk.maximum_drawdown),
          example: formatDrawdownExample(metrics.risk.maximum_drawdown, fallbackCurrency),
        }] : []),
      ]
    : []

  const hasAnyMetricCard = Boolean(
    metrics &&
      (fundamentalRows.length > 0 ||
        technicalRows.length > 0 ||
        riskRows.length > 0 ||
        metrics.news),
  )

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <Link to="/reports" className="text-sm font-semibold text-accent hover:underline">← Saved reports</Link>
        <div className="flex flex-wrap items-center gap-2">
          {content.overview?.id && (
            <Link to={`/research/${content.overview.id}`} className="btn-quiet min-h-9">
              Open {content.ticker} research
            </Link>
          )}
          <button
            type="button"
            onClick={() => downloadMarkdown(report)}
            className="btn-quiet min-h-9"
          >
            Download Markdown
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="btn-quiet min-h-9"
          >
            Print / Save PDF
          </button>
        </div>
      </div>

      <section className="panel overflow-hidden">
        <header className="bg-accent-soft/70 px-5 py-6 sm:px-7">
          <h1 className="font-serif text-3xl leading-tight tracking-tight sm:text-4xl">{content.ticker} · {content.company}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
            <span className="font-semibold text-accent">{content.period} window</span>
            {content.overview && <span>{[content.overview.exchange, content.overview.currency, content.overview.sector].filter(Boolean).join(' · ')}</span>}
            <span className="wrap-anywhere">{isDeterministic ? 'Rule-based summary' : content.model}</span>
            <time dateTime={report.created_at}>Saved {dateTime.format(new Date(report.created_at))}</time>
          </div>
          <p className="mt-2 text-xs text-muted">Saved reports reflect the data available when generated. Open research for updated prices.</p>
          {content.question && <p className="mt-3 max-w-prose wrap-anywhere text-sm">{content.question}</p>}
        </header>

        {skippedSections.length > 0 && (
          <div
            role="note"
            className="border-t border-rule bg-paper px-5 py-3 text-sm leading-relaxed text-ink"
          >
            <span className="font-semibold">Focused report scope:</span>{' '}
            {content.scope_note ??
              `Skipped sections: ${skippedSections.join(', ')}. Leave the question blank when creating a report to run all four analyses.`}
          </div>
        )}

        <div className="grid gap-6 border-t border-rule p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <div className="space-y-6">
            <section aria-labelledby="interpretations-heading">
              <h2 id="interpretations-heading" className="font-serif text-xl">{isDeterministic ? 'Research summary' : 'AI interpretations'}</h2>
              {isDeterministic && <p className="mt-1 text-xs text-muted">Generated from the cited evidence without AI.</p>}
              <ol className="mt-3 space-y-3">
                {content.interpretations.map((interpretation, index) => (
                  <li key={`${index}-${interpretation.text}`} className="rounded-lg border border-rule bg-paper p-3">
                    <p className="text-sm leading-relaxed">{interpretation.text}</p>
                    <p className="mt-2 text-xs text-muted">
                      Evidence:{' '}
                      {interpretation.evidence_ids.map(id => (
                        <a key={id} href={`#evidence-${id}`} aria-label={`Jump to evidence ${id}`} className="mr-2 inline-block py-1 font-semibold text-accent hover:underline">
                          [{id}]
                        </a>
                      ))}
                    </p>
                  </li>
                ))}
              </ol>
            </section>

            <section aria-labelledby="quality-heading">
              <h2 id="quality-heading" className="font-serif text-xl">Section quality</h2>
              <dl className="mt-3 space-y-2">
                {Object.entries(content.quality).map(([agent, status]) => (
                  <div key={agent} className="flex items-center justify-between gap-3 border-b border-rule/60 pb-2 text-sm">
                    <dt className="capitalize text-muted">{agent}</dt>
                    <dd><span className={`rounded px-2 py-0.5 text-xs ${statusStyles[status]}`}>{status}</span></dd>
                  </div>
                ))}
              </dl>
              {Object.entries(content.limitations)
                .filter(([, messages]) => messages.length > 0)
                .map(([agent, messages]) => (
                  <div key={agent} className="mt-4">
                    <h3 className="text-sm font-semibold capitalize">{agent} limitations</h3>
                    <ul className="mt-1 list-disc space-y-1 pl-5 text-xs leading-relaxed text-muted">
                      {messages.map(message => <li key={message}>{message}</li>)}
                    </ul>
                  </div>
                ))}
            </section>
          </div>

          <section aria-labelledby="verified-metrics-heading" className="space-y-4">
            <div>
              <h2 id="verified-metrics-heading" className="font-serif text-xl">Calculated metrics</h2>
              <p className="mt-0.5 text-xs text-muted">
                Each metric shows how to read the result for this company.
              </p>
            </div>

            {!hasAnyMetricCard && (
              <p className="rounded-lg border border-rule bg-paper p-4 text-xs leading-relaxed text-muted">
                Structured metric cards are unavailable for this report. Review the cited evidence and sources below.
              </p>
            )}

            {metrics?.fundamentals && fundamentalRows.length > 0 && (
              <article className="rounded-lg border border-rule bg-panel p-4">
                <header className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-serif text-lg font-medium text-ink">Fundamentals</h3>
                  {metrics.fundamentals.fiscal_year_end && (
                    <span className="text-xs text-muted">
                      FY ended {shortDate.format(new Date(metrics.fundamentals.fiscal_year_end))}
                    </span>
                  )}
                </header>
                <ExplainedMetrics rows={fundamentalRows} />
              </article>
            )}

            {metrics?.technical && technicalRows.length > 0 && (
              <article className="rounded-lg border border-rule bg-panel p-4">
                <header className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-serif text-lg font-medium text-ink">Technical</h3>
                  <span className="text-xs text-muted">
                    {metrics.technical.trend && `${metrics.technical.trend} trend`}
                    {metrics.technical.trend && metrics.technical.as_of && ' · '}
                    {metrics.technical.as_of && shortDate.format(new Date(metrics.technical.as_of))}
                  </span>
                </header>
                <ExplainedMetrics rows={technicalRows} />
              </article>
            )}

            {metrics?.risk && riskRows.length > 0 && (
              <article className="rounded-lg border border-rule bg-panel p-4">
                <header className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-serif text-lg font-medium text-ink">Risk</h3>
                  <span className="text-xs text-muted">Currency: {fallbackCurrency}</span>
                </header>
                <ExplainedMetrics rows={riskRows} />
              </article>
            )}

            {metrics?.news && (
              <article className="rounded-lg border border-rule bg-panel p-4">
                <header className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-serif text-lg font-medium text-ink">News</h3>
                  <span className="tnum text-xs font-medium text-muted">
                    {metrics.news.total} {metrics.news.total === 1 ? 'headline' : 'headlines'}
                  </span>
                </header>
                <p className="mb-3 text-xs leading-relaxed text-muted">
                  Counts of dated headlines classified by headline wording during the report window.
                </p>
                <dl className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded-md bg-gain-soft p-2.5 text-gain">
                    <dt className="font-medium">Positive</dt>
                    <dd className="tnum mt-0.5 text-base font-semibold">{metrics.news.positive}</dd>
                  </div>
                  <div className="rounded-md bg-loss-soft p-2.5 text-loss">
                    <dt className="font-medium">Negative</dt>
                    <dd className="tnum mt-0.5 text-base font-semibold">{metrics.news.negative}</dd>
                  </div>
                  <div className="rounded-md bg-paper p-2.5 text-muted">
                    <dt className="font-medium">Neutral</dt>
                    <dd className="tnum mt-0.5 text-base font-semibold text-ink">{metrics.news.neutral}</dd>
                  </div>
                </dl>
              </article>
            )}
          </section>
        </div>

        {metrics?.fundamentals?.sector_benchmark && (
          <div className="border-t border-rule p-5">
            <SectorPeerComparison
              symbol={content.ticker}
              companyName={content.company}
              ratios={metrics.fundamentals.ratios}
              benchmark={metrics.fundamentals.sector_benchmark}
            />
          </div>
        )}

        <section className="border-t border-rule p-5" aria-labelledby="evidence-heading">
          <h2 id="evidence-heading" className="font-serif text-xl">Evidence and sources</h2>
          <ul className="mt-3 space-y-3">
            {evidence.map(([id, item]) => (
              <li key={id} id={`evidence-${id}`} className="scroll-mt-24 rounded-lg border border-rule p-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                  [{id}] {item.section} · {item.kind.replaceAll('_', ' ')}
                </p>
                <p className="mt-1 text-sm leading-relaxed">{item.text}</p>
                <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                  {item.source_ids.map(sourceId => {
                    const source = content.sources[String(sourceId)]
                    if (!source) return null
                    return (
                      <span key={sourceId} className="flex flex-wrap gap-x-2">
                        <SourceLink source={source}>{source.title}</SourceLink>
                        {source.publisher && <span>{source.publisher}</span>}
                        {source.published_at && <time dateTime={source.published_at}>
                          Published {dateTime.format(new Date(source.published_at))}
                        </time>}
                        <time dateTime={source.retrieved_at}>
                          Retrieved {dateTime.format(new Date(source.retrieved_at))}
                        </time>
                      </span>
                    )
                  })}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </section>
      <BeforeYouInvestModal className="print:hidden" />
    </div>
  )
}
