import { useEffect, useId, useRef, useState } from 'react'

export interface BeforeYouInvestModalProps {
  variant?: 'strip' | 'button'
  className?: string
}

const GOOD_FOR = [
  'Exploring historical price trends, trading ranges, and past drawdowns over 1Y, 2Y, or 5Y windows.',
  'Reviewing annual profitability, leverage, and valuation ratios alongside same-sector peers.',
  'Reading dated, source-linked news headlines and checking automated data validation quality.',
  'Saving structured, source-attributed research briefs so you can revisit your notes later.',
]

const LIMITATIONS = [
  {
    title: 'No buy/sell advice',
    detail: 'This tool never tells you whether to buy, sell, or hold a stock, and it makes no price forecasts or target prices.',
  },
  {
    title: 'Annual fundamentals only',
    detail: 'Financial ratios come from annual statements — not quarterly earnings updates, intraday guidance revisions, or forward estimates.',
  },
  {
    title: 'No personal risk tolerance or diversification check',
    detail: 'It does not know your financial goals, time horizon, emergency cash needs, tax situation, or how a stock fits across your overall portfolio.',
  },
]

export function BeforeYouInvestModal({
  variant = 'strip',
  className = '',
}: BeforeYouInvestModalProps) {
  const [open, setOpen] = useState(false)
  const titleId = useId()
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusTimer = window.setTimeout(() => {
      closeRef.current?.focus()
    }, 0)

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        setOpen(false)
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('keydown', handleKeyDown)
      previousFocus?.focus()
    }
  }, [open])

  return (
    <>
      {variant === 'button' ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          className={`btn-quiet min-h-10 text-left ${className}`.trim()}
        >
          Before You Invest: How to Use This Tool
        </button>
      ) : (
        <section
          aria-label="Before you invest guidance"
          className={`flex flex-col items-start gap-2 border-t border-rule px-1 py-3 text-sm sm:flex-row sm:items-center sm:justify-between sm:gap-4 ${className}`.trim()}
        >
          <p className="min-w-0 text-muted">Research aid only. The guide covers data limits and what to verify before investing.</p>
          <button
            type="button"
            aria-haspopup="dialog"
            onClick={() => setOpen(true)}
            className="btn-quiet min-h-10 text-left font-semibold text-accent sm:shrink-0"
          >
            Before You Invest: How to Use This Tool
          </button>
        </section>
      )}

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            aria-hidden="true"
            onClick={() => setOpen(false)}
            className="fixed inset-0 bg-ink/45"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className="relative z-10 max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-rule bg-panel shadow-xl"
          >
            <div className="flex items-start justify-between gap-3 border-b border-rule px-5 py-4">
              <div>
                <h2 id={titleId} className="font-serif text-xl text-ink sm:text-2xl">
                  Before You Invest: How to Use This Tool
                </h2>
              </div>
              <button
                ref={closeRef}
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close guide"
                className="btn-quiet min-h-9 shrink-0"
              >
                Close
              </button>
            </div>

            <div className="space-y-5 px-5 py-5">
              <div className="rounded-lg border border-gain/25 bg-gain-soft p-4">
                <h3 className="text-sm font-semibold text-gain">What this tool IS good for</h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-ink">
                  {GOOD_FOR.map(item => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-lg border border-warn/30 bg-warn-soft p-4">
                <h3 className="text-sm font-semibold text-warn">
                  What this tool DOES NOT do (Important Limitations)
                </h3>
                <ul className="mt-2 space-y-2.5 text-sm leading-relaxed text-ink">
                  {LIMITATIONS.map(item => (
                    <li key={item.title} className="rounded-md border border-warn/20 bg-panel/80 p-3">
                      <p className="font-semibold text-ink">{item.title}</p>
                      <p className="mt-0.5 text-xs leading-relaxed text-muted">{item.detail}</p>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-lg border border-rule bg-paper p-4 text-xs leading-relaxed text-muted">
                <p className="font-semibold text-ink">Practical next step for beginners</p>
                <p className="mt-1">
                  Use this workspace to understand a company’s history, business ratios, and past price drops, then check up-to-date filings and ensure any position fits your emergency fund, diversification, and time horizon.
                </p>
              </div>
            </div>

            <div className="flex justify-end border-t border-rule px-5 py-3">
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="btn-primary min-h-10"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
