import type { QualityReport } from '../lib/types'

const STATUS: Record<
  QualityReport['status'],
  { label: string; stripe: string; text: string; bannerStyle: string }
> = {
  ok: {
    label: 'Passed',
    stripe: 'bg-gain',
    text: 'text-gain',
    bannerStyle: 'border-gain/25 bg-gain-soft text-gain',
  },
  degraded: {
    label: 'Flagged',
    stripe: 'bg-warn',
    text: 'text-warn',
    bannerStyle: 'border-warn/30 bg-warn-soft text-warn',
  },
  failed: {
    label: 'Failed',
    stripe: 'bg-loss',
    text: 'text-loss',
    bannerStyle: 'border-loss/30 bg-loss-soft text-loss',
  },
}

const SEVERITY_DOT: Record<string, string> = {
  info: 'bg-faint',
  warning: 'bg-warn',
  error: 'bg-loss',
}

function formatDay(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

function describeCaveats(quality: QualityReport): string {
  const parts: string[] = []
  const hasStale = quality.findings.some(finding => finding.code === 'stale_data')
  if (hasStale) parts.push('stale prices')
  if (quality.rows_dropped > 0) {
    parts.push(`${quality.rows_dropped} dropped ${quality.rows_dropped === 1 ? 'row' : 'rows'}`)
  }
  if (quality.rows_quarantined > 0) {
    parts.push(
      `${quality.rows_quarantined} quarantined ${quality.rows_quarantined === 1 ? 'row' : 'rows'}`,
    )
  }
  if (quality.duplicates_removed > 0) {
    parts.push(
      `${quality.duplicates_removed} duplicate ${quality.duplicates_removed === 1 ? 'row' : 'rows'} removed`,
    )
  }
  const extraFinding = quality.findings.find(
    finding => finding.code !== 'stale_data' && (finding.severity === 'warning' || finding.severity === 'error'),
  )
  if (parts.length === 0 && extraFinding) {
    parts.push(extraFinding.message)
  }
  if (parts.length === 0) {
    parts.push('data validation warnings')
  }
  return parts.join(', ')
}

function buildTrustSummary(quality: QualityReport): string {
  if (quality.status === 'ok') {
    return `Trustworthy price history: All ${quality.rows_stored} trading sessions passed completeness and price-integrity checks.`
  }
  if (quality.status === 'degraded') {
    return `Use with extra care: ${quality.rows_stored} sessions loaded, with data caveats (${describeCaveats(quality)}).`
  }
  return 'Do not rely on these prices: Validation failed because no clean, usable price history could be verified.'
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-rule/60 py-2 last:border-b-0">
      <dt className="text-muted">{label}</dt>
      <dd className="tnum text-right font-medium text-ink">{value}</dd>
    </div>
  )
}

export function QualityPanel({ quality }: { quality: QualityReport }) {
  const status = STATUS[quality.status] ?? STATUS.failed
  const trustSummary = buildTrustSummary(quality)

  return (
    <section className="panel h-fit overflow-hidden">
      <div className="p-4">
        <header className="flex items-baseline justify-between gap-3">
          <h2 className="text-sm font-semibold text-ink">Data quality</h2>
          <span className={`flex items-center gap-1.5 text-xs font-medium ${status.text}`}>
            <span aria-hidden="true" className={`size-1.5 rounded-full ${status.stripe}`} />
            {status.label}
          </span>
        </header>

        <p className="tnum mt-1 text-xs text-faint">
          {formatDay(quality.window_start)} to {formatDay(quality.window_end)}
        </p>

        <p className={`mt-3 rounded-md border px-3 py-2.5 text-xs font-medium leading-relaxed ${status.bannerStyle}`}>
          {trustSummary}
        </p>

        <details className="mt-4 border-t border-rule pt-3">
          <summary className="cursor-pointer py-2 text-xs font-semibold text-ink">
            Validation audit details{quality.findings.length > 0 && ` (${quality.findings.length} findings)`}
          </summary>
          <dl className="mt-2 text-xs">
            <Row label="Provider" value={quality.provider} />
            <Row
              label="Rows kept"
              value={`${quality.rows_stored} of ${quality.rows_fetched}`}
            />
            <Row label="Dropped" value={String(quality.rows_dropped)} />
            <Row label="Quarantined" value={String(quality.rows_quarantined)} />
            <Row label="Duplicates removed" value={String(quality.duplicates_removed)} />
            <Row
              label="Checked"
              value={new Date(quality.created_at + 'Z').toLocaleString(undefined, {
                day: 'numeric',
                month: 'short',
                hour: '2-digit',
                minute: '2-digit',
              })}
            />
          </dl>

          {quality.findings.length > 0 && (
            <ul className="mt-4 space-y-2 border-t border-rule pt-4 text-xs leading-5">
              {quality.findings.map((finding) => (
                <li key={`${finding.code}:${finding.message}`} className="flex gap-2.5">
                  <span
                    aria-hidden="true"
                    className={`mt-1.5 size-1.5 shrink-0 rounded-full ${
                      SEVERITY_DOT[finding.severity] ?? 'bg-faint'
                    }`}
                  />
                  <span className="text-muted">
                    <span className="sr-only">{finding.severity}: </span>
                    {finding.message}
                    {finding.dates.length > 0 && (
                      <span className="tnum block text-faint">
                        {finding.dates.slice(0, 3).join(', ')}
                        {finding.dates.length > 3 ? ` and ${finding.dates.length - 3} more` : ''}
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </details>
      </div>
    </section>
  )
}
