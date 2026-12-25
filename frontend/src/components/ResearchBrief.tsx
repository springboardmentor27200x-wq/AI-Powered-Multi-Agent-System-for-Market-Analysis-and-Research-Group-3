import { lazy, Suspense, useEffect, useId, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError, apiFetch } from '../lib/api'
import {
  BADGE_TONE_CLASSES,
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
import type { MetricBadge } from '../lib/investingMetrics'
import type {
  Instrument,
  Period,
  PriceSeries,
  ResearchBrief as Brief,
  ResearchResult,
  SectorBenchmark,
} from '../lib/types'
import { SourceLink } from './SourceLink'

const IndicatorChart = lazy(() => import('./IndicatorChart').then(module => ({ default: module.IndicatorChart })))

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 })
const percent = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 2 })
const shortDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' })

const statuses = {
  success: { label: 'Complete', style: 'bg-gain-soft text-gain' },
  partial: { label: 'With caveats', style: 'bg-warn-soft text-warn' },
  unavailable: { label: 'Unavailable', style: 'bg-loss-soft text-loss' },
}

const agentTabs = [
  { key: 'fundamentals', label: 'Fundamentals' },
  { key: 'technical', label: 'Technical' },
  { key: 'news', label: 'News' },
  { key: 'risk', label: 'Risk' },
] as const

type AgentTab = (typeof agentTabs)[number]['key']

const sentimentStyles = {
  positive: 'text-gain',
  negative: 'text-loss',
  neutral: 'text-muted',
}

export interface ExplainedMetricRow {
  key: string
  label: string
  formattedValue: string
  definition: string
  badge: MetricBadge | null
  example?: string | null
}

export function ExplainedMetrics({ rows }: { rows: ExplainedMetricRow[] }) {
  if (rows.length === 0) return null
  return (
    <dl className="divide-y divide-rule border-y border-rule text-sm">
      {rows.map(({ key, label, formattedValue, definition, badge, example }) => (
        <div key={key} className="py-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <dt className="font-medium text-ink">{label}</dt>
            <dd className="flex items-center gap-2">
              {badge && (
                <span className={`rounded px-2 py-0.5 text-xs font-medium ${BADGE_TONE_CLASSES[badge.tone]}`}>
                  {badge.label}
                </span>
              )}
              <span className="tnum font-semibold text-ink">{formattedValue}</span>
            </dd>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-muted">{definition}</p>
          {example && (
            <p className="mt-1.5 rounded-md bg-paper px-2.5 py-2 text-xs leading-relaxed text-ink">
              {example}
            </p>
          )}
        </div>
      ))}
    </dl>
  )
}

export function SectorPeerComparison({
  symbol,
  companyName,
  ratios,
  benchmark,
}: {
  symbol: string
  companyName: string
  ratios: Record<string, number>
  benchmark: SectorBenchmark
}) {
  if (benchmark.peer_count === 0 || benchmark.peers.length === 0) {
    return (
      <section aria-label="Sector peer comparison" className="rounded-lg border border-rule bg-paper p-4">
        <h4 className="text-sm font-semibold text-ink">
          Sector peer comparison · {benchmark.sector}
        </h4>
        <p className="mt-1 text-xs text-muted">
          No comparable sector financials are available for this period.
        </p>
      </section>
    )
  }

  const targetGrowth = ratios.revenue_growth ?? ratios.operating_revenue_growth ?? null
  const targetDebt = ratios.debt_to_equity ?? ratios.long_term_borrowings_to_equity ?? null

  return (
    <section aria-label="Sector peer comparison" className="rounded-lg border border-rule bg-paper/60 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-semibold text-ink">
          Sector peer comparison · {benchmark.sector}
        </h4>
        <span className="text-xs text-muted">
          {benchmark.peer_count} comparable {benchmark.peer_count === 1 ? 'peer' : 'peers'}
        </span>
      </div>
      <div className="mt-3 overflow-x-auto rounded-lg border border-rule bg-panel">
        <table className="w-full min-w-[38rem] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-rule bg-paper text-muted">
              <th scope="col" className="px-3 py-2 font-semibold">Company</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">Net margin</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">Revenue growth</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">ROE</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">Debt / equity</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">P/E</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">P/B</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rule">
            <tr className="bg-accent-soft/45 font-medium text-ink">
              <th scope="row" className="px-3 py-2.5 text-left font-semibold">
                <span>{symbol}</span>
                <span className="ml-1.5 rounded bg-accent px-1.5 py-0.5 text-[11px] font-medium text-white">
                  Target
                </span>
                <span className="block text-[11px] font-normal text-muted">{companyName}</span>
              </th>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(ratios.net_margin, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(targetGrowth, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(ratios.roe, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(targetDebt, 'number')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(ratios.price_to_annual_earnings, 'number')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(ratios.price_to_book, 'number')}</td>
            </tr>
            <tr className="bg-paper/70 font-semibold text-ink">
              <th scope="row" className="px-3 py-2.5 text-left">
                Sector median
                <span className="block text-[11px] font-normal text-muted">
                  Across {benchmark.peer_count} {benchmark.peer_count === 1 ? 'peer' : 'peers'}
                </span>
              </th>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_net_margin, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_revenue_growth, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_roe, 'percent')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_debt_to_equity, 'number')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_pe, 'number')}</td>
              <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(benchmark.median_pb, 'number')}</td>
            </tr>
            {benchmark.peers.map(peer => (
              <tr key={`${peer.exchange}-${peer.symbol}`} className="text-ink">
                <th scope="row" className="px-3 py-2.5 text-left font-medium">
                  <span>{peer.symbol}</span>
                  <span className="ml-1.5 text-[11px] font-normal text-muted">{peer.exchange}</span>
                  <span className="block text-[11px] font-normal text-muted">{peer.name}</span>
                </th>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.net_margin, 'percent')}</td>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.revenue_growth, 'percent')}</td>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.roe, 'percent')}</td>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.debt_to_equity, 'number')}</td>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.price_to_annual_earnings, 'number')}</td>
                <td className="tnum px-3 py-2.5 text-right">{formatMetricValue(peer.price_to_book, 'number')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function AnalysisSection({ id, labelledBy, hidden, title, context, result, children, extra, showSources = true }: {
  id: string
  labelledBy: string
  hidden: boolean
  title: string
  context: string
  result: ResearchResult
  children: ReactNode
  extra?: ReactNode
  showSources?: boolean
}) {
  const status = statuses[result.status]
  const findings = [...new Set(result.findings)]
  const limitations = [...new Set(result.limitations)]
  const hasNotes = findings.length > 0 || limitations.length > 0 || (showSources && result.sources.length > 0)
  return (
    <section role="tabpanel" id={id} aria-labelledby={labelledBy} hidden={hidden} tabIndex={0}
      className="min-w-0 p-4 focus-visible:outline-offset-[-2px] sm:p-5">
      <header className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
        <h3 className="font-serif text-xl font-medium">{title}</h3>
        <span className={`rounded px-2 py-1 text-xs ${status.style}`}>{status.label}</span>
      </header>
      <p className="mt-1 text-xs text-muted">{context}</p>
      <div className={`mt-4 grid items-start gap-4 ${hasNotes && result.status !== 'unavailable'
        ? '@min-[38rem]/brief:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]' : ''}`}>
        <div className="min-w-0 empty:hidden">{children}</div>
        {hasNotes && <div className="min-w-0 space-y-3 border-t border-rule pt-3 @min-[38rem]/brief:border-t-0 @min-[38rem]/brief:border-l @min-[38rem]/brief:pt-0 @min-[38rem]/brief:pl-4">
          {findings.length > 0 && <div>
            <h4 className="text-sm font-semibold">Agent findings</h4>
            <ul className="mt-2 space-y-2 break-words text-sm leading-relaxed text-muted">
              {findings.map(text => <li key={text}>{text}</li>)}
            </ul>
          </div>}
          {limitations.length > 0 && (
            <details className="text-xs text-muted" open={result.status === 'unavailable' || undefined}>
              <summary className="cursor-pointer font-semibold text-ink">Limitations ({limitations.length})</summary>
              <ul className="mt-2 list-disc space-y-1 break-words pl-4">
                {limitations.map(message => <li key={message}>{message}</li>)}
              </ul>
            </details>
          )}
          {showSources && result.sources.length > 0 && (
            <details className="text-xs text-muted">
              <summary className="cursor-pointer font-semibold text-ink">Sources ({result.sources.length})</summary>
              <ul className="mt-2 space-y-2">
                {result.sources.map(source => (
                  <li key={`${source.url}:${source.title}`}>
                    <SourceLink source={source}>{source.title}</SourceLink>
                    <span className="block">Retrieved {new Date(source.retrieved_at).toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>}
      </div>
      {extra && <div className="mt-6">{extra}</div>}
    </section>
  )
}

function Headlines({ articles }: { articles: Brief['news']['articles'] }) {
  return <ul className="divide-y divide-rule">
    {articles.map(({ summary, sentiment, source, official, context, event_type }) => (
      <li key={source.url} className="py-2.5 text-sm">
        <SourceLink source={source}>{source.title}</SourceLink>
        {summary !== source.title && <p className="mt-1">{summary}</p>}
        {context && <p className="mt-1 text-xs text-muted">{context}</p>}
        <p className="mt-1 flex flex-wrap gap-x-2 text-xs text-muted">
          <span>{source.publisher}</span>
          {official && <span>Company announcement</span>}
          {source.published_at && <span>{shortDate.format(new Date(source.published_at))}</span>}
          {source.updated_at && <span>Updated {shortDate.format(new Date(source.updated_at))}</span>}
          {event_type !== 'other' && <span className="capitalize">{event_type}</span>}
          <span className={`capitalize ${sentimentStyles[sentiment]}`}>{sentiment}</span>
        </p>
      </li>
    ))}
  </ul>
}

function BriefHighlights({ brief, onSelect }: { brief: Brief; onSelect: (tab: AgentTab) => void }) {
  const revenueGrowth = brief.fundamentals.ratios.revenue_growth
  const operatingGrowth = brief.fundamentals.ratios.operating_revenue_growth
  const rsi = brief.technical.latest?.rsi
  const headlineCount = brief.news.articles.length
  const drawdown = brief.risk.maximum_drawdown
  const conflictFindings = brief.risk.findings.filter(text => text.startsWith('Diverging signals:'))
  const findings = {
    fundamentals: operatingGrowth !== undefined
      ? `Annual operating revenue growth was ${percent.format(operatingGrowth)}.`
      : revenueGrowth === undefined ? brief.fundamentals.findings[0]
        : `Annual revenue growth was ${percent.format(revenueGrowth)}.`,
    technical: rsi == null ? brief.technical.findings[0] : `The latest 14-day RSI was ${number.format(rsi)}.`,
    news: `${headlineCount} dated ${headlineCount === 1 ? 'headline' : 'headlines'} in the available feed.`,
    risk: conflictFindings.length > 0
      ? conflictFindings.join(' ')
      : drawdown === null ? brief.risk.findings[0] : `The largest drawdown was ${percent.format(Math.abs(drawdown))}.`,
  }

  return (
    <section className="border-t border-rule px-4 py-4 sm:px-5" aria-labelledby="highlights-heading">
      <h3 id="highlights-heading" className="font-serif text-xl font-medium">At a glance</h3>
      <ul className="mt-2 grid gap-x-4 @min-[29rem]/brief:grid-cols-2 @min-[58rem]/brief:grid-cols-4">
        {agentTabs.map(({ key, label }) => {
          const result = brief[key]
          const available = result.status !== 'unavailable'
          return (
            <li key={key} className="min-w-0 border-t border-rule">
              <button type="button" onClick={() => onSelect(key)}
                className="group flex min-h-14 w-full flex-col items-start gap-1 rounded-sm px-2 py-2.5 text-left hover:bg-paper active:bg-accent-soft">
                <span className="flex flex-wrap items-center gap-x-2 text-sm font-semibold text-ink group-hover:text-accent">
                  {label}
                  {result.status !== 'success' && <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${statuses[result.status].style}`}>
                    {statuses[result.status].label}
                  </span>}
                </span>
                <span className="break-words text-xs leading-relaxed text-muted">
                  {available ? findings[key] ?? 'View the available data.' : result.limitations[0]}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function ResearchBrief({ instrument, period, series, saveAction, children }: {
  instrument: Instrument
  period: Period
  series: PriceSeries | null
  saveAction?: ReactNode
  children?: ReactNode
}) {
  const [report, setReport] = useState<{ period: Period; brief: Brief } | null>(null)
  const { seconds, waiting, backOff } = useRetryAfter()
  const [pendingPeriod, setPendingPeriod] = useState<Period | null>(null)
  const [failure, setFailure] = useState<{ period: Period; message: string } | null>(null)
  const brief = report?.period === period ? report.brief : null
  const loading = pendingPeriod === period
  const error = failure?.period === period ? failure.message : ''
  const [activeTab, setActiveTab] = useState<AgentTab>('fundamentals')
  const tabsId = useId()
  const tabList = useRef<HTMLDivElement>(null)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [period])

  async function run() {
    if (waiting || (request.current && !request.current.signal.aborted)) return
    const controller = new AbortController()
    request.current = controller
    setPendingPeriod(period)
    setFailure(null)
    try {
      const data = await apiFetch<Brief>(`/api/instruments/${instrument.id}/research?period=${period}`, {
        method: 'POST',
        signal: controller.signal,
      })
      if (!controller.signal.aborted) setReport({ period, brief: data })
    } catch (caught) {
      if (controller.signal.aborted) return
      backOff(caught)
      const message = caught instanceof ApiError ? caught.message : 'Could not reach the research service.'
      setFailure({ period, message })
    } finally {
      if (request.current === controller) {
        request.current = null
        setPendingPeriod(null)
      }
      controller.abort()
    }
  }

  const completed = brief && [brief.fundamentals, brief.technical, brief.news, brief.risk]
    .filter(result => result.status !== 'unavailable').length

  function onTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = agentTabs.length - 1
    let next: number
    switch (event.key) {
      case 'ArrowRight': next = index === last ? 0 : index + 1; break
      case 'ArrowLeft': next = index === 0 ? last : index - 1; break
      case 'Home': next = 0; break
      case 'End': next = last; break
      default: return
    }
    event.preventDefault()
    selectAndFocusTab(agentTabs[next].key)
  }

  function selectAndFocusTab(key: AgentTab) {
    setActiveTab(key)
    const index = agentTabs.findIndex(tab => tab.key === key)
    tabList.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[index]?.focus()
  }

  function panelProps(key: AgentTab) {
    return { id: `${tabsId}-${key}-panel`, labelledBy: `${tabsId}-${key}-tab`, hidden: activeTab !== key }
  }

  const latestBar = series?.period === period && series.bars.length ? series.bars[series.bars.length - 1] : null
  const latestClose = latestBar && latestBar.date === brief?.technical.latest?.date ? latestBar.adj_close : null

  const fundamentalRows: ExplainedMetricRow[] = brief
    ? FUNDAMENTAL_METRICS.flatMap(({ key, label, format, definition }) => {
        const value = brief.fundamentals.ratios[key]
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

  const technicalRows: ExplainedMetricRow[] = brief?.technical.latest
    ? [
        ...(brief.technical.latest.sma !== null ? [{
          key: 'sma',
          label: TECHNICAL_DEFINITIONS.sma.label,
          formattedValue: formatMetricValue(brief.technical.latest.sma, 'number'),
          definition: TECHNICAL_DEFINITIONS.sma.definition,
          badge: evaluateTechnicalBadge('sma', brief.technical.latest.sma, latestClose),
        }] : []),
        ...(brief.technical.latest.ema !== null ? [{
          key: 'ema',
          label: TECHNICAL_DEFINITIONS.ema.label,
          formattedValue: formatMetricValue(brief.technical.latest.ema, 'number'),
          definition: TECHNICAL_DEFINITIONS.ema.definition,
          badge: evaluateTechnicalBadge('ema', brief.technical.latest.ema, latestClose),
        }] : []),
        ...(brief.technical.latest.rsi !== null ? [{
          key: 'rsi',
          label: TECHNICAL_DEFINITIONS.rsi.label,
          formattedValue: formatMetricValue(brief.technical.latest.rsi, 'number'),
          definition: TECHNICAL_DEFINITIONS.rsi.definition,
          badge: evaluateTechnicalBadge('rsi', brief.technical.latest.rsi),
        }] : []),
        ...(brief.technical.latest.macd !== null ? [{
          key: 'macd',
          label: TECHNICAL_DEFINITIONS.macd.label,
          formattedValue: formatMetricValue(brief.technical.latest.macd, 'number'),
          definition: TECHNICAL_DEFINITIONS.macd.definition,
          badge: evaluateTechnicalBadge('macd', brief.technical.latest.macd),
        }] : []),
        ...(brief.technical.annualized_volatility !== null ? [{
          key: 'annualized_volatility',
          label: TECHNICAL_DEFINITIONS.annualized_volatility.label,
          formattedValue: formatMetricValue(brief.technical.annualized_volatility, 'percent'),
          definition: TECHNICAL_DEFINITIONS.annualized_volatility.definition,
          badge: evaluateTechnicalBadge('annualized_volatility', brief.technical.annualized_volatility),
        }] : []),
      ]
    : []

  const riskRows: ExplainedMetricRow[] = brief
    ? [
        ...(brief.risk.annualized_volatility !== null ? [{
          key: 'annualized_volatility',
          label: RISK_DEFINITIONS.annualized_volatility.label,
          formattedValue: formatMetricValue(brief.risk.annualized_volatility, 'percent'),
          definition: RISK_DEFINITIONS.annualized_volatility.definition,
          badge: evaluateVolatilityBadge(brief.risk.annualized_volatility),
          example: formatVolatilityExample(brief.risk.annualized_volatility, instrument.currency),
        }] : []),
        ...(brief.risk.maximum_drawdown !== null ? [{
          key: 'maximum_drawdown',
          label: RISK_DEFINITIONS.maximum_drawdown.label,
          formattedValue: formatMetricValue(brief.risk.maximum_drawdown, 'percent'),
          definition: RISK_DEFINITIONS.maximum_drawdown.definition,
          badge: evaluateDrawdownBadge(brief.risk.maximum_drawdown),
          example: formatDrawdownExample(brief.risk.maximum_drawdown, instrument.currency),
        }] : []),
      ]
    : []

  return (
    <section id="research-brief" tabIndex={-1} className="panel @container/brief min-w-0 scroll-mt-4 overflow-hidden lg:scroll-mt-20" aria-labelledby="brief-heading">
      <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-4 sm:px-5">
        <div>
          <h2 id="brief-heading" className="font-serif text-2xl leading-tight">Research brief</h2>
          <p className="mt-1 text-xs text-muted">Fundamentals, technicals, news, and risk for the {period} window.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {saveAction}
          <button type="button" className="btn-primary" onClick={() => void run()} disabled={loading || waiting}>
            {waiting ? `Retry in ${seconds}s` : loading ? 'Running research…' : brief ? 'Run again' : 'Run research'}
          </button>
        </div>
        <div role="status" className="w-full text-xs text-muted empty:hidden">
          {loading && <p>Analyzing {instrument.symbol}…</p>}
          {!loading && brief && <p className="flex flex-wrap gap-x-3 gap-y-0.5">
            <span className="block font-medium text-ink">{completed} of 4 analyses available</span>
            <time dateTime={brief.generated_at}>
              Generated {new Date(brief.generated_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
            </time>
          </p>}
        </div>
      </header>
      {children}
      {error && <p role="alert" className="form-error mx-4 my-4 sm:mx-5">
        {error} {brief ? 'The previous brief is shown below.' : !waiting && 'Try running research again.'}
      </p>}
      {!loading && brief && <div className="motion-safe:animate-[research-reveal_220ms_ease-out]">
        <BriefHighlights brief={brief} onSelect={selectAndFocusTab} />
        <div ref={tabList} role="tablist" aria-label="Research agents"
          className="grid grid-cols-[1.4fr_1.1fr_0.8fr_0.7fr] gap-1 border-y border-rule bg-paper p-1 @min-[21rem]/brief:px-3 @min-[34rem]/brief:grid-cols-4">
          {agentTabs.map(({ key, label }, index) => (
            <button key={key} type="button" role="tab" id={`${tabsId}-${key}-tab`}
              aria-selected={activeTab === key} aria-controls={`${tabsId}-${key}-panel`}
              tabIndex={activeTab === key ? 0 : -1} onClick={() => setActiveTab(key)}
              onKeyDown={event => onTabKeyDown(event, index)}
              className="min-h-11 min-w-0 rounded-md text-xs font-semibold text-muted hover:text-accent focus-visible:outline-offset-[-2px] aria-selected:bg-accent-soft aria-selected:text-accent @min-[21rem]/brief:text-sm">
              {label}
            </button>
          ))}
        </div>
        <div>
          <AnalysisSection {...panelProps('fundamentals')} title="Fundamentals" result={brief.fundamentals}
            context={brief.fundamentals.fiscal_year_end
              ? `Fiscal year ended ${shortDate.format(new Date(brief.fundamentals.fiscal_year_end))}`
              : 'Annual financial statements'}
            extra={brief.fundamentals.sector_benchmark ? (
              <SectorPeerComparison
                symbol={instrument.symbol}
                companyName={instrument.name}
                ratios={brief.fundamentals.ratios}
                benchmark={brief.fundamentals.sector_benchmark}
              />
            ) : null}>
            <ExplainedMetrics rows={fundamentalRows} />
          </AnalysisSection>
          <AnalysisSection {...panelProps('technical')} title="Technical" result={brief.technical}
            extra={activeTab === 'technical' && series?.period === period && series.bars.length ? (
              <Suspense fallback={<p role="status" className="text-sm text-muted">Loading indicator chart…</p>}>
                <IndicatorChart series={series} />
              </Suspense>
            ) : null}
            context={brief.technical.latest
              ? `Adjusted closes through ${shortDate.format(new Date(brief.technical.latest.date))}`
              : 'Adjusted closing prices'}>
            <ExplainedMetrics rows={technicalRows} />
          </AnalysisSection>
          <AnalysisSection {...panelProps('news')} title="News & sentiment" result={brief.news} showSources={false}
            context="Sentiment labels reflect the headline wording.">
            {brief.news.articles.length > 0 && <Headlines articles={brief.news.articles.slice(0, 4)} />}
            {brief.news.articles.length > 4 && <details className="mt-2 text-xs text-muted">
              <summary className="cursor-pointer font-semibold text-ink">
                Show {brief.news.articles.length - 4} more headlines
              </summary>
              <Headlines articles={brief.news.articles.slice(4)} />
            </details>}
          </AnalysisSection>
          <AnalysisSection {...panelProps('risk')} title="Risk" result={brief.risk}
            context={brief.price_source
              ? `${period} of price data through ${shortDate.format(new Date(brief.risk.request.as_of))}`
              : 'Historical price risk'}>
            <ExplainedMetrics rows={riskRows} />
          </AnalysisSection>
        </div>
      </div>}
    </section>
  )
}
