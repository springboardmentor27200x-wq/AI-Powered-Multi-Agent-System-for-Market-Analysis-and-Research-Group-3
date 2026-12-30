export const MARKETS = [
  { id: "NSE", label: "NSE" },
  { id: "BSE", label: "BSE" },
  { id: "US", label: "NYSE / Nasdaq" },
];

export const PERIODS = ["1mo", "3mo", "6mo", "1y", "2y", "5y", "max"];
export const INTERVALS = [
  { id: "1d", label: "Daily" },
  { id: "1wk", label: "Weekly" },
  { id: "1mo", label: "Monthly" },
];

export function formatPrice(value, currency) {
  if (value == null) return "–";
  const locale = currency === "INR" ? "en-IN" : "en-US";
  try {
    return new Intl.NumberFormat(locale, {
      style: "currency",
      currency: currency || "USD",
      maximumFractionDigits: 2,
    }).format(value);
  } catch {
    return value.toFixed(2);
  }
}

export function formatCompact(value) {
  if (value == null) return "–";
  return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(value);
}

export function formatDateTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export function formatPercent(value) {
  if (value == null || Number.isNaN(value)) return "–";
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}

// One-click examples shown on the welcome screen (symbols are Yahoo Finance tickers).
const IN = [
  ["RELIANCE", "Reliance Industries"], ["TCS", "Tata Consultancy Services"], ["INFY", "Infosys"],
  ["HDFCBANK", "HDFC Bank"], ["ITC", "ITC"], ["SBIN", "State Bank of India"],
];
export const QUICK_PICKS = {
  NSE: IN.map(([s, n]) => ({ symbol: `${s}.NS`, name: n, market: "NSE" })),
  BSE: IN.map(([s, n]) => ({ symbol: `${s}.BO`, name: n, market: "BSE" })),
  US: [
    ["AAPL", "Apple"], ["MSFT", "Microsoft"], ["NVDA", "NVIDIA"],
    ["GOOGL", "Alphabet"], ["AMZN", "Amazon"], ["TSLA", "Tesla"],
  ].map(([s, n]) => ({ symbol: s, name: n, market: "US" })),
};

// ---- Milestone 2: agent metrics ------------------------------------------------
// Agent metrics carry a unit: "ratio" = a fraction (0.12 -> 12.0%), "x" = a multiple,
// "currency" = money in the statement currency, "index" = RSI-style 0-100, "count" = integer.
export function formatMetric(metric, currency) {
  if (!metric || metric.value == null || Number.isNaN(metric.value)) return "–";
  const v = metric.value;
  switch (metric.unit) {
    case "ratio": return `${(v * 100).toFixed(1)}%`;
    case "x": return `${v.toFixed(2)}x`;
    case "currency": return `${formatCompact(v)}${currency ? ` ${currency}` : ""}`;
    case "index": return v.toFixed(1);
    case "count": return String(Math.round(v));
    case "price": return v.toLocaleString(undefined, { maximumFractionDigits: 2 });
    default: return String(v);
  }
}

export function formatDate(iso) {
  if (!iso) return "–";
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

// Order matters: risk runs last because it cross-checks the other three.
export const AGENTS = [
  { id: "technical", label: "Technical", long: "Technical analysis" },
  { id: "fundamental", label: "Fundamentals", long: "Fundamental analysis" },
  { id: "news", label: "News", long: "News and sentiment" },
  { id: "risk", label: "Risk", long: "Risk analysis" },
];

export const METRIC_LABELS = {
  revenue: "Revenue", net_income: "Net income", eps: "EPS", net_margin: "Net margin",
  operating_margin: "Operating margin", roe: "Return on equity", revenue_growth_yoy: "Revenue growth (YoY)",
  net_income_growth_yoy: "Net income growth (YoY)", revenue_cagr: "Revenue CAGR", debt_to_equity: "Debt / equity",
  current_ratio: "Current ratio", interest_coverage: "Interest coverage", pe: "P/E", pb: "P/B",
};

/** Net sentiment as a word. "Mixed" means substantial positive AND negative coverage; mostly-neutral coverage is "Neutral". */
export function sentimentLabel(net, positiveShare = 0, negativeShare = 0) {
  if (net == null) return { text: "–", tone: undefined };
  if (net > 0.2) return { text: "Positive", tone: "gain" };
  if (net < -0.2) return { text: "Negative", tone: "loss" };
  return positiveShare >= 0.25 && negativeShare >= 0.25 ? { text: "Mixed", tone: "warn" } : { text: "Neutral", tone: undefined };
}
