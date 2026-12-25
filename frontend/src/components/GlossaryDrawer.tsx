import { useEffect, useId, useMemo, useRef, useState } from 'react'

type GlossaryCategory =
  | 'Investing Basics'
  | 'Fundamentals'
  | 'Technical Indicators'
  | 'Risk & Data Quality'

interface GlossaryItem {
  term: string
  category: GlossaryCategory
  summary: string
  howToRead: string
}

const CATEGORIES: GlossaryCategory[] = [
  'Investing Basics',
  'Fundamentals',
  'Technical Indicators',
  'Risk & Data Quality',
]

const CATEGORY_PILLS: { value: GlossaryCategory | 'All'; label: string }[] = [
  { value: 'All', label: 'All' },
  { value: 'Investing Basics', label: 'Basics' },
  { value: 'Fundamentals', label: 'Company ratios' },
  { value: 'Technical Indicators', label: 'Indicators' },
  { value: 'Risk & Data Quality', label: 'Risk & quality' },
]

const GLOSSARY_ITEMS: GlossaryItem[] = [
  {
    term: 'Stock / Equity Share',
    category: 'Investing Basics',
    summary: 'A small slice of ownership in a public company.',
    howToRead: 'Over long periods, stock prices tend to follow business profits, though short-term prices swing with news and market mood.',
  },
  {
    term: 'Ticker & Exchange',
    category: 'Investing Basics',
    summary: 'The short symbol (like AAPL or RELIANCE) and the marketplace where shares trade (like NASDAQ or NSE).',
    howToRead: 'Prices and financial figures are shown in the local currency of the listing exchange (USD for US stocks, INR for Indian stocks).',
  },
  {
    term: 'Close date and retrieval time',
    category: 'Investing Basics',
    summary: 'The close date is the trading day for a price. Retrieval time tells you when the provider returned the data.',
    howToRead: 'A recent retrieval can still contain older prices, especially on weekends and exchange holidays.',
  },
  {
    term: 'Total Period Return & Position in Range',
    category: 'Investing Basics',
    summary: 'How much the price changed from the start to the end of the selected window, and where the latest price sits between the window low and high.',
    howToRead: 'Near 100% means the stock is trading close to its highest price in that window; near 0% means close to its lowest.',
  },
  {
    term: 'Raw Close vs. Adjusted Close',
    category: 'Investing Basics',
    summary: 'Raw close is the actual trading price at market close; adjusted close adjusts older prices for stock splits and dividends.',
    howToRead: 'Price charts show raw closes so prices match what traders saw on the day, while technical indicators and risk math use adjusted closes for fair comparisons over time.',
  },
  {
    term: 'Revenue Growth',
    category: 'Fundamentals',
    summary: 'How much total (or core operating) sales changed compared to the previous fiscal year.',
    howToRead: 'Steady positive growth suggests rising customer demand; shrinking sales can signal competition or a slowdown.',
  },
  {
    term: 'Net Margin',
    category: 'Fundamentals',
    summary: 'Share of every dollar or rupee of sales kept as net profit after all expenses and taxes.',
    howToRead: 'Higher margins give a business more cushion during downturns. Compare margins against companies in the same sector.',
  },
  {
    term: 'Return on Equity (ROE)',
    category: 'Fundamentals',
    summary: 'Annual net profit divided by shareholders’ equity — how efficiently owner capital generates profit.',
    howToRead: 'Consistent double-digit ROE often points to a strong business model, though very high debt can artificially boost ROE.',
  },
  {
    term: 'Debt-to-Equity Ratio',
    category: 'Fundamentals',
    summary: 'Total borrowed money compared to shareholders’ equity.',
    howToRead: 'Lower values mean less reliance on borrowing. Heavy debt can squeeze profits when interest rates rise or sales dip.',
  },
  {
    term: 'Price-to-Earnings (P/E)',
    category: 'Fundamentals',
    summary: 'How many years of current annual earnings the stock price represents.',
    howToRead: 'A higher P/E means investors are paying more for each unit of profit, usually expecting faster future growth.',
  },
  {
    term: 'Price-to-Book (P/B)',
    category: 'Fundamentals',
    summary: 'Market price compared to the company’s accounting net assets (book value).',
    howToRead: 'Useful for banks and asset-heavy businesses; tech and brand-heavy firms often trade well above book value.',
  },
  {
    term: 'Sector Median & Peer Benchmark',
    category: 'Fundamentals',
    summary: 'The middle ratio value across active companies in the same industry sector.',
    howToRead: 'Comparing a company to same-sector peers avoids misleading cross-industry comparisons (for example, banks vs. software firms).',
  },
  {
    term: 'SMA (20-day Simple Moving Average)',
    category: 'Technical Indicators',
    summary: 'The average closing price over the last 20 trading sessions, giving equal weight to each day.',
    howToRead: 'Smooths out daily noise. Price staying above the 20-day SMA generally reflects an upward short-term trend.',
  },
  {
    term: 'EMA (20-day Exponential Moving Average)',
    category: 'Technical Indicators',
    summary: 'A 20-day moving average that puts extra weight on the most recent trading days.',
    howToRead: 'Reacts faster than the SMA to sudden price turns, helping highlight recent momentum shifts earlier.',
  },
  {
    term: 'RSI (14-day Relative Strength Index)',
    category: 'Technical Indicators',
    summary: 'A 0–100 momentum score comparing recent up-days against recent down-days.',
    howToRead: 'Above 70 suggests the stock rose quickly and may be stretched (overbought); below 30 suggests heavy recent selling (oversold); 30–70 is balanced.',
  },
  {
    term: 'MACD (12, 26)',
    category: 'Technical Indicators',
    summary: 'Tracks the gap between a fast (12-day) and slow (26-day) moving average to gauge momentum.',
    howToRead: 'Positive values (or MACD rising above its signal line) point to strengthening upward momentum; negative values suggest downward momentum.',
  },
  {
    term: 'Annualized Volatility',
    category: 'Risk & Data Quality',
    summary: 'Typical yearly percentage swing around the stock’s trend based on daily price moves.',
    howToRead: 'Under 20% is relatively calm for a single stock; above 35% means large, bumpy swings that require patience.',
  },
  {
    term: 'Maximum Drawdown',
    category: 'Risk & Data Quality',
    summary: 'The largest percentage drop from a past peak to a subsequent low within the selected window.',
    howToRead: 'Shows how severe a downturn actually felt for an investor who bought at the worst moment in that period.',
  },
  {
    term: 'Conflicting / Diverging Signals',
    category: 'Risk & Data Quality',
    summary: 'When fundamentals, price trends, and news headlines point in different directions.',
    howToRead: 'This is normal: annual filings look backward, price trends reflect near-term trading, and news reacts to headlines. Check why they differ before deciding.',
  },
  {
    term: 'Data Quality Status (OK / Degraded / Failed)',
    category: 'Risk & Data Quality',
    summary: 'Automated checks verifying that price history is complete, non-negative, and timely.',
    howToRead: 'Degraded or stale flags mean some rows were cleaned or outdated — inspect the validation details before relying on numbers.',
  },
]

export interface GlossaryDrawerProps {
  open: boolean
  onClose: () => void
}

export function GlossaryDrawer({ open, onClose }: GlossaryDrawerProps) {
  const [query, setQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<GlossaryCategory | 'All'>('All')
  const titleId = useId()
  const searchId = useId()
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusTimer = window.setTimeout(() => {
      inputRef.current?.focus()
    }, 0)

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('keydown', handleKeyDown)
      previousFocus?.focus()
    }
  }, [open, onClose])

  const filteredByCategory = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    const matching = GLOSSARY_ITEMS.filter(item => {
      if (selectedCategory !== 'All' && item.category !== selectedCategory) return false
      if (!normalized) return true
      return (
        item.term.toLowerCase().includes(normalized)
        || item.summary.toLowerCase().includes(normalized)
        || item.howToRead.toLowerCase().includes(normalized)
        || item.category.toLowerCase().includes(normalized)
      )
    })

    return CATEGORIES.map(category => ({
      category,
      items: matching.filter(item => item.category === category),
    })).filter(group => group.items.length > 0)
  }, [query, selectedCategory])

  const totalMatching = useMemo(
    () => filteredByCategory.reduce((sum, group) => sum + group.items.length, 0),
    [filteredByCategory],
  )

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-ink/40 transition-opacity"
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-rule bg-panel shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-rule px-5 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-accent">Investing 101</p>
            <h2 id={titleId} className="mt-0.5 font-serif text-xl text-ink">
              Plain-English Glossary
            </h2>
            <p className="mt-1 text-xs text-muted">
              Plain-English definitions for the ratios, indicators, and risk stats shown in this tool.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close glossary"
            className="btn-quiet min-h-9 shrink-0 px-3"
          >
            Close
          </button>
        </div>

        <div className="space-y-2.5 border-b border-rule bg-paper/70 px-5 py-3">
          <label htmlFor={searchId} className="sr-only">
            Filter glossary terms
          </label>
          <div className="flex items-center gap-2">
            <input
              id={searchId}
              ref={inputRef}
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="Search terms (e.g. P/E, RSI, drawdown, margin)…"
              className="field px-3 py-2"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="btn-quiet min-h-11 shrink-0"
              >
                Clear
              </button>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div role="group" aria-label="Glossary categories" className="flex flex-wrap gap-1.5">
              {CATEGORY_PILLS.map(({ value, label }) => {
                const active = selectedCategory === value
                return (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedCategory(value)}
                    className={`rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                      active
                        ? 'border-accent bg-accent-soft text-accent'
                        : 'border-rule bg-panel text-muted hover:border-accent/40 hover:text-ink'
                    }`}
                  >
                    {label}
                  </button>
                )
              })}
            </div>
            <span className="tnum text-xs text-muted">
              {totalMatching} {totalMatching === 1 ? 'term' : 'terms'}
            </span>
          </div>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
          {filteredByCategory.length === 0 ? (
            <div className="space-y-3 rounded-lg border border-rule bg-paper p-4 text-sm text-muted">
              <p>
                {selectedCategory === 'All'
                  ? `No glossary terms match “${query.trim()}”. Try searching for margin, RSI, volatility, or P/E.`
                  : `No terms in ${selectedCategory} match “${query.trim()}”.`}
              </p>
              {selectedCategory !== 'All' && (
                <button
                  type="button"
                  onClick={() => setSelectedCategory('All')}
                  className="btn-quiet min-h-9"
                >
                  Show all categories
                </button>
              )}
            </div>
          ) : (
            filteredByCategory.map(group => (
              <section key={group.category} aria-label={group.category}>
                <h3 className="border-b border-rule pb-1.5 text-xs font-semibold uppercase tracking-wide text-accent">
                  {group.category}
                </h3>
                <dl className="mt-3 space-y-3">
                  {group.items.map(item => (
                    <div key={item.term} className="rounded-lg border border-rule bg-paper p-3.5">
                      <dt className="text-sm font-semibold text-ink">{item.term}</dt>
                      <dd className="mt-1 text-sm leading-relaxed text-ink">{item.summary}</dd>
                      <dd className="mt-1.5 text-xs leading-relaxed text-muted">
                        <span className="font-semibold text-ink">How to read it:</span> {item.howToRead}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))
          )}
        </div>
      </aside>
    </div>
  )
}
