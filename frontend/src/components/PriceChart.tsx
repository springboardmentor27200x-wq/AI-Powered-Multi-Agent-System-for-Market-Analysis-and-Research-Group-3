import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import Plotly from 'plotly.js-finance-dist-min'
import type { Bar } from '../lib/types'

type ChartMode = 'candles' | 'line'

const C = {
  up: '#0e7a4f',
  down: '#a93a2e',
  line: '#0b5d52',
  volume: 'rgba(11, 93, 82, 0.22)',
  grid: '#dce6de',
  ink: '#131a16',
  muted: '#5f6a64',
  rule: '#dde3dd',
}

export function PriceChart({ bars, currency, periodControl, children }: {
  bars: Bar[]
  currency: string
  periodControl?: ReactNode
  children?: ReactNode
}) {
  const container = useRef<HTMLDivElement | null>(null)
  const [mode, setMode] = useState<ChartMode>('line')
  const hasBars = bars.length > 0

  useEffect(() => {
    const element = container.current
    if (!element) return

    const dates = bars.map((bar) => bar.date)
    const priceTrace =
      mode === 'candles'
        ? {
            type: 'candlestick',
            name: 'OHLC',
            x: dates,
            open: bars.map((bar) => bar.open),
            high: bars.map((bar) => bar.high),
            low: bars.map((bar) => bar.low),
            close: bars.map((bar) => bar.close),
            increasing: { line: { color: C.up, width: 1 }, fillcolor: C.up },
            decreasing: { line: { color: C.down, width: 1 }, fillcolor: C.down },
            yaxis: 'y',
          }
        : {
            type: 'scatter',
            mode: 'lines',
            name: 'Close',
            x: dates,
            y: bars.map((bar) => bar.close),
            line: { color: C.line, width: 2 },
            yaxis: 'y',
          }

    const volumeTrace = {
      type: 'bar',
      name: 'Volume',
      x: dates,
      y: bars.map((bar) => bar.volume),
      marker: { color: C.volume },
      yaxis: 'y2',
    }

    const layout = {
      autosize: true,
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: {
        family: '"IBM Plex Sans", ui-sans-serif, system-ui, sans-serif',
        color: C.muted,
        size: 12,
      },
      margin: { t: 12, r: 12, b: 28, l: 54 },
      showlegend: false,
      hovermode: 'x unified',
      hoverlabel: {
        bgcolor: '#ffffff',
        bordercolor: C.rule,
        font: { color: C.ink, size: 13 },
      },
      xaxis: {
        rangeslider: { visible: false },
        gridcolor: C.grid,
        zeroline: false,
        linecolor: C.grid,
        nticks: 5,
        tickfont: { color: C.muted },
      },
      yaxis: {
        title: { text: currency, font: { size: 12, color: C.muted } },
        gridcolor: C.grid,
        domain: [0.26, 1],
        zeroline: false,
        tickfont: { color: C.muted },
      },
      yaxis2: {
        title: { text: 'Volume', font: { size: 12, color: C.muted } },
        domain: [0, 0.2],
        gridcolor: 'rgba(0,0,0,0)',
        zeroline: false,
        showticklabels: false,
      },
      dragmode: 'pan',
    }

    void Plotly.react(element, [priceTrace, volumeTrace], layout, {
      responsive: true,
      displayModeBar: false,
      scrollZoom: false,
    })

    return () => {
      Plotly.purge(element)
    }
  }, [bars, currency, mode])

  return (
    <section className="panel min-w-0 overflow-hidden p-4" aria-label="Price history">
      <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-serif text-2xl leading-tight text-ink">Price history</h2>
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          {periodControl}
          {hasBars && <div role="group" aria-label="Price chart view" className="flex items-center gap-0.5 rounded-md bg-paper p-0.5 text-xs">
            {([
              { value: 'line', label: 'Line' },
              { value: 'candles', label: 'Candlesticks' },
            ] as const).map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={mode === option.value}
                onClick={() => setMode(option.value)}
                className={`min-h-9 rounded px-2.5 py-1 transition-colors ${
                  mode === option.value
                    ? 'bg-panel text-ink shadow-[0_1px_2px_rgba(19,26,22,0.08)]'
                    : 'text-muted hover:text-ink'
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>}
        </div>
      </header>
      {hasBars ? (
        <div ref={container} data-testid="price-chart" role="img"
          aria-label={`Daily ${mode === 'candles' ? 'opening, high, low and closing' : 'closing'} prices in ${currency} and trading volume`}
          className="h-72 rounded-lg bg-paper/80 sm:h-80" />
      ) : <p className="text-sm text-muted">No price bars are available for this window.</p>}
      {children}
    </section>
  )
}
