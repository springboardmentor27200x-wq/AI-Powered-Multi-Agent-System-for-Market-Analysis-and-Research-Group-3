import { useEffect, useRef, useState } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js/lib/core';
import candlestick from 'plotly.js/lib/candlestick';
import scatter from 'plotly.js/lib/scatter';

Plotly.register([scatter, candlestick]);
const Plot = createPlotlyComponent(Plotly);
const CANDLE_VISIBLE_POINTS = 90;

function getMaxHorizontalZoom(historyLength) {
  return Math.max(12, historyLength / CANDLE_VISIBLE_POINTS);
}

function getVisibleYBounds(history, technical, chartType, candleReady, horizontalZoom) {
  const visiblePoints = Math.max(2, Math.ceil(history.length / horizontalZoom));
  const visibleStart = Math.max(0, history.length - visiblePoints);
  const visibleHistory = history.slice(visibleStart);
  const visibleFrom = visibleHistory[0]?.date;
  const visibleTo = visibleHistory[visibleHistory.length - 1]?.date;
  const values = [];

  visibleHistory.forEach((point) => {
    if (chartType === 'candlestick' && candleReady) {
      values.push(point.low, point.high);
    } else {
      values.push(point.close);
    }
  });
  ['sma_20', 'ema_20'].forEach((indicator) => {
    (technical?.data?.series?.[indicator] || []).forEach((point) => {
      if (point.date >= visibleFrom && point.date <= visibleTo) values.push(point.value);
    });
  });

  const finiteValues = values.filter(Number.isFinite);
  if (!finiteValues.length) return null;
  return [Math.min(...finiteValues), Math.max(...finiteValues)];
}

function getZoomedYRange(bounds, zoom, offset = 0) {
  if (!bounds) return null;
  const midpoint = (bounds[0] + bounds[1]) / 2 + offset;
  const halfRange = Math.max((bounds[1] - bounds[0]) / 2, Math.abs(midpoint) * 0.01, 0.01) / zoom;
  return [midpoint - halfRange, midpoint + halfRange];
}

function PriceChart({ history, currency, technical, theme }) {
  const [chartType, setChartType] = useState('line');
  const chartRef = useRef(null);
  const zoomRef = useRef({ history, horizontal: 1, vertical: 1, verticalOffset: 0 });
  const currencyPrefix = currency === 'INR' ? 'INR ' : '$';
  const candleReady = history.length > 0 && history.every((point) =>
    ['open', 'high', 'low', 'close'].every((field) => Number.isFinite(point[field])),
  );
  const royal = theme === 'royal';
  const dark = theme === 'dark';
  const textColor = royal ? '#F1F5FF' : dark ? '#d1ddd5' : '#53636a';
  const gridColor = royal ? 'rgba(148,163,184,.22)' : dark ? '#34443a' : '#e8eeea';
  const updateZoom = (nextHorizontal, nextVertical, changedAxis = 'both', nextChartType = chartType) => {
    const plot = chartRef.current?.querySelector('.js-plotly-plot');
    if (!plot) return;
    const layout = {};
    if (changedAxis !== 'vertical') {
      Object.assign(layout, nextHorizontal > 1 && history.length
        ? {
        'xaxis.range': [history[Math.max(0, history.length - Math.max(2, Math.ceil(history.length / nextHorizontal)))].date, history[history.length - 1].date],
        'xaxis.autorange': false,
      }
        : { 'xaxis.autorange': true });
    }
    if (changedAxis !== 'horizontal') {
      const nextYBounds = getVisibleYBounds(history, technical, nextChartType, candleReady, nextHorizontal);
      const nextYRange = getZoomedYRange(nextYBounds, nextVertical, zoomRef.current.verticalOffset);
      if ((nextVertical > 1 || nextHorizontal > 1) && nextYRange) {
        layout['yaxis.range'] = nextYRange;
        layout['yaxis.autorange'] = false;
      } else {
        layout['yaxis.autorange'] = true;
      }
    }
    Plotly.relayout(plot, layout).catch((error) => {
      console.error('Unable to update price chart zoom', error);
    });
  };
  const updateZoomRef = useRef(updateZoom);
  useEffect(() => {
    updateZoomRef.current = updateZoom;
  });

  useEffect(() => {
    zoomRef.current = { history, horizontal: 1, vertical: 1, verticalOffset: 0 };
  }, [history]);

  useEffect(() => {
    const container = chartRef.current;
    if (!container) return undefined;
    const handleWheel = (event) => {
      if (!(event.target instanceof Element)) return;
      const plot = event.target.closest('.js-plotly-plot');
      if (!plot) return;
      const plotSize = plot._fullLayout?._size;
      const plotRect = plot.getBoundingClientRect();
      const overPriceAxis = event.target.closest('.yaxislayer-above')
        || (plotSize
          && event.clientX >= plotRect.left
          && event.clientX <= plotRect.left + plotSize.l
          && event.clientY >= plotRect.top + plotSize.t
          && event.clientY <= plotRect.top + plotSize.t + plotSize.h);
      if (overPriceAxis) {
        const range = plot._fullLayout?.yaxis?.range;
        if (!Array.isArray(range) || !range.every(Number.isFinite)) return;
        const shift = -event.deltaY * (range[1] - range[0]) * 0.001;
        if (!shift) return;
        event.preventDefault();
        zoomRef.current.verticalOffset += shift;
        Plotly.relayout(plot, {
          'yaxis.range': [range[0] + shift, range[1] + shift],
          'yaxis.autorange': false,
        }).catch((error) => {
          console.error('Unable to pan price chart vertically', error);
        });
        return;
      }
      const currentZoom = zoomRef.current.vertical;
      const nextZoom = Math.min(12, Math.max(1, currentZoom * Math.exp(-event.deltaY * 0.002)));
      if (nextZoom === currentZoom) return;
      event.preventDefault();
      zoomRef.current.vertical = nextZoom;
      updateZoomRef.current(zoomRef.current.horizontal, nextZoom, 'vertical');
    };
    container.addEventListener('wheel', handleWheel, { passive: false });
    return () => container.removeEventListener('wheel', handleWheel);
  }, []);

  const changeChartType = (nextChartType) => {
    setChartType(nextChartType);
    zoomRef.current.horizontal = nextChartType === 'candlestick'
      ? Math.max(1, history.length / CANDLE_VISIBLE_POINTS)
      : 1;
    updateZoom(zoomRef.current.horizontal, zoomRef.current.vertical, 'both', nextChartType);
  };
  const changeHorizontalZoom = (factor) => {
    zoomRef.current.horizontal = Math.min(
      getMaxHorizontalZoom(history.length),
      Math.max(1, zoomRef.current.horizontal * factor),
    );
    updateZoom(zoomRef.current.horizontal, zoomRef.current.vertical);
  };
  const changeVerticalZoom = (factor) => {
    zoomRef.current.vertical = Math.min(12, Math.max(1, zoomRef.current.vertical * factor));
    updateZoom(zoomRef.current.horizontal, zoomRef.current.vertical, 'vertical');
  };
  const resetZoom = () => {
    zoomRef.current.horizontal = 1;
    zoomRef.current.vertical = 1;
    updateZoom(1, 1);
  };
  const priceTrace = chartType === 'candlestick' && candleReady
    ? [{
      x: history.map((point) => point.date),
      open: history.map((point) => point.open),
      high: history.map((point) => point.high),
      low: history.map((point) => point.low),
      close: history.map((point) => point.close),
      type: 'candlestick',
      name: 'Daily OHLC',
      increasing: { line: { color: royal ? '#38D996' : '#16a36a' }, fillcolor: royal ? '#38D996' : '#16a36a' },
      decreasing: { line: { color: royal ? '#FF7A85' : '#d65d52' }, fillcolor: royal ? '#FF7A85' : '#d65d52' },
      hovertemplate: 'Open: %{open:.2f}<br>High: %{high:.2f}<br>Low: %{low:.2f}<br>Close: %{close:.2f}<extra></extra>',
    }]
    : [{
      x: history.map((point) => point.date),
      y: history.map((point) => point.close),
      type: 'scatter',
      mode: 'lines',
      name: 'Close',
      line: { color: royal ? '#38D996' : '#16a36a', width: 2 },
      fill: 'tozeroy',
      fillcolor: dark ? 'rgba(22, 163, 106, 0.16)' : 'rgba(22, 163, 106, 0.1)',
      hovertemplate: `Close: ${currencyPrefix}%{y:.2f}<extra></extra>`,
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
      hovertemplate: `${indicator === 'sma_20' ? 'SMA 20' : 'EMA 20'}: ${currencyPrefix}%{y:.2f}<extra></extra>`,
    }];
  });

  return (
    <div
      className="price-chart"
      ref={chartRef}
      title="Hover to inspect price, SMA, and EMA values; scroll over the price axis to pan vertically or over the plot to zoom vertically."
    >
      <div className="chart-controls" aria-label="Chart controls">
        <div className="chart-control-group" aria-label="Chart type">
          <button type="button" className={chartType === 'line' ? 'active' : ''} onClick={() => changeChartType('line')}>Line</button>
          <button
            type="button"
            className={chartType === 'candlestick' ? 'active' : ''}
            onClick={() => changeChartType('candlestick')}
            disabled={!candleReady}
            title={!candleReady ? 'Candlesticks require open, high, low, and close data.' : undefined}
          >Candles</button>
        </div>
      </div>
      <Plot
        data={[...priceTrace, ...indicatorTraces]}
        layout={{
          autosize: true,
          dragmode: 'zoom',
          hovermode: 'x unified',
          hoverdistance: -1,
          spikedistance: -1,
          hoverlabel: {
            bgcolor: royal ? '#203454' : dark ? '#151d18' : '#ffffff',
            bordercolor: royal ? '#6E94C2' : dark ? '#43554a' : '#cbd6cf',
            font: {
              color: royal ? '#F4F7FF' : textColor,
              family: 'Arial, sans-serif',
              size: 13,
            },
            align: 'left',
          },
          uirevision: `${history[0]?.date || ''}:${history[history.length - 1]?.date || ''}:${history.length}:${history[0]?.close || ''}:${history[history.length - 1]?.close || ''}`,
          margin: { t: 12, r: 12, b: 34, l: 58 },
          paper_bgcolor: 'rgba(0,0,0,0)',
          plot_bgcolor: 'rgba(0,0,0,0)',
          font: { color: textColor, family: 'Georgia, serif' },
          xaxis: {
            gridcolor: gridColor,
            zeroline: false,
            hoverformat: '%Y-%m-%d',
            showspikes: true,
            spikemode: 'across',
            spikesnap: 'data',
            spikedash: 'solid',
            spikethickness: 1,
            spikecolor: royal ? '#79C4FF' : dark ? '#a8c3ad' : '#506b56',
          },
          yaxis: {
            gridcolor: gridColor,
            zeroline: false,
            tickprefix: currencyPrefix,
          },
          showlegend: indicatorTraces.length > 0,
        }}
        config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
      />
      <div className="chart-zoom-controls" aria-label="Chart zoom controls">
        <div className="chart-zoom-group" role="group" aria-label="Horizontal zoom">
          <span>Horizontal zoom</span>
          <button type="button" disabled={history.length < 2} onClick={() => changeHorizontalZoom(1 / 1.5)} aria-label="Zoom out horizontally">−</button>
          <button type="button" disabled={history.length < 2} onClick={() => changeHorizontalZoom(1.5)} aria-label="Zoom in horizontally">+</button>
        </div>
        <div className="chart-zoom-group" role="group" aria-label="Vertical zoom">
          <span>Vertical zoom</span>
          <button type="button" disabled={!history.length} onClick={() => changeVerticalZoom(1 / 1.5)} aria-label="Zoom out vertically">−</button>
          <button type="button" disabled={!history.length} onClick={() => changeVerticalZoom(1.5)} aria-label="Zoom in vertically">+</button>
        </div>
        <button type="button" className="chart-reset-zoom" onClick={resetZoom}>Reset zoom</button>
      </div>
    </div>
  );
}

export default PriceChart;
