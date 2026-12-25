import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  createChart,
  ColorType,
  LineSeries,
  LineStyle,
  CrosshairMode,
} from 'lightweight-charts';
import { RotateCcw } from 'lucide-react';

/**
 * Aligned Lightweight Charts multi-series visualizer for:
 * 1) Normalized price performance (base 100 at t0) with optional NIFTY 50 benchmark
 * 2) Comparative historical drawdown (%) over aligned dates
 *
 * Uses strict neutral distinguishing colors (#172B45 navy Company A, #0D9488 teal Company B,
 * #64748B slate Benchmark) rather than green/red.
 */
export function ComparisonLineChart({
  data = [],
  mode = 'normalized', // 'normalized' | 'drawdown'
  tickerA = 'Company A',
  tickerB = 'Company B',
  showBenchmark = false,
  height = 340,
}) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const [hoverRow, setHoverRow] = useState(null);

  const cleaned = useMemo(() => {
    if (!Array.isArray(data) || data.length === 0) return [];
    const seen = new Set();
    const out = [];
    for (const d of data) {
      if (!d || !d.date) continue;
      const dt = String(d.date).split('T')[0].trim();
      if (!dt || seen.has(dt)) continue;
      const aVal = mode === 'normalized' ? Number(d.company_a_normalized) : Number(d.company_a_drawdown_pct);
      const bVal = mode === 'normalized' ? Number(d.company_b_normalized) : Number(d.company_b_drawdown_pct);
      if (!Number.isFinite(aVal) || !Number.isFinite(bVal)) continue;
      const benchRaw = d.benchmark_normalized != null ? Number(d.benchmark_normalized) : null;
      seen.add(dt);
      out.push({
        time: dt,
        a: Number(aVal.toFixed(2)),
        b: Number(bVal.toFixed(2)),
        bench: benchRaw != null && Number.isFinite(benchRaw) ? Number(benchRaw.toFixed(2)) : null,
      });
    }
    out.sort((x, y) => x.time.localeCompare(y.time));
    return out;
  }, [data, mode]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || cleaned.length === 0) return;

    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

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
      width: container.clientWidth || 760,
      height,
    });
    chartRef.current = chart;

    const sA = chart.addSeries(LineSeries, {
      color: '#172B45',
      lineWidth: 2.2,
      title: tickerA,
    });
    sA.setData(cleaned.map((r) => ({ time: r.time, value: r.a })));

    const sB = chart.addSeries(LineSeries, {
      color: '#0D9488',
      lineWidth: 2.2,
      title: tickerB,
    });
    sB.setData(cleaned.map((r) => ({ time: r.time, value: r.b })));

    if (mode === 'normalized' && showBenchmark) {
      const benchPts = cleaned.filter((r) => r.bench != null).map((r) => ({ time: r.time, value: r.bench }));
      if (benchPts.length >= 2) {
        const sBench = chart.addSeries(LineSeries, {
          color: '#64748B',
          lineWidth: 1.5,
          lineStyle: LineStyle.Dashed,
          title: 'NIFTY 50',
        });
        sBench.setData(benchPts);
      }
    }

    chart.timeScale().fitContent();

    const byDate = new Map(cleaned.map((r) => [r.time, r]));
    chart.subscribeCrosshairMove((param) => {
      if (!param || !param.time) {
        setHoverRow(null);
        return;
      }
      setHoverRow(byDate.get(String(param.time)) || null);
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
  }, [cleaned, mode, tickerA, tickerB, showBenchmark, height]);

  const shown = hoverRow || cleaned[cleaned.length - 1] || null;
  const suffix = mode === 'drawdown' ? '%' : '';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '10px',
          padding: '7px 10px',
          backgroundColor: '#F8FAFC',
          border: '1px solid var(--color-border-subtle)',
          borderRadius: '4px',
          fontSize: '12px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
          {shown && <span style={{ fontWeight: 600, color: 'var(--color-text-secondary)' }}>{shown.time}</span>}
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
            <span style={{ width: '10px', height: '3px', backgroundColor: '#172B45', display: 'inline-block' }} />
            <strong>{tickerA}:</strong>{' '}
            <span className="tabular-nums">{shown ? `${shown.a.toFixed(2)}${suffix}` : '—'}</span>
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
            <span style={{ width: '10px', height: '3px', backgroundColor: '#0D9488', display: 'inline-block' }} />
            <strong>{tickerB}:</strong>{' '}
            <span className="tabular-nums">{shown ? `${shown.b.toFixed(2)}${suffix}` : '—'}</span>
          </span>
          {mode === 'normalized' && showBenchmark && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', color: '#475569' }}>
              <span style={{ width: '10px', height: '2px', borderTop: '2px dashed #64748B', display: 'inline-block' }} />
              <strong>NIFTY 50:</strong>{' '}
              <span className="tabular-nums">{shown?.bench != null ? `${shown.bench.toFixed(2)}` : 'N/A'}</span>
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={() => chartRef.current?.timeScale().fitContent()}
          className="btn btn-secondary"
          style={{ fontSize: '11px', padding: '3px 8px' }}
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

export default ComparisonLineChart;
