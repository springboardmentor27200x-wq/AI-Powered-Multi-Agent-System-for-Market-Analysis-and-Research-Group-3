// Display-only helpers for the price chart. The analysis numbers always come from the backend agents.

/** Simple moving average; null until `window` values exist. */
export function sma(values, window) {
  const out = new Array(values.length).fill(null);
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= window) sum -= values[i - window];
    if (i >= window - 1) out[i] = sum / window;
  }
  return out;
}

/** Percent below the running peak at each point (0 or negative). */
export function drawdownSeries(closes) {
  let peak = -Infinity;
  return closes.map((c) => {
    peak = Math.max(peak, c);
    return (c / peak - 1) * 100;
  });
}
