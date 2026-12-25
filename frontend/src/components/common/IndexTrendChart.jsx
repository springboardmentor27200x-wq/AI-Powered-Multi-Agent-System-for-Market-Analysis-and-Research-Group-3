import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  createChart,
  ColorType,
  LineSeries,
  CrosshairMode,
} from 'lightweight-charts';
import { RotateCcw } from 'lucide-react';

/**
 * Interactive Lightweight Charts trend visualizer for validated Indian Market Index observations.
 * Strict policy: plots actual validated dates/values only; never interpolates missing sessions.
 */
export function IndexTrendChart({
  observations = [],
  displayName = 'NIFTY 50',
  instrumentRole = 'BENCHMARK_INDEX',
  height = 290,
}) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const [hoverPoint, setHoverPoint] = useState(null);

  const cleanedSeries = useMemo(() => {
    if (!Array.isArray(observations)) return [];
    const seen = new Set();
    const out = [];
    for (const row of observations) {
      if (!row || !row.date) continue;
      const dt = String(row.date).split('T')[0].trim();
      const close = Number(row.close);
      if (!dt || dt.length < 10 || seen.has(dt) || !Number.isFinite(close) || close <= 0) continue;
      seen.add(dt);
      out.push({
        time: dt,
        value: Number(close.toFixed(2)),
        open: Number.isFinite(Number(row.open)) ? Number(Number(row.open).toFixed(2)) : null,
        high: Number.isFinite(Number(row.high)) ? Number(Number(row.high).toFixed(2)) : null,
        low: Number.isFinite(Number(row.low)) ? Number(Number(row.low).toFixed(2)) : null,
      });
    }
    out.sort((a, b) => a.time.localeCompare(b.time));
    return out;
  }, [observations]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || cleanedSeries.length === 0) return;

    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

    const lineColor = instrumentRole === 'VOLATILITY_INDEX' ? '#B45309' : '#285B9E';
    const chart = createChart(container, {
      layout: {
        background: { type: ColorType.Solid, color: '#FFFFFF' },
        textColor: '#64748B',
        fontSize: 11,
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
      },
      grid: {
        vertLines: { color: '#F1F5F9' },
        horzLines: { color: '#F1F5F9' },
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true },
      timeScale: { borderColor: '#DCE2E9', fixLeftEdge: true, fixRightEdge: true },
      rightPriceScale: { borderColor: '#DCE2E9', scaleMargins: { top: 0.1, bottom: 0.1 } },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: '#94A3B8', width: 1, style: 3, labelBackgroundColor: '#172B45' },
        horzLine: { color: '#94A3B8', width: 1, style: 3, labelBackgroundColor: '#172B45' },
      },
      width: container.clientWidth || 720,
      height,
    });

    chartRef.current = chart;
    const series = chart.addSeries(LineSeries, {
      color: lineColor,
      lineWidth: 2,
      title: displayName,
    });
    series.setData(cleanedSeries.map((r) => ({ time: r.time, value: r.value })));
    chart.timeScale().fitContent();

    const byDate = new Map(cleanedSeries.map((r) => [r.time, r]));
    chart.subscribeCrosshairMove((param) => {
      if (!param || !param.time) {
        setHoverPoint(null);
        return;
      }
      const item = byDate.get(String(param.time));
      setHoverPoint(item || null);
    });

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (chartRef.current && entry.contentRect.width > 0) {
          chartRef.current.applyOptions({ width: Math.floor(entry.contentRect.width) });
        }
      }
    });
    ro.observe(container);

    return () => {
      ro.disconnect();
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [cleanedSeries, displayName, instrumentRole, height]);

  const latest = cleanedSeries[cleanedSeries.length - 1] || null;
  const shown = hoverPoint || latest;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '8px',
          padding: '6px 10px',
          backgroundColor: '#F8FAFC',
          border: '1px solid var(--color-border-subtle)',
          borderRadius: '4px',
          fontSize: '12px',
        }}
      >
        {shown ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            <span><strong>{displayName}</strong> • {shown.time}</span>
            <span className="tabular-nums">
              Close: <strong>{shown.value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>
            </span>
            {shown.high != null && shown.low != null && (
              <span className="tabular-nums" style={{ color: 'var(--color-text-secondary)' }}>
                Range: {shown.low.toLocaleString('en-IN')} – {shown.high.toLocaleString('en-IN')}
              </span>
            )}
          </div>
        ) : (
          <span style={{ color: 'var(--color-text-muted)' }}>No validated observations to inspect</span>
        )}
        <button
          type="button"
          onClick={() => chartRef.current?.timeScale().fitContent()}
          className="btn btn-secondary"
          style={{ fontSize: '11px', padding: '3px 8px' }}
          title="Reset chart zoom and scroll"
        >
          <RotateCcw size={11} /> Reset View
        </button>
      </div>

      <div
        ref={containerRef}
        style={{
          width: '100%',
          height: `${height}px`,
          border: '1px solid var(--color-border-subtle)',
          borderRadius: '4px',
          overflow: 'hidden',
        }}
      />
    </div>
  );
}

export default IndexTrendChart;
