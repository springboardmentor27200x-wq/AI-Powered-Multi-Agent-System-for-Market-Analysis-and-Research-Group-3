import React, { useEffect, useRef, useState, useMemo } from 'react';
import {
  createChart,
  ColorType,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  CrosshairMode
} from 'lightweight-charts';
import {
  BarChart3,
  LineChart,
  RotateCcw,
  Sliders,
  Eye,
  EyeOff
} from 'lucide-react';

export function ChartContainer({ prices = [], currency = 'INR', height = 440 }) {
  const chartContainerRef = useRef(null);
  const chartInstanceRef = useRef(null);

  // Chart configuration state
  const [chartType, setChartType] = useState('candlestick'); // 'candlestick' or 'line'
  const [priceBasis, setPriceBasis] = useState('raw'); // 'raw' | 'adjusted'
  const [showVolume, setShowVolume] = useState(true);
  const [movingAverage, setMovingAverage] = useState('none'); // 'none' | 'sma20' | 'sma50' | 'sma200' | 'all'
  const [hoverInfo, setHoverInfo] = useState(null);

  // 1. Clean, validate, deduplicate, and sort OHLCV + backend-precomputed SMA series
  const validatedData = useMemo(() => {
    if (!Array.isArray(prices) || prices.length === 0) {
      return {
        candles: [],
        volumes: [],
        volumeByDate: {},
        sma20: [],
        sma50: [],
        sma200: [],
        hasAdjusted: false,
      };
    }

    const seenDates = new Set();
    const rows = [];
    let hasAdjusted = false;

    for (const p of prices) {
      if (!p || !p.date) continue;
      const dateStr = String(p.date).split('T')[0].trim();
      if (!dateStr || dateStr.length < 10 || seenDates.has(dateStr)) continue;

      const rawOpen = Number(p.open);
      const rawHigh = Number(p.high);
      const rawLow = Number(p.low);
      const rawClose = Number(p.close);
      const adjCloseRaw = p.adj_close != null ? Number(p.adj_close) : null;
      const volume = Number(p.volume || 0);

      if (
        !Number.isFinite(rawOpen) ||
        !Number.isFinite(rawHigh) ||
        !Number.isFinite(rawLow) ||
        !Number.isFinite(rawClose) ||
        rawClose <= 0 ||
        !Number.isFinite(volume)
      ) {
        continue;
      }

      if (adjCloseRaw != null && Number.isFinite(adjCloseRaw) && adjCloseRaw > 0) {
        hasAdjusted = true;
      }

      const useAdj = priceBasis === 'adjusted' && adjCloseRaw != null && Number.isFinite(adjCloseRaw) && adjCloseRaw > 0;
      const factor = useAdj ? adjCloseRaw / rawClose : 1.0;

      seenDates.add(dateStr);
      rows.push({
        time: dateStr,
        open: Number((rawOpen * factor).toFixed(2)),
        high: Number((rawHigh * factor).toFixed(2)),
        low: Number((rawLow * factor).toFixed(2)),
        close: Number((useAdj ? adjCloseRaw : rawClose).toFixed(2)),
        volume,
        sma20: useAdj ? p.sma_20_adj : p.sma_20,
        sma50: useAdj ? p.sma_50_adj : p.sma_50,
        sma200: useAdj ? p.sma_200_adj : p.sma_200,
      });
    }

    rows.sort((a, b) => a.time.localeCompare(b.time));

    const candles = [];
    const volumes = [];
    const volumeByDate = {};
    const sma20 = [];
    const sma50 = [];
    const sma200 = [];

    for (let i = 0; i < rows.length; i++) {
      const r = rows[i];
      candles.push({
        time: r.time,
        open: r.open,
        high: r.high,
        low: r.low,
        close: r.close,
      });
      volumes.push({
        time: r.time,
        value: r.volume,
        color: r.close >= r.open ? '#21865B66' : '#C43D3D66',
      });
      volumeByDate[r.time] = r.volume;

      // Prefer backend-precomputed SMAs (calculated over full stored history even on 1M/3M slices);
      // fallback to local rolling calculation only if backend fields are omitted
      const pushSma = (target, val, win) => {
        if (val != null && Number.isFinite(Number(val))) {
          target.push({ time: r.time, value: Number(Number(val).toFixed(2)) });
        } else if (i >= win - 1) {
          let sum = 0;
          for (let j = 0; j < win; j++) sum += rows[i - j].close;
          target.push({ time: r.time, value: Number((sum / win).toFixed(2)) });
        }
      };

      pushSma(sma20, r.sma20, 20);
      pushSma(sma50, r.sma50, 50);
      pushSma(sma200, r.sma200, 200);
    }

    return { candles, volumes, volumeByDate, sma20, sma50, sma200, hasAdjusted };
  }, [prices, priceBasis]);

  // 2. Initialize and clean up Lightweight Charts v5 instance cleanly
  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container || validatedData.candles.length === 0) return;

    if (chartInstanceRef.current) {
      chartInstanceRef.current.remove();
      chartInstanceRef.current = null;
    }

    const containerWidth = container.clientWidth || 800;

    const chart = createChart(container, {
      layout: {
        background: { type: ColorType.Solid, color: '#FFFFFF' },
        textColor: '#64748B',
        fontSize: 11,
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif'
      },
      grid: {
        vertLines: { color: '#F1F5F9' },
        horzLines: { color: '#F1F5F9' }
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: false
      },
      handleScale: {
        mouseWheel: true,
        pinch: true,
        axisPressedMouseMove: true
      },
      timeScale: {
        borderColor: '#DCE2E9',
        timeVisible: true,
        secondsVisible: false,
        fixLeftEdge: true,
        fixRightEdge: true
      },
      rightPriceScale: {
        borderColor: '#DCE2E9',
        scaleMargins: {
          top: 0.08,
          bottom: showVolume ? 0.22 : 0.08
        }
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: '#94A3B8',
          width: 1,
          style: 3,
          labelBackgroundColor: '#172B45'
        },
        horzLine: {
          color: '#94A3B8',
          width: 1,
          style: 3,
          labelBackgroundColor: '#172B45'
        }
      },
      width: containerWidth,
      height
    });

    chartInstanceRef.current = chart;

    // Primary series: Candlestick or Line
    let priceSeries;
    if (chartType === 'candlestick') {
      priceSeries = chart.addSeries(CandlestickSeries, {
        upColor: '#21865B',
        downColor: '#C43D3D',
        borderVisible: false,
        wickUpColor: '#21865B',
        wickDownColor: '#C43D3D'
      });
      priceSeries.setData(validatedData.candles);
    } else {
      priceSeries = chart.addSeries(LineSeries, {
        color: '#285B9E',
        lineWidth: 2
      });
      priceSeries.setData(validatedData.candles.map((c) => ({ time: c.time, value: c.close })));
    }

    // Volume histogram series
    if (showVolume && validatedData.volumes.length > 0) {
      const volumeSeries = chart.addSeries(HistogramSeries, {
        priceFormat: { type: 'volume' },
        priceScaleId: 'volume'
      });
      chart.priceScale('volume').applyOptions({
        scaleMargins: { top: 0.8, bottom: 0 }
      });
      volumeSeries.setData(validatedData.volumes);
    }

    // Moving Average Overlays (SMA 20 / 50 / 200)
    const addMa = (seriesData, color, title) => {
      if (!seriesData || seriesData.length === 0) return;
      const ma = chart.addSeries(LineSeries, {
        color,
        lineWidth: 1.5,
        title
      });
      ma.setData(seriesData);
    };

    if (movingAverage === 'sma20' || movingAverage === 'all') {
      addMa(validatedData.sma20, '#D97706', 'SMA 20');
    }
    if (movingAverage === 'sma50' || movingAverage === 'all') {
      addMa(validatedData.sma50, '#7C3AED', 'SMA 50');
    }
    if (movingAverage === 'sma200' || movingAverage === 'all') {
      addMa(validatedData.sma200, '#0284C7', 'SMA 200');
    }

    chart.timeScale().fitContent();

    // Crosshair hover inspection using actual validated candle OHLCV bar
    const candleByDate = new Map(validatedData.candles.map((c) => [c.time, c]));
    chart.subscribeCrosshairMove((param) => {
      if (!param || !param.time || !param.seriesData) {
        setHoverInfo(null);
        return;
      }

      const date = String(param.time);
      const bar = candleByDate.get(date);
      const seriesDatum = param.seriesData.get(priceSeries);

      if (bar) {
        const change = bar.close - bar.open;
        const changePct = bar.open ? (change / bar.open) * 100 : 0;
        setHoverInfo({
          date,
          open: bar.open,
          high: bar.high,
          low: bar.low,
          close: bar.close,
          volume: validatedData.volumeByDate[date] ?? 0,
          change,
          changePct
        });
      } else if (seriesDatum && seriesDatum.value !== undefined) {
        setHoverInfo({
          date,
          close: seriesDatum.value,
          volume: validatedData.volumeByDate[date] ?? 0
        });
      } else {
        setHoverInfo(null);
      }
    });

    const resizeObserver = new ResizeObserver((entries) => {
      if (!entries || entries.length === 0 || !chartInstanceRef.current) return;
      const { width } = entries[0].contentRect;
      if (width > 0) {
        chartInstanceRef.current.applyOptions({ width });
      }
    });
    resizeObserver.observe(container);

    return () => {
      resizeObserver.disconnect();
      setHoverInfo(null);
      if (chartInstanceRef.current) {
        chartInstanceRef.current.remove();
        chartInstanceRef.current = null;
      }
    };
  }, [validatedData, chartType, showVolume, movingAverage, height]);

  const handleResetView = () => {
    if (chartInstanceRef.current) {
      chartInstanceRef.current.timeScale().fitContent();
    }
  };

  const latestCandle = validatedData.candles[validatedData.candles.length - 1];
  const maUnavailableMessage =
    movingAverage === 'sma200' && validatedData.sma200.length === 0
      ? 'SMA 200 requires >= 200 preceding stored trading sessions.'
      : movingAverage === 'sma50' && validatedData.sma50.length === 0
      ? 'SMA 50 requires >= 50 preceding stored trading sessions.'
      : movingAverage === 'sma20' && validatedData.sma20.length === 0
      ? 'SMA 20 requires >= 20 preceding stored trading sessions.'
      : null;

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      {/* Chart Control Toolbar */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: '10px',
          paddingBottom: '10px',
          borderBottom: '1px solid var(--color-border)',
          flexWrap: 'wrap',
          gap: '10px'
        }}
      >
        {/* Left Toolbar Controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          {/* Chart Style Toggle */}
          <div style={{ display: 'flex', backgroundColor: '#F1F5F9', padding: '2px', borderRadius: '4px' }}>
            <button
              type="button"
              onClick={() => setChartType('candlestick')}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                padding: '4px 10px',
                fontSize: '12px',
                fontWeight: 600,
                border: 'none',
                borderRadius: '3px',
                cursor: 'pointer',
                backgroundColor: chartType === 'candlestick' ? '#FFFFFF' : 'transparent',
                color: chartType === 'candlestick' ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                boxShadow: chartType === 'candlestick' ? '0 1px 2px rgba(0,0,0,0.06)' : 'none'
              }}
            >
              <BarChart3 size={13} /> Candlestick
            </button>
            <button
              type="button"
              onClick={() => setChartType('line')}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                padding: '4px 10px',
                fontSize: '12px',
                fontWeight: 600,
                border: 'none',
                borderRadius: '3px',
                cursor: 'pointer',
                backgroundColor: chartType === 'line' ? '#FFFFFF' : 'transparent',
                color: chartType === 'line' ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                boxShadow: chartType === 'line' ? '0 1px 2px rgba(0,0,0,0.06)' : 'none'
              }}
            >
              <LineChart size={13} /> Line
            </button>
          </div>

          {/* Price Basis Selector (Raw Quote vs Corporate-Action Adjusted) */}
          <div style={{ display: 'flex', backgroundColor: '#F1F5F9', padding: '2px', borderRadius: '4px' }}>
            <button
              type="button"
              onClick={() => setPriceBasis('raw')}
              style={{
                padding: '4px 9px',
                fontSize: '11.5px',
                fontWeight: 600,
                border: 'none',
                borderRadius: '3px',
                cursor: 'pointer',
                backgroundColor: priceBasis === 'raw' ? '#FFFFFF' : 'transparent',
                color: priceBasis === 'raw' ? 'var(--color-primary)' : 'var(--color-text-secondary)',
              }}
            >
              Raw Market
            </button>
            <button
              type="button"
              disabled={!validatedData.hasAdjusted}
              onClick={() => setPriceBasis('adjusted')}
              style={{
                padding: '4px 9px',
                fontSize: '11.5px',
                fontWeight: 600,
                border: 'none',
                borderRadius: '3px',
                cursor: validatedData.hasAdjusted ? 'pointer' : 'not-allowed',
                opacity: validatedData.hasAdjusted ? 1 : 0.5,
                backgroundColor: priceBasis === 'adjusted' ? '#FFFFFF' : 'transparent',
                color: priceBasis === 'adjusted' ? 'var(--color-primary)' : 'var(--color-text-secondary)',
              }}
              title="Corporate-action-adjusted price basis (matches Technical & Risk agents)"
            >
              Adjusted
            </button>
          </div>

          {/* Volume Toggle */}
          <button
            type="button"
            onClick={() => setShowVolume(!showVolume)}
            className="btn btn-secondary"
            style={{
              padding: '4px 10px',
              fontSize: '12px',
              backgroundColor: showVolume ? '#F1F5F9' : '#FFFFFF'
            }}
            title="Toggle Volume Histogram"
          >
            {showVolume ? <Eye size={13} /> : <EyeOff size={13} />}
            <span>Volume</span>
          </button>

          {/* Moving Average Overlay Selector */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
            <Sliders size={13} />
            <select
              aria-label="Moving Average Overlay"
              value={movingAverage}
              onChange={(e) => setMovingAverage(e.target.value)}
              style={{
                padding: '4px 8px',
                fontSize: '12px',
                borderRadius: '4px',
                border: '1px solid var(--color-border)',
                backgroundColor: '#FFFFFF',
                color: 'var(--color-text-primary)',
                cursor: 'pointer'
              }}
            >
              <option value="none">No MA Overlay</option>
              <option value="sma20" disabled={validatedData.sma20.length === 0}>
                Overlay: SMA 20 {validatedData.sma20.length === 0 ? '(N/A)' : ''}
              </option>
              <option value="sma50" disabled={validatedData.sma50.length === 0}>
                Overlay: SMA 50 {validatedData.sma50.length === 0 ? '(N/A)' : ''}
              </option>
              <option value="sma200" disabled={validatedData.sma200.length === 0}>
                Overlay: SMA 200 {validatedData.sma200.length === 0 ? '(Requires 200d)' : ''}
              </option>
              <option value="all" disabled={validatedData.sma20.length === 0}>
                Overlay: All Available SMAs
              </option>
            </select>
          </div>
        </div>

        {/* Right Actions */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <button
            type="button"
            onClick={handleResetView}
            className="btn btn-secondary"
            style={{ padding: '4px 10px', fontSize: '12px' }}
            title="Reset zoom and center price series"
          >
            <RotateCcw size={12} /> Reset View
          </button>
          <span style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
            {currency} • {priceBasis === 'adjusted' ? 'Adjusted Basis' : 'Raw EOD'}
          </span>
        </div>
      </div>

      {maUnavailableMessage && (
        <div style={{ fontSize: '11.5px', color: '#92400E', backgroundColor: '#FFFBEB', border: '1px solid #FDE68A', borderRadius: '4px', padding: '5px 10px', marginBottom: '8px' }}>
          {maUnavailableMessage}
        </div>
      )}

      {/* Hover Inspection / Current Bar Metrics Bar */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '16px',
          padding: '6px 12px',
          backgroundColor: '#F8FAFC',
          borderRadius: '4px',
          marginBottom: '8px',
          fontSize: '12px',
          border: '1px solid var(--color-border-subtle)',
          minHeight: '32px',
          flexWrap: 'wrap'
        }}
      >
        {hoverInfo ? (
          <>
            <span style={{ color: 'var(--color-text-secondary)', fontWeight: 600 }}>
              Date: <strong style={{ color: 'var(--color-text-primary)' }}>{hoverInfo.date}</strong>
            </span>
            {hoverInfo.open !== undefined && (
              <>
                <span className="tabular-nums">O: <strong>₹{hoverInfo.open.toFixed(2)}</strong></span>
                <span className="tabular-nums">H: <strong style={{ color: 'var(--color-positive)' }}>₹{hoverInfo.high.toFixed(2)}</strong></span>
                <span className="tabular-nums">L: <strong style={{ color: 'var(--color-negative)' }}>₹{hoverInfo.low.toFixed(2)}</strong></span>
                <span className="tabular-nums">C: <strong>₹{hoverInfo.close.toFixed(2)}</strong></span>
                <span
                  className="tabular-nums"
                  style={{
                    color: hoverInfo.change >= 0 ? 'var(--color-positive)' : 'var(--color-negative)',
                    fontWeight: 600
                  }}
                >
                  {hoverInfo.change >= 0 ? `+${hoverInfo.change.toFixed(2)}` : hoverInfo.change.toFixed(2)} ({hoverInfo.changePct >= 0 ? `+${hoverInfo.changePct.toFixed(2)}` : hoverInfo.changePct.toFixed(2)}%)
                </span>
                <span className="tabular-nums" style={{ color: 'var(--color-text-secondary)' }}>
                  Vol: <strong>{Number(hoverInfo.volume || 0).toLocaleString('en-IN')}</strong>
                </span>
              </>
            )}
          </>
        ) : latestCandle ? (
          <>
            <span style={{ color: 'var(--color-text-secondary)' }}>
              Latest Verified Close ({latestCandle.time}, {priceBasis === 'adjusted' ? 'Adjusted' : 'Raw'}):
            </span>
            <span className="tabular-nums" style={{ fontWeight: 700, color: 'var(--color-text-primary)', fontSize: '13px' }}>
              ₹{latestCandle.close.toFixed(2)}
            </span>
            <span className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              Vol: {Number(validatedData.volumeByDate[latestCandle.time] || 0).toLocaleString('en-IN')}
            </span>
            <span style={{ color: 'var(--color-text-muted)', fontSize: '11px' }}>
              (Hover for bar OHLCV; scroll to zoom, drag to pan)
            </span>
          </>
        ) : (
          <span style={{ color: 'var(--color-text-muted)' }}>Awaiting chart data...</span>
        )}
      </div>

      {/* Lightweight Charts Canvas mount */}
      <div
        ref={chartContainerRef}
        style={{
          width: '100%',
          height: `${height}px`,
          backgroundColor: '#FFFFFF',
          borderRadius: '4px',
          overflow: 'hidden'
        }}
      />
    </div>
  );
}

export default ChartContainer;
