import { useMemo, useState } from "react";
import Plot from "./Plot.jsx";
import { sma, drawdownSeries } from "../lib/indicators.js";
import { formatCompact } from "../format.js";

export const COLORS = { gain: "#00c98d", loss: "#f0445e", navy: "#16b8d4", accent: "#a78bfa", amber: "#fbbf24", grid: "#23334a", muted: "#91a0b5" };
const FONT = { family: "IBM Plex Sans, system-ui, sans-serif", size: 12, color: COLORS.muted };
// Toolbar appears on hover and sits in the top margin, clear of the axis labels.
const CONFIG = { displaylogo: false, responsive: true, displayModeBar: "hover", modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] };
const STATIC = { displaylogo: false, responsive: true, displayModeBar: false };
// No explicit layout height: the chart fills the fixed-height Frame below, so it can never spill over the page.
const base = () => ({
  autosize: true, margin: { l: 56, r: 56, t: 36, b: 32 }, font: FONT,
  paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
});
function Frame({ height, children }) {
  return <div style={{ height, width: "100%" }}>{children}</div>;
}
const FILL = { width: "100%", height: "100%" };
const spikes = { showspikes: true, spikemode: "across", spikedash: "dot", spikethickness: 1, spikecolor: "#71819a" };

/** Candlestick/line price chart with an OHLC readout and crosshair, as in a trading terminal. */
export function PriceChart({ bars, interval = "1d", kind = "candles", volume = true, smaWindows = [], height = 540, currency }) {
  const [hover, setHover] = useState(null);

  const { data, layout } = useMemo(() => {
    const x = bars.map((b) => b.date);
    const closes = bars.map((b) => b.close);
    const none = { hoverinfo: "none" };
    const price = kind === "candles"
      ? { type: "candlestick", x, open: bars.map((b) => b.open), high: bars.map((b) => b.high), low: bars.map((b) => b.low), close: closes,
          increasing: { line: { color: COLORS.gain } }, decreasing: { line: { color: COLORS.loss } }, name: "Price", showlegend: false, ...none }
      : { type: "scatter", mode: "lines", x, y: closes, name: "Close", line: { color: COLORS.navy, width: 1.8 }, showlegend: false, ...none };
    const traces = [price];
    const palette = { 20: COLORS.amber, 50: COLORS.accent, 200: COLORS.navy };
    for (const w of smaWindows) {
      traces.push({ type: "scatter", mode: "lines", x, y: sma(closes, w), name: `SMA ${w}`, line: { color: palette[w] ?? COLORS.muted, width: 1.4 }, ...none });
    }
    if (volume) {
      traces.push({ type: "bar", x, y: bars.map((b) => b.volume), yaxis: "y2", name: "Volume", showlegend: false, ...none,
                    marker: { color: bars.map((b) => (b.close >= b.open ? COLORS.gain : COLORS.loss)), opacity: 0.35 } });
    }
    return {
      data: traces,
      layout: {
        ...base(), hovermode: "x", legend: { orientation: "h", x: 0, y: 1.06 },
        xaxis: { rangeslider: { visible: false }, gridcolor: COLORS.grid, ...spikes, rangebreaks: interval === "1d" ? [{ bounds: ["sat", "mon"] }] : [] },
        yaxis: { domain: volume ? [0.24, 1] : [0, 1], gridcolor: COLORS.grid, tickformat: ",.2f", side: "right", ...spikes },
        yaxis2: { domain: [0, 0.18], showgrid: false, tickformat: ".2s", side: "right" },
      },
    };
  }, [bars, interval, kind, volume, smaWindows]);

  const i = hover ?? bars.length - 1;
  const b = bars[i];
  const prev = bars[i - 1];
  const change = b && prev ? ((b.close - prev.close) / prev.close) * 100 : null;
  const up = change == null || change >= 0;

  return (
    <div>
      <div className="num mb-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm" aria-live="off">
        <span className="font-medium text-ink">{b?.date}</span>
        <span><span className="text-faint">O </span>{b?.open.toFixed(2)}</span>
        <span><span className="text-faint">H </span>{b?.high.toFixed(2)}</span>
        <span><span className="text-faint">L </span>{b?.low.toFixed(2)}</span>
        <span><span className="text-faint">C </span>{b?.close.toFixed(2)}</span>
        {change != null && <span className={up ? "text-gain" : "text-loss"}>{up ? "+" : ""}{change.toFixed(2)}%</span>}
        <span><span className="text-faint">Vol </span>{formatCompact(b?.volume)}</span>
        {currency && <span className="text-faint">{currency}</span>}
      </div>
      <Frame height={height}>
        <Plot data={data} layout={layout} config={CONFIG} useResizeHandler style={FILL}
              onHover={(e) => { const idx = e?.points?.[0]?.pointIndex; if (idx != null) setHover(idx); }}
              onUnhover={() => setHover(null)} />
      </Frame>
    </div>
  );
}

/** Price with moving averages, RSI and MACD, from the technical agent's chart data. */
export function TechnicalChart({ cd, height = 760 }) {
  const { data, layout } = useMemo(() => {
    const x = cd.dates;
    const line = (y, name, color, extra = {}) => ({ type: "scatter", mode: "lines", x, y, name, line: { color, width: 1.5 }, ...extra });
    const traces = [
      { type: "candlestick", x, open: cd.open, high: cd.high, low: cd.low, close: cd.close, name: "Price", showlegend: false,
        increasing: { line: { color: COLORS.gain } }, decreasing: { line: { color: COLORS.loss } } },
      line(cd.sma_20, "SMA 20", COLORS.amber), line(cd.sma_50, "SMA 50", COLORS.accent), line(cd.sma_200, "SMA 200", COLORS.navy),
      line(cd.ema_12, "EMA 12", "#7c4dcc", { visible: "legendonly" }), line(cd.ema_26, "EMA 26", "#c43d8a", { visible: "legendonly" }),
      line(cd.rsi_14, "RSI 14", COLORS.accent, { yaxis: "y2", showlegend: false }),
      { type: "bar", x, y: cd.macd_hist, yaxis: "y3", name: "Histogram", showlegend: false, opacity: 0.45,
        marker: { color: cd.macd_hist.map((v) => (v == null || v >= 0 ? COLORS.gain : COLORS.loss)) } },
      line(cd.macd, "MACD", COLORS.navy, { yaxis: "y3", showlegend: false }),
      line(cd.macd_signal, "Signal", COLORS.amber, { yaxis: "y3", showlegend: false }),
    ];
    const guide = (y) => ({ type: "line", xref: "paper", x0: 0, x1: 1, yref: "y2", y0: y, y1: y, line: { dash: "dot", color: COLORS.loss, width: 1 } });
    const label = (text, y) => ({ xref: "paper", yref: "paper", x: 0, y, text, showarrow: false, xanchor: "left", yanchor: "bottom", font: { size: 11, color: COLORS.muted } });
    return {
      data: traces,
      layout: {
        ...base(), hovermode: "x unified", legend: { orientation: "h", x: 0, y: 1.04 },
        xaxis: { rangeslider: { visible: false }, gridcolor: COLORS.grid, rangebreaks: [{ bounds: ["sat", "mon"] }] },
        yaxis: { domain: [0.42, 1], gridcolor: COLORS.grid, tickformat: ",.2f", side: "right" },
        yaxis2: { domain: [0.22, 0.38], gridcolor: COLORS.grid, range: [0, 100], side: "right" },
        yaxis3: { domain: [0, 0.18], gridcolor: COLORS.grid, side: "right" },
        shapes: [guide(70), guide(30)],
        annotations: [label("RSI (14), guides at 30 and 70", 0.385), label("MACD (12, 26, 9)", 0.185)],
      },
    };
  }, [cd]);
  return <Frame height={height}><Plot data={data} layout={layout} config={CONFIG} useResizeHandler style={FILL} /></Frame>;
}

export function DrawdownChart({ bars, height = 280 }) {
  const { data, layout } = useMemo(() => {
    const dd = drawdownSeries(bars.map((b) => b.close));
    return {
      data: [{ type: "scatter", mode: "lines", x: bars.map((b) => b.date), y: dd, fill: "tozeroy", name: "Drawdown",
               line: { color: COLORS.loss, width: 1.2 }, fillcolor: "rgba(240,68,94,0.12)", hovertemplate: "%{x}<br>%{y:.1f}%<extra></extra>" }],
      layout: { ...base(), margin: { l: 56, r: 12, t: 8, b: 32 }, showlegend: false, hovermode: "x",
                xaxis: { gridcolor: COLORS.grid }, yaxis: { gridcolor: COLORS.grid, ticksuffix: "%", zeroline: false } },
    };
  }, [bars]);
  return <Frame height={height}><Plot data={data} layout={layout} config={STATIC} useResizeHandler style={FILL} /></Frame>;
}

export function FinancialsChart({ history, currency, height = 300 }) {
  const { data, layout } = useMemo(() => {
    const x = history.map((h) => `FY${h.fiscal_year}`);
    return {
      data: [
        { type: "bar", x, y: history.map((h) => h.revenue), name: "Revenue", marker: { color: COLORS.navy } },
        { type: "bar", x, y: history.map((h) => h.net_income), name: "Net income", marker: { color: COLORS.accent } },
      ],
      layout: { ...base(), margin: { l: 56, r: 12, t: 12, b: 32 }, barmode: "group", legend: { orientation: "h", x: 0, y: 1.12 },
                xaxis: { type: "category" }, yaxis: { gridcolor: COLORS.grid, tickformat: ".2s", title: currency ? { text: currency, font: { size: 11 } } : undefined } },
    };
  }, [history, currency]);
  return <Frame height={height}><Plot data={data} layout={layout} config={STATIC} useResizeHandler style={FILL} /></Frame>;
}

