import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError, apiFetch } from '../lib/api'
import type { HealthStatus, Period, TaskProgress } from '../lib/types'

const POLL_MS = 1200

const SPECIALISTS = ['fundamental', 'technical', 'news', 'risk'] as const
type Specialist = (typeof SPECIALISTS)[number]

const TOPIC_PATTERNS: Record<Specialist, RegExp> = {
  fundamental:
    /\b(?:fundamentals?|valuation|financial statements?|revenue|profit\w*|margins?|cash flow|balance sheet|debt.to.equity|p\/e|eps|roe|roa)\b/i,
  technical:
    /\b(?:technicals?|price (?:trends?|action|momentum|history)|stock price|moving averages?|charts?|macd|rsi|sma|ema)\b/i,
  news: /\b(?:news|headlines?|announcements?|sentiment|press releases?|recent events?)\b/i,
  risk: /\b(?:risks?|volatil\w*|drawdowns?|downside|stress tests?)\b/i,
}

const FINANCE_FALLBACK = /\b(?:financ(?:e|es|ial\w*)|earnings)\b/i

const STARTER_CHIPS: { label: string; question: string }[] = [
  { label: 'All 4 analyses (Full overview)', question: '' },
  {
    label: 'Are revenue growth and profitability improving?',
    question: 'Are revenue growth and profitability improving?',
  },
  {
    label: 'What do price momentum, RSI, and MACD trends show?',
    question: 'What do price momentum, RSI, and MACD trends show?',
  },
  {
    label: 'What do recent news headlines and sentiment say?',
    question: 'What do recent news headlines and sentiment say?',
  },
  {
    label: 'How volatile is this stock and what is the worst drawdown?',
    question: 'How volatile is this stock and what is the worst drawdown?',
  },
  {
    label: 'Compare fundamentals, technicals, news, and risk signals',
    question: 'Compare fundamentals, technicals, news, and risk signals',
  },
]

function previewScope(question: string): { included: Specialist[]; skipped: Specialist[] } {
  const trimmed = question.trim()
  if (!trimmed) {
    return { included: [...SPECIALISTS], skipped: [] }
  }
  const matched = SPECIALISTS.filter(name => TOPIC_PATTERNS[name].test(trimmed))
  if (matched.length > 0) {
    return {
      included: matched,
      skipped: SPECIALISTS.filter(name => !matched.includes(name)),
    }
  }
  if (FINANCE_FALLBACK.test(trimmed)) {
    return {
      included: ['fundamental', 'technical'],
      skipped: ['news', 'risk'],
    }
  }
  return { included: [...SPECIALISTS], skipped: [] }
}

export function RunSavedReport({ instrumentId, period, onCreated }: {
  instrumentId: number
  period: Period
  onCreated: (reportId: number) => void
}) {
  const questionId = useId()
  const [question, setQuestion] = useState('')
  const [taskId, setTaskId] = useState<number | null>(null)
  const [paused, setPaused] = useState(false)
  const { waiting, seconds, backOff } = useRetryAfter()
  const [progress, setProgress] = useState<TaskProgress | null>(null)
  const [error, setError] = useState('')
  const [submittedPeriod, setSubmittedPeriod] = useState<Period>(period)
  const [starting, setStarting] = useState(false)
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const onCreatedRef = useRef(onCreated)
  useEffect(() => {
    onCreatedRef.current = onCreated
  }, [onCreated])

  useEffect(() => {
    let active = true
    apiFetch<HealthStatus>('/api/health')
      .then(data => {
        if (active) setHealth(data)
      })
      .catch(() => {
        // The server will identify the synthesis method on the saved report.
      })
    return () => {
      active = false
    }
  }, [])

  async function start() {
    if (starting || taskId !== null || waiting) return
    setSubmittedPeriod(period)
    setStarting(true)
    setError('')
    setProgress(null)
    try {
      const accepted = await apiFetch<{ task_id: number }>('/api/research', {
        method: 'POST',
        body: JSON.stringify({ instrument_id: instrumentId, period, question: question.trim() || null }),
      })
      setTaskId(accepted.task_id)
    } catch (caught) {
      backOff(caught)
      setError(caught instanceof ApiError ? caught.message
        : 'Could not confirm submission. Check Saved reports before trying again.')
    } finally {
      setStarting(false)
    }
  }

  useEffect(() => {
    if (taskId === null || paused) return
    const controller = new AbortController()
    const { signal } = controller
    let timer: number | null = null

    let failures = 0
    async function poll() {
      try {
        const task = await apiFetch<TaskProgress>(`/api/research/${taskId}`, { signal })
        if (signal.aborted) return
        failures = 0
        setError('')
        setProgress(task)
        if (task.status === 'completed' && task.report_id !== null) {
          onCreatedRef.current(task.report_id)
          return
        }
        if (task.status === 'failed') {
          setError(task.error ?? 'The saved report could not be completed.')
          setTaskId(null)
          return
        }
        timer = window.setTimeout(poll, document.hidden ? 10_000 : POLL_MS)
      } catch (caught) {
        if (signal.aborted) return
        const transient = !(caught instanceof ApiError) || caught.status >= 500 || caught.status === 429
        if (transient && failures < 3) {
          failures++
          const delay = caught instanceof ApiError && caught.retryAfterSeconds
            ? Math.max(caught.retryAfterSeconds * 1000, POLL_MS) : POLL_MS * failures
          setError(`Connection interrupted. Retrying the status check in ${Math.ceil(delay / 1000)}s…`)
          timer = window.setTimeout(poll, delay)
          return
        }
        if (transient) {
          backOff(caught)
          setPaused(true)
          setError('Status checks paused. The report may still be running.')
        } else {
          setError('Could not check progress. Look in Saved reports before starting another run.')
          setTaskId(null)
        }
      }
    }

    void poll()
    return () => {
      controller.abort()
      if (timer !== null) window.clearTimeout(timer)
    }
  }, [taskId, paused, backOff])

  const running = starting || taskId !== null
  const scope = useMemo(() => previewScope(question), [question])
  const skippedNote =
    progress?.scope_note ??
    (progress?.skipped_sections && progress.skipped_sections.length > 0
      ? `Skipped sections: ${progress.skipped_sections.join(', ')}.`
      : null)

  return (
    <section
      aria-labelledby="save-report-heading"
      className="border-y border-rule bg-paper/60 p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="save-report-heading" className="font-serif text-xl text-ink">
            Save a research report
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            Ask a question to focus the report. Find it later under Saved reports.
          </p>
        </div>
        <span className="rounded-md bg-paper px-2.5 py-1 text-xs font-medium text-muted">
          {running ? submittedPeriod : period} window
        </span>
      </div>

      {health?.report_ai_configured === false && (
        <div
          role="note"
          className="mt-3 text-xs leading-relaxed text-muted"
        >
          Reports use a summary built from the source evidence when AI narration is unavailable.
        </div>
      )}

      <form
        className="mt-4 flex flex-col gap-2.5 sm:flex-row sm:items-end"
        onSubmit={event => {
          event.preventDefault()
          void start()
        }}
      >
        <div className="min-w-0 flex-1">
          <label htmlFor={questionId} className="mb-1 block text-xs font-semibold text-ink">
            Research question <span className="font-normal text-muted">(optional — leave blank for all 4 analyses)</span>
          </label>
          <input
            id={questionId}
            type="text"
            className="field px-3"
            placeholder="e.g. What recent announcements has the company made?"
            maxLength={300}
            value={question}
            onChange={event => setQuestion(event.target.value)}
            disabled={running}
          />
        </div>
        {paused ? (
          <button type="button" className="btn-primary min-h-11 shrink-0" disabled={waiting}
            onClick={() => { setPaused(false); setError('') }}>
            {waiting ? `Retry in ${seconds}s` : 'Resume status checks'}
          </button>
        ) : (
          <button type="submit" className="btn-primary min-h-11 shrink-0" disabled={running || waiting}>
            {waiting ? `Retry in ${seconds}s` : running ? 'Saving report…' : 'Save research report'}
          </button>
        )}
      </form>

      <p className="mt-2.5 text-xs leading-relaxed text-muted">
        {scope.skipped.length === 0 ? (
          <>
            <span className="font-semibold text-ink">Scope preview:</span> Runs all 4 analyses ({scope.included.join(', ')}).
          </>
        ) : (
          <>
            <span className="font-semibold text-ink">Scope preview:</span> Focuses on{' '}
            <span className="font-medium text-ink">{scope.included.join(', ')}</span>. Skipped sections:{' '}
            <span className="font-medium text-warn">{scope.skipped.join(', ')}</span>. Clear the question to run all 4 analyses.
          </>
        )}
      </p>

      <details className="mt-3">
        <summary className="min-h-9 cursor-pointer py-1.5 text-sm font-semibold text-accent">Example questions</summary>
        <div role="group" aria-label="Starter questions" className="mt-2 flex flex-wrap gap-2">
          {STARTER_CHIPS.map(chip => {
            const active = question.trim() === chip.question
            return (
              <button
                key={chip.label}
                type="button"
                disabled={running}
                aria-pressed={active}
                onClick={() => setQuestion(chip.question)}
                className={`min-h-9 rounded-full border px-3 py-1 text-xs font-medium transition-colors disabled:opacity-60 ${
                  active
                    ? 'border-accent bg-accent-soft text-accent'
                    : 'border-rule bg-paper text-ink hover:border-accent/40 hover:bg-accent-soft/50'
                }`}
              >
                {chip.label}
              </button>
            )
          })}
        </div>
      </details>

      {progress && progress.status !== 'completed' && progress.status !== 'failed' && (() => {
        const completedCount = progress.agents.filter(agent => agent.status === 'completed' || agent.status === 'failed').length
        const totalCount = progress.agents.length
        const pct = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0

        return (
          <div className="mt-3 rounded-lg border border-rule bg-paper px-3.5 py-3 text-xs">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="font-semibold text-ink">Generating saved report</span>
              <span className="tnum text-muted">
                {totalCount > 0 ? `${completedCount} of ${totalCount} complete` : 'Queued…'}
              </span>
            </div>
            <div aria-hidden="true" className="mb-2.5 h-1.5 w-full overflow-hidden rounded-full bg-rule">
              <div
                className="h-full rounded-full bg-accent transition-all duration-300"
                style={{ width: `${Math.max(8, pct)}%` }}
              />
            </div>
            {skippedNote && (
              <p className="mb-2 rounded border border-warn/30 bg-warn-soft px-2.5 py-1.5 font-medium text-warn">
                {skippedNote}
              </p>
            )}
            <ul aria-label="Report progress" aria-live="polite" className="grid gap-1.5 text-ink sm:grid-cols-2">
              {progress.agents.map(agent => {
                const isUnavailable = agent.quality === 'unavailable' && agent.status === 'completed'
                const dotColor = agent.status === 'failed'
                  ? 'bg-loss'
                  : isUnavailable
                    ? 'bg-warn'
                    : agent.status === 'completed'
                      ? 'bg-gain'
                      : 'bg-accent animate-pulse motion-reduce:animate-none'

                return (
                  <li key={agent.agent} className="flex items-center gap-2 rounded-md border border-rule/70 bg-panel px-2.5 py-1.5">
                    <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dotColor}`} />
                    <span className="min-w-0 flex-1">
                      <span className="font-medium capitalize">{agent.agent}</span>{' '}
                      <span className="text-muted">
                        {isUnavailable ? 'unavailable' : agent.status}
                        {agent.attempts > 1 && ` (attempt ${agent.attempts})`}
                      </span>
                      {agent.error && <span className="text-loss">{' · '}{agent.error}</span>}
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })()}

      {error && <p role="alert" className="form-error mt-3 text-xs leading-snug">{error}</p>}
    </section>
  )
}
