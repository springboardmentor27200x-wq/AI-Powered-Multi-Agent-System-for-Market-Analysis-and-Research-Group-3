import { formatMetricValue, FUNDAMENTAL_METRICS, TECHNICAL_DEFINITIONS } from './investingMetrics'
import { sourceHref } from './reportSources'
import type { ReportMetrics, ResearchSource, SavedEvidence, SavedReport, SectorBenchmark } from './types'

// Questions, provider headlines and model output are plain text, never Markdown.
function plain(value: string): string {
  return value.trim().replace(/\s+/g, ' ').replace(/[\\`*_[\]<>|~#]/g, '\\$&')
}

function sourceLine(source: ResearchSource): string {
  const url = sourceHref(source)?.replaceAll('(', '%28').replaceAll(')', '%29')
  const title = plain(source.title)
  return [
    url ? `[${title}](${url})` : title,
    source.publisher && plain(source.publisher),
    source.published_at && `Published ${plain(source.published_at)}`,
    source.updated_at && `Updated ${plain(source.updated_at)}`,
    `Retrieved ${plain(source.retrieved_at)}`,
  ].filter(Boolean).join(' · ')
}

function percent(value: number | null) {
  return formatMetricValue(value, 'percent')
}

function peerTable(benchmark: SectorBenchmark): string[] {
  if (!benchmark.peers.length) {
    return ['', `No comparable peers were available for ${plain(benchmark.sector)}.`]
  }
  const row = (cells: (number | string | null)[]) =>
    `| ${cells.map(cell => typeof cell === 'number' ? formatMetricValue(cell, 'number') : cell ?? '—').join(' | ')} |`
  return [
    '', `### Sector comparison · ${plain(benchmark.sector)}`, '',
    '| Company | Year ended | Growth | Net margin | ROE | Debt / equity | P/E | P/B |',
    '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |',
    ...benchmark.peers.map(peer => row([
      `${plain(peer.symbol)} (${plain(peer.exchange)})`, peer.fiscal_year_end,
      percent(peer.revenue_growth), percent(peer.net_margin), percent(peer.roe),
      peer.debt_to_equity, peer.price_to_annual_earnings, peer.price_to_book,
    ])),
    row([
      '**Peer median**', '—', percent(benchmark.median_revenue_growth),
      percent(benchmark.median_net_margin), percent(benchmark.median_roe),
      benchmark.median_debt_to_equity, benchmark.median_pe, benchmark.median_pb,
    ]),
    '', ...benchmark.sources.map(source => `- ${sourceLine(source)}`),
  ]
}

function metricLines({ fundamentals, technical, risk, news }: ReportMetrics): string[] {
  const lines: string[] = []
  if (fundamentals) {
    lines.push('', `### Fundamentals${fundamentals.fiscal_year_end ? ` · FY ended ${fundamentals.fiscal_year_end}` : ''}`, '')
    for (const { key, label, format } of FUNDAMENTAL_METRICS) {
      const value = fundamentals.ratios[key]
      if (value !== undefined) lines.push(`- ${label} · ${formatMetricValue(value, format)}`)
    }
    if (fundamentals.sector_benchmark) lines.push(...peerTable(fundamentals.sector_benchmark))
  }
  if (technical) {
    lines.push('', `### Technical indicators${technical.as_of ? ` · ${technical.as_of}` : ''}`, '')
    if (technical.trend) lines.push(`- Trend · ${plain(technical.trend)}`)
    if (technical.latest_close != null) lines.push(`- Adjusted close · ${formatMetricValue(technical.latest_close, 'number')}`)
    for (const key of Object.keys(TECHNICAL_DEFINITIONS) as (keyof typeof TECHNICAL_DEFINITIONS)[]) {
      const { label, format } = TECHNICAL_DEFINITIONS[key]
      if (technical[key] != null) lines.push(`- ${label} · ${formatMetricValue(technical[key], format)}`)
    }
    if (technical.macd_signal != null) lines.push(`- MACD signal · ${formatMetricValue(technical.macd_signal, 'number')}`)
    if (technical.macd_histogram != null) lines.push(`- MACD histogram · ${formatMetricValue(technical.macd_histogram, 'number')}`)
  }
  if (risk) {
    lines.push('', '### Risk', '', `- Annualized volatility · ${percent(risk.annualized_volatility)}`,
      `- Maximum drawdown · ${percent(risk.maximum_drawdown)}`)
  }
  if (news) {
    lines.push('', '### News sentiment', '',
      `${news.total} ${news.total === 1 ? 'headline' : 'headlines'} · ${news.positive} positive · ${news.negative} negative · ${news.neutral} neutral`)
  }
  return lines
}

const sections: Record<SavedEvidence['section'], string> = {
  overview: 'Company overview',
  fundamental: 'Fundamentals',
  technical: 'Technical indicators',
  news: 'News and sentiment',
  risk: 'Risk',
  conflicts: 'Conflicting findings',
}

export function reportMarkdown(report: SavedReport): string {
  const { content: c } = report
  const deterministic = c.synthesis_mode === 'deterministic' || c.model === 'deterministic-fallback'
  const lines = [
    `# ${plain(c.ticker)} · ${plain(c.company)}`, '',
    [c.overview?.exchange, c.overview?.currency, c.overview?.sector, `${c.period} window`]
      .filter(value => value != null).map(plain).join(' · '),
    '',
    `- Report ${report.report_id} · Task ${report.task_id} · Saved ${plain(report.created_at)}`,
    '- Prices and findings reflect the data available when this report was generated.',
    `- Synthesis · ${plain(c.model)}`,
  ]
  if (c.question) lines.push('', `**Research question** — ${plain(c.question)}`)
  if (c.scope_note) lines.push('', plain(c.scope_note))
  else if (c.skipped_sections?.length) lines.push('', `Skipped sections — ${c.skipped_sections.map(plain).join(', ')}`)
  if (c.fallback_reason) lines.push('', plain(c.fallback_reason))
  lines.push('', deterministic ? '## Deterministic summary' : '## AI interpretations', '')
  for (const item of c.interpretations) {
    const refs = item.evidence_ids.map(id => `[E${id}](#evidence-${id})`)
    lines.push(`- ${plain(item.text)} ${refs.join(' ')}`)
  }

  lines.push('', '## Quality and limitations', '')
  for (const [name, status] of Object.entries(c.quality)) {
    lines.push(`- **${plain(name)}** · ${status}`)
  }
  for (const [name, messages] of Object.entries(c.limitations)) {
    for (const message of messages) lines.push(`- ${plain(name)} · ${plain(message)}`)
  }
  if (c.metrics) lines.push('', '## Calculated metrics', ...metricLines(c.metrics))
  lines.push('', '## Evidence')
  for (const [section, title] of Object.entries(sections)) {
    const entries = Object.entries(c.evidence).filter(([, item]) => item.section === section)
    if (!entries.length) continue
    lines.push('', `### ${title}`)
    for (const [id, item] of entries) {
      const refs = item.source_ids.map(source => `[S${source}](#source-${source})`)
      lines.push('', `#### Evidence ${id}`, '',
        `**${item.kind === 'fact' ? 'Fact' : 'Calculated metric'}** — ${plain(item.text)} ${refs.join(' ')}`)
    }
  }
  lines.push('', '## Sources')
  for (const [id, source] of Object.entries(c.sources)) {
    lines.push('', `### Source ${id}`, '', sourceLine(source))
  }
  lines.push('', '---', '', 'For educational research only. This report does not provide investment advice.', '')
  return lines.join('\n')
}

export function downloadMarkdown(report: SavedReport) {
  const blob = new Blob([reportMarkdown(report)], { type: 'text/markdown;charset=utf-8' })
  const link = document.createElement('a')
  const ticker = report.content.ticker.replace(/[^a-z0-9.-]/gi, '_')
  link.download = `${ticker}-${report.content.period}-report-${report.report_id}.md`
  link.href = URL.createObjectURL(blob)
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
