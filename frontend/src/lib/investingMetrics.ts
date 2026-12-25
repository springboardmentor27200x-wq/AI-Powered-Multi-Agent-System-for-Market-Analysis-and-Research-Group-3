export type BadgeTone = 'gain' | 'warn' | 'loss' | 'neutral'

export interface MetricBadge {
  label: string
  tone: BadgeTone
}

export interface MetricDefinition {
  key: string
  label: string
  format: 'percent' | 'number'
  definition: string
}

export const BADGE_TONE_CLASSES: Record<BadgeTone, string> = {
  gain: 'bg-gain-soft text-gain',
  warn: 'bg-warn-soft text-warn',
  loss: 'bg-loss-soft text-loss',
  neutral: 'bg-paper text-muted',
}

export const FUNDAMENTAL_METRICS: MetricDefinition[] = [
  {
    key: 'revenue_growth',
    label: 'Revenue growth',
    format: 'percent',
    definition: 'Change in total revenue from the previous fiscal year.',
  },
  {
    key: 'operating_revenue_growth',
    label: 'Operating revenue growth',
    format: 'percent',
    definition: 'Change in operating revenue from the previous fiscal year.',
  },
  {
    key: 'net_margin',
    label: 'Net margin',
    format: 'percent',
    definition: 'Share of every dollar/rupee of sales kept as net profit after all expenses and taxes.',
  },
  {
    key: 'roe',
    label: 'Return on equity',
    format: 'percent',
    definition: "Annual net income divided by average shareholders' equity.",
  },
  {
    key: 'debt_to_equity',
    label: 'Debt / equity',
    format: 'number',
    definition: "Total debt divided by shareholders' equity at fiscal year end.",
  },
  {
    key: 'long_term_borrowings_to_equity',
    label: 'Long-term borrowings / equity',
    format: 'number',
    definition: "Long-term borrowings divided by shareholders' equity at fiscal year end.",
  },
  {
    key: 'price_to_annual_earnings',
    label: 'Price / earnings',
    format: 'number',
    definition: "Current market capitalization divided by net income for the latest available fiscal year.",
  },
  {
    key: 'price_to_book',
    label: 'Price / book',
    format: 'number',
    definition: 'Market value compared to accounting net assets (book value).',
  },
]

export const TECHNICAL_DEFINITIONS = {
  sma: {
    label: 'SMA (20)',
    format: 'number' as const,
    definition: '20-day Simple Moving Average — average closing price over the past 20 trading sessions to smooth daily noise.',
  },
  ema: {
    label: 'EMA (20)',
    format: 'number' as const,
    definition: '20-day Exponential Moving Average — weighs recent trading days more heavily so it reacts faster to price shifts.',
  },
  rsi: {
    label: 'RSI (14)',
    format: 'number' as const,
    definition: '14-day Relative Strength Index (0–100) measuring recent buying vs. selling speed.',
  },
  macd: {
    label: 'MACD (12, 26)',
    format: 'number' as const,
    definition: 'Difference between the 12-session and 26-session exponential moving averages.',
  },
  annualized_volatility: {
    label: 'Annualized volatility',
    format: 'percent' as const,
    definition: 'Historical variation in daily returns, expressed on an annual scale.',
  },
}

export const RISK_DEFINITIONS = {
  annualized_volatility: TECHNICAL_DEFINITIONS.annualized_volatility,
  maximum_drawdown: {
    label: 'Maximum drawdown',
    format: 'percent' as const,
    definition: 'Largest observed drop from a historical peak to a subsequent trough during the selected window.',
  },
}

const numberFormatter = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 })
const percentFormatter = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 2 })

export function formatMetricValue(value: number | null | undefined, format: 'percent' | 'number'): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return format === 'percent' ? percentFormatter.format(value) : numberFormatter.format(value)
}

export function evaluateFundamentalBadge(key: string, value: number): MetricBadge | null {
  switch (key) {
    case 'revenue_growth':
    case 'operating_revenue_growth':
      if (value >= 0.1) return { label: 'Strong growth', tone: 'gain' }
      if (value === 0) return { label: 'Unchanged', tone: 'neutral' }
      if (value > 0) return { label: 'Modest growth', tone: 'neutral' }
      return { label: 'Shrinking sales', tone: 'loss' }

    case 'net_margin':
      if (value >= 0.15) return { label: 'High margin', tone: 'gain' }
      if (value >= 0.05) return { label: 'Healthy margin', tone: 'gain' }
      if (value >= 0) return { label: 'Thin margin', tone: 'warn' }
      return { label: 'Unprofitable', tone: 'loss' }

    case 'roe':
      if (value >= 0.15) return { label: 'Strong return', tone: 'gain' }
      if (value >= 0.08) return { label: 'Solid return', tone: 'neutral' }
      if (value >= 0) return { label: 'Modest return', tone: 'warn' }
      return { label: 'Negative return', tone: 'loss' }

    case 'debt_to_equity':
    case 'long_term_borrowings_to_equity':
      if (value <= 0.5) return { label: 'Low debt', tone: 'gain' }
      if (value <= 1.5) return { label: 'Moderate debt', tone: 'warn' }
      return { label: 'High leverage', tone: 'loss' }

    case 'price_to_annual_earnings':
      if (value < 15) return { label: 'Lower multiple', tone: 'gain' }
      if (value <= 30) return { label: 'Moderate multiple', tone: 'neutral' }
      return { label: 'High multiple', tone: 'warn' }

    case 'price_to_book':
      if (value < 1.5) return { label: 'Near book value', tone: 'gain' }
      if (value <= 4) return { label: 'Moderate multiple', tone: 'neutral' }
      return { label: 'Premium multiple', tone: 'warn' }

    default:
      return null
  }
}

export function evaluateVolatilityBadge(value: number): MetricBadge {
  if (value < 0.2) return { label: 'Calm (<20%)', tone: 'gain' }
  if (value <= 0.35) return { label: 'Moderate swings', tone: 'warn' }
  return { label: 'High swings', tone: 'loss' }
}

export function evaluateDrawdownBadge(value: number): MetricBadge {
  if (value > -0.15) return { label: 'Mild drop', tone: 'gain' }
  if (value >= -0.3) return { label: 'Notable drop', tone: 'warn' }
  return { label: 'Severe drop', tone: 'loss' }
}

export function evaluateTechnicalBadge(
  key: keyof typeof TECHNICAL_DEFINITIONS,
  value: number,
  latestClose?: number | null,
): MetricBadge {
  switch (key) {
    case 'sma':
    case 'ema':
      if (latestClose !== null && latestClose !== undefined && Number.isFinite(latestClose)) {
        if (latestClose > value) return { label: 'Price above avg', tone: 'gain' }
        if (latestClose < value) return { label: 'Price below avg', tone: 'warn' }
      }
      return { label: 'Reference', tone: 'neutral' }

    case 'rsi':
      if (value >= 70) return { label: 'Overbought (>70)', tone: 'warn' }
      if (value <= 30) return { label: 'Oversold (<30)', tone: 'warn' }
      return { label: 'Balanced (30–70)', tone: 'neutral' }

    case 'macd':
      if (value > 0) return { label: 'Positive momentum', tone: 'gain' }
      if (value < 0) return { label: 'Negative momentum', tone: 'loss' }
      return { label: 'Flat', tone: 'neutral' }

    case 'annualized_volatility':
      return evaluateVolatilityBadge(value)
  }
}

export function resolveCurrencyCode(currency?: string | null): string {
  const candidate = currency?.trim().toUpperCase()
  if (!candidate || candidate.length !== 3) return 'USD'
  try {
    new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: candidate,
      maximumFractionDigits: 0,
    }).format(1000)
    return candidate
  } catch {
    return 'USD'
  }
}

export function exampleStakeForCurrency(currency?: string | null): number {
  return resolveCurrencyCode(currency) === 'INR' ? 10000 : 1000
}

export function formatCurrencyExample(amount: number, currency?: string | null): string {
  const safeCurrency = resolveCurrencyCode(currency)
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency: safeCurrency,
    maximumFractionDigits: 0,
  }).format(amount)
}

export function formatDrawdownExample(maximumDrawdown: number, currency?: string | null): string {
  const stake = exampleStakeForCurrency(currency)
  const lossAmount = stake * Math.abs(maximumDrawdown)
  const remaining = stake - lossAmount
  return `Concrete example: A ${formatCurrencyExample(stake, currency)} investment at the peak would have fallen by ${formatCurrencyExample(lossAmount, currency)} to ${formatCurrencyExample(remaining, currency)} during the worst drop in this window.`
}

export function formatVolatilityExample(annualizedVolatility: number, currency?: string | null): string {
  const stake = exampleStakeForCurrency(currency)
  const swingAmount = stake * annualizedVolatility
  const pct = percentFormatter.format(annualizedVolatility)
  return `Concrete example: On a ${formatCurrencyExample(stake, currency)} investment, ${pct} annualized volatility represents typical 1-year swings of roughly ±${formatCurrencyExample(swingAmount, currency)} around the trend.`
}
