import { useState } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js/lib/core';
import candlestick from 'plotly.js/lib/candlestick';
import scatter from 'plotly.js/lib/scatter';

Plotly.register([scatter, candlestick]);
const Plot = createPlotlyComponent(Plotly);

function PriceChart({ history, currency, technical, theme }) {
  const [chartType, setChartType] = useState('line');
  const [zoomState, setZoomState] = useState({ history, value: 1 });
  const zoom = zoomState.history === history ? zoomState.value : 1;
  const setZoom = (update) => setZoomState((current) => {
    const currentZoom = current.history === history ? current.value : 1;
    return { history, value: typeof update === 'function' ? update(currentZoom) : update };
  });
  const currencyPrefix = currency === 'INR' ? 'INR ' : '$';
  const candleReady = history.length > 0 && history.every((point) =>
    ['open', 'high', 'low', 'close'].every((field) => Number.isFinite(point[field])),
  );
  const dark = theme === 'dark';
  const textColor = dark ? '#d1ddd5' : '#53636a';
  const gridColor = dark ? '#34443a' : '#e8eeea';
  const visiblePoints = Math.max(2, Math.ceil(history.length / zoom));
  const visibleStart = Math.max(0, history.length - visiblePoints);
  const priceTrace = chartType === 'candlestick' && candleReady
    ? [{
      x: history.map((point) => point.date),
      open: history.map((point) => point.open),
      high: history.map((point) => point.high),
      low: history.map((point) => point.low),
      close: history.map((point) => point.close),
      type: 'candlestick',
      name: 'Daily OHLC',
      increasing: { line: { color: '#16a36a' }, fillcolor: '#16a36a' },
      decreasing: { line: { color: '#d65d52' }, fillcolor: '#d65d52' },
      hovertemplate: '%{x}<br>Open: %{open:.2f}<br>High: %{high:.2f}<br>Low: %{low:.2f}<br>Close: %{close:.2f}<extra></extra>',
    }]
    : [{
      x: history.map((point) => point.date),
      y: history.map((point) => point.close),
      type: 'scatter',
      mode: 'lines',
      name: 'Close',
      line: { color: '#16a36a', width: 2 },
      fill: 'tozeroy',
      fillcolor: dark ? 'rgba(22, 163, 106, 0.16)' : 'rgba(22, 163, 106, 0.1)',
      hovertemplate: `%{x}<br>${currencyPrefix}%{y:.2f}<extra></extra>`,
    }];
  const indicatorTraces = ['sma_20', 'ema_20'].flatMap((indicator) => {
    const values = technical?.data?.series?.[indicator] || [];
    if (!values.length) return [];
    return [{
      x: values.map((point) => point.date),
      y: values.map((point) => point.value),
      type: 'scatter',
      mode: 'lines',
      name: indicator === 'sma_20' ? 'SMA 20' : 'EMA 20',
      line: { color: indicator === 'sma_20' ? '#d28a32' : '#7358a5', width: 1.5 },
      hovertemplate: `%{x}<br>${currencyPrefix}%{y:.2f}<extra>%{fullData.name}</extra>`,
    }];
  });

  return (
    <div className="price-chart">
      <div className="chart-controls" aria-label="Chart controls">
        <div className="chart-control-group" aria-label="Chart type">
          <button type="button" className={chartType === 'line' ? 'active' : ''} onClick={() => setChartType('line')}>Line</button>
          <button
            type="button"
            className={chartType === 'candlestick' ? 'active' : ''}
            onClick={() => setChartType('candlestick')}
            disabled={!candleReady}
            title={!candleReady ? 'Candlesticks require open, high, low, and close data.' : undefined}
          >Candles</button>
        </div>
        <div className="chart-control-group" aria-label="Zoom">
          <button type="button" disabled={history.length < 2} onClick={() => setZoom((value) => Math.min(12, value * 1.5))} aria-label="Zoom in">+</button>
          <button type="button" disabled={history.length < 2 || zoom <= 1} onClick={() => setZoom((value) => Math.max(1, value / 1.5))} aria-label="Zoom out">−</button>
          <button type="button" onClick={() => setZoom(1)}>Reset</button>
        </div>
      </div>
      <Plot
      data={[...priceTrace, ...indicatorTraces]}
      layout={{
        autosize: true,
        margin: { t: 12, r: 12, b: 34, l: 58 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: textColor, family: 'Georgia, serif' },
        xaxis: {
          gridcolor: gridColor,
          zeroline: false,
          ...(zoom > 1 && history.length ? { range: [history[visibleStart].date, history[history.length - 1].date], autorange: false } : { autorange: true }),
        },
        yaxis: { gridcolor: gridColor, zeroline: false, tickprefix: currencyPrefix },
        showlegend: indicatorTraces.length > 0,
      }}
      config={{ displayModeBar: false, responsive: true, scrollZoom: true }}
      useResizeHandler
      style={{ width: '100%', height: '100%' }}
    />
    </div>
  );
}

export default PriceChart;
