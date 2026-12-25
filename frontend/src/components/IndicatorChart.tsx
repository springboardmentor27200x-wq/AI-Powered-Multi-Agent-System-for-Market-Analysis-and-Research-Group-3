import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-finance-dist-min'
import { apiFetch } from '../lib/api'
import type { PriceSeries } from '../lib/types'

interface Point {
  date: string
  sma: number | null
  ema: number | null
  rsi: number | null
  macd: number | null
  macd_signal: number | null
  macd_histogram: number | null
}

interface Result {
  indicators: Point[]
  limitations: string[]
  status: 'success' | 'partial' | 'unavailable'
}

const views = ['Moving averages', 'RSI', 'MACD'] as const
const chartNotes = {
  'Moving averages': 'Compares the daily price to its 20-day simple (SMA) and exponential (EMA) averages. Staying above the averages signals an upward trend; falling below signals cooling momentum.',
  RSI: 'Measures recent buying vs. selling pressure on a 0–100 scale. Readings above 70 suggest the stock climbed rapidly (overbought); readings below 30 suggest heavy recent selling (oversold).',
  MACD: 'Tracks whether short-term price momentum is accelerating or slowing. When the MACD line rises above the Signal line (or histogram bars sit above zero), upward momentum is strengthening.',
}

export function IndicatorChart({ series }: { series: PriceSeries }) {
  const [view, setView] = useState<typeof views[number]>('Moving averages')
  const [attempt, setAttempt] = useState(0)
  const requestKey = `${series.instrument.id}:${series.period}:${attempt}`
  const [loaded, setLoaded] = useState<{ key: string; data: Result } | null>(null)
  const [failure, setFailure] = useState<{ key: string; message: string } | null>(null)
  const result = loaded?.key === requestKey ? loaded.data : null
  const error = failure?.key === requestKey ? failure.message : ''
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    apiFetch<Result>(`/api/instruments/${series.instrument.id}/indicators?period=${series.period}`, {
      signal: controller.signal,
    }).then(data => {
      if (!controller.signal.aborted) {
        setLoaded({ key: requestKey, data })
        setFailure(null)
      }
    }).catch((err: Error) => {
      if (!controller.signal.aborted) {
        setFailure({ key: requestKey, message: err.message })
      }
    })
    return () => controller.abort()
  }, [series, requestKey])

  useEffect(() => {
    const el = container.current
    if (!el || !result || result.status === 'unavailable') return
    const dates = result.indicators.map(point => point.date)
    const trace = (name: string, key: keyof Omit<Point, 'date'>, color: string) => ({
      name, x: dates, y: result.indicators.map(point => point[key]), type: 'scatter',
      mode: 'lines', line: { color, width: 1.8 },
    })
    const data = view === 'Moving averages' ? [
      { name: 'Adjusted close', x: series.bars.map(b => b.date), y: series.bars.map(b => b.adj_close),
        type: 'scatter', mode: 'lines', line: { color: '#55635e' } },
      trace('SMA (20)', 'sma', '#00786a'), trace('EMA (20)', 'ema', '#ab581f'),
    ] : view === 'RSI' ? [trace('RSI (14)', 'rsi', '#00786a')] : [
      { ...trace('Histogram', 'macd_histogram', '#849890'), type: 'bar' },
      trace('MACD (12,26)', 'macd', '#00786a'), trace('Signal (9)', 'macd_signal', '#ab581f'),
    ]
    void Plotly.react(el, data, {
      height: 330, autosize: true, margin: { t: 12, r: 16, b: 65, l: 55 },
      font: { family: 'IBM Plex Sans, system-ui, sans-serif', size: 12, color: '#545f59' },
      paper_bgcolor: 'transparent',
      plot_bgcolor: 'transparent',
      legend: { orientation: 'h' }, showlegend: true, hovermode: 'x unified',
      yaxis: view === 'RSI' ? { range: [0, 100] } : { title: { text: series.instrument.currency } },
    }, { responsive: true, displayModeBar: false })
    return () => Plotly.purge(el)
  }, [series, view, result])

  return <section className="min-w-0 overflow-hidden border-t border-rule pt-4" aria-label="Technical indicators">
    <h2 className="text-sm font-semibold">Technical indicators</h2>
    <div role="group" aria-label="Indicator view" className="my-3 flex flex-wrap gap-2">
      {views.map(option => <button key={option} type="button" aria-pressed={option === view}
        className={option === view ? 'btn-quiet font-semibold underline' : 'btn-quiet'}
        onClick={() => setView(option)}>{option}</button>)}
    </div>
    <p className="mb-2 text-xs text-muted">{chartNotes[view]}</p>
    {error ? <div className="form-error">
      <p role="alert">{error}</p>
      <button type="button" className="btn-quiet mt-2" onClick={() => setAttempt(n => n + 1)}>Retry indicators</button>
    </div>
      : !result ? <p role="status" className="text-sm text-muted">Loading indicators…</p> : <>
        {result.status !== 'unavailable' && <div ref={container} data-testid="indicator-chart" />}
        {result.status === 'unavailable' && <p className="text-sm text-muted">No indicators are available for this period.</p>}
        {result.limitations.map(message => <p key={message} className="text-sm text-muted">{message}</p>)}
      </>}
  </section>
}
