import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../lib/api'
import { reportMarkdown } from '../lib/reportMarkdown'
import type { SavedReport } from '../lib/types'
import { Report } from './Report'

vi.mock('../lib/api', async importOriginal => {
  const actual = await importOriginal<typeof import('../lib/api')>()
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

const mockApiFetch = vi.mocked(apiFetch)

const FULL_REPORT: SavedReport = {
  report_id: 12,
  task_id: 7,
  created_at: '2025-05-01T12:00:00Z',
  content: {
    overview: {
      id: 2,
      symbol: 'RELIANCE',
      name: 'Reliance Industries Ltd.',
      exchange: 'NSE',
      market: 'IN',
      currency: 'INR',
      display: 'RELIANCE · Reliance Industries Ltd. (NSE)',
      timezone: 'Asia/Kolkata',
      sector: 'Energy',
      provider_symbol: 'RELIANCE.NS',
      is_active: true,
    },
    quality: {
      fundamental: 'success',
      technical: 'success',
      risk: 'success',
    },
    company: 'Reliance Industries Ltd.',
    ticker: 'RELIANCE',
    period: '2Y',
    question: 'Check fundamentals and risk',
    provider_mode: 'live',
    model: 'deterministic-fallback',
    synthesis_mode: 'deterministic',
    fallback_reason: 'AI synthesis is unavailable because GEMINI_API_KEY is not set. Showing a deterministic summary built directly from verified evidence.',
    skipped_sections: ['news'],
    scope_note: 'Focused on fundamental, technical, risk based on your question. Skipped sections: news.',
    metrics: {
      fundamentals: {
        ratios: {
          revenue_growth: 0.12,
          net_margin: 0.08,
          debt_to_equity: 0.45,
        },
        fiscal_year_end: '2024-03-31',
        currency: 'INR',
        peer_symbol: 'ONGC',
        peer_margin: 0.09,
        sector_benchmark: {
          sector: 'Energy',
          peer_count: 1,
          median_net_margin: 0.09,
          median_revenue_growth: 0.07,
          median_roe: 0.12,
          median_debt_to_equity: 0.4,
          median_pe: 14,
          median_pb: 1.8,
          peers: [
            {
              symbol: 'ONGC',
              name: 'Oil & Natural Gas Corp.',
              exchange: 'NSE',
              market: 'IN',
              fiscal_year_end: '2024-03-31',
              net_margin: 0.09,
              revenue_growth: 0.07,
              roe: 0.12,
              debt_to_equity: 0.4,
              price_to_annual_earnings: 14,
              price_to_book: 1.8,
            },
          ],
          sources: [],
        },
      },
      technical: {
        as_of: '2025-05-01',
        sma: 2450,
        ema: 2475,
        rsi: 55,
        macd: -12.4,
        macd_signal: -8.1,
        macd_histogram: -4.3,
        annualized_volatility: 0.25,
        latest_close: null,
        trend: 'Downward',
      },
      risk: {
        annualized_volatility: 0.25,
        maximum_drawdown: -0.18,
        currency: 'INR',
      },
      news: {
        total: 4,
        positive: 2,
        negative: 1,
        neutral: 1,
      },
    },
    evidence: {
      '1': {
        section: 'fundamental',
        kind: 'calculated_metric',
        text: 'revenue_growth = 0.12 (2024-03-31)',
        source_ids: [1],
      },
    },
    limitations: {},
    sources: {
      '1': {
        title: 'Annual Filing',
        url: 'https://example.com/filing',
        publisher: 'NSE',
        published_at: null,
        updated_at: null,
        retrieved_at: '2025-05-01T12:00:00Z',
      },
    },
    interpretations: [
      {
        text: 'Fundamental filings indicate that annual sales expanded and net margin remained positive.',
        evidence_ids: [1],
      },
    ],
  },
}

describe('Report page', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('renders Before You Invest guidance, deterministic banner, scope banner, verified numeric cards, Reference SMA/EMA fallback, INR risk examples, and peer table', async () => {
    mockApiFetch.mockResolvedValueOnce(FULL_REPORT)

    render(
      <MemoryRouter initialEntries={['/reports/12']}>
        <Routes>
          <Route path="/reports/:reportId" element={<Report />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { name: /RELIANCE · Reliance Industries Ltd\./i })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Download Markdown' })).toBeTruthy()
    expect(screen.getByText(/^Retrieved /).getAttribute('dateTime')).toBe('2025-05-01T12:00:00Z')
    expect(screen.getByRole('button', { name: 'Before You Invest: How to Use This Tool' })).toBeTruthy()
    expect(screen.getByText(/Generated from the cited evidence without AI/i)).toBeTruthy()
    expect(screen.getByText(/Saved reports reflect the data available/)).toBeTruthy()
    expect(screen.getByText(/Skipped sections: news/i)).toBeTruthy()

    // Calculated metrics
    expect(screen.getByRole('heading', { name: 'Calculated metrics' })).toBeTruthy()
    expect(screen.getByText('Strong growth')).toBeTruthy()
    expect(screen.getByText('Healthy margin')).toBeTruthy()
    // SMA/EMA without latest_close falls back to Reference
    expect(screen.getAllByText('Reference')).toHaveLength(2)
    expect(screen.getByText('Negative momentum')).toBeTruthy()
    expect(screen.getByText('Notable drop')).toBeTruthy()
    expect(screen.getByText(/Concrete example: A .*10,000 investment at the peak/i)).toBeTruthy()
    expect(screen.getByText('4 headlines')).toBeTruthy()

    // Peer comparison table
    expect(screen.getByText(/Sector peer comparison · Energy/i)).toBeTruthy()
    expect(screen.getByText('ONGC')).toBeTruthy()
  })

  it('handles older saved reports missing structured metrics gracefully', async () => {
    const legacyReport: SavedReport = {
      ...FULL_REPORT,
      content: {
        ...FULL_REPORT.content,
        model: 'gemini-2.5-flash',
        synthesis_mode: 'ai',
        fallback_reason: null,
        skipped_sections: [],
        scope_note: null,
        metrics: null,
      },
    }
    mockApiFetch.mockResolvedValueOnce(legacyReport)

    render(
      <MemoryRouter initialEntries={['/reports/12']}>
        <Routes>
          <Route path="/reports/:reportId" element={<Report />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText(/Structured metric cards are unavailable for this report/i)).toBeTruthy()
    expect(screen.queryByText(/Generated from the cited evidence without AI/i)).toBeNull()
  })
})

describe('Markdown export', () => {
  it('retains scope, synthesis method, financial context and both levels of citation', () => {
    const result = reportMarkdown(FULL_REPORT)
    expect(result).toContain('NSE · INR · Energy · 2Y window')
    expect(result).toContain('Check fundamentals and risk')
    expect(result).toContain('Skipped sections: news')
    expect(result).toContain('## Deterministic summary')
    expect(result).toContain('Prices and findings reflect the data available')
    expect(result).toContain('Revenue growth · 12%')
    expect(result).toContain('ONGC (NSE) | 2024-03-31')
    expect(result).toContain('MACD (12, 26) · -12.4')
    expect(result).toContain('Maximum drawdown · -18%')
    expect(result).toContain('4 headlines · 2 positive · 1 negative · 1 neutral')
    expect(result).toContain('positive. [E1](#evidence-1)')
    expect(result).toContain('#### Evidence 1')
    expect(result).toContain('0.12 (2024-03-31) [S1](#source-1)')
    expect(result).toContain('### Source 1')
    expect(result).toContain('[Annual Filing](https://example.com/filing)')
    expect(result).toContain('Retrieved 2025-05-01T12:00:00Z')
  })

  it('explains a missing peer group and formats a single news item', () => {
    const report = structuredClone(FULL_REPORT)
    const metrics = report.content.metrics!
    metrics.fundamentals!.sector_benchmark!.peers = []
    metrics.fundamentals!.sector_benchmark!.peer_count = 0
    metrics.news = { total: 1, positive: 0, negative: 1, neutral: 0 }
    const result = reportMarkdown(report)
    expect(result).toContain('No comparable peers were available for Energy.')
    expect(result).not.toContain('Peer median')
    expect(result).toContain('1 headline · 0 positive · 1 negative · 0 neutral')
  })

  it('exports older partial reports without injecting links or markup from user and provider text', () => {
    const result = reportMarkdown({
      ...FULL_REPORT,
      content: {
        ...FULL_REPORT.content,
        synthesis_mode: 'ai',
        model: 'gemini',
        metrics: null,
        fallback_reason: null,
        limitations: { risk: ['Short history'] },
        question: 'Why?\n# Extra heading\n![image](https://example.com/track)',
        sources: {
          1: { ...FULL_REPORT.content.sources[1], url: 'javascript:alert(1)' },
          2: { ...FULL_REPORT.content.sources[1], url: 'https://example.org/demo' },
        },
      },
    })
    expect(result).toContain('## AI interpretations')
    expect(result).toContain('Short history')
    expect(result).not.toContain('## Calculated metrics')
    expect(result).not.toContain('\n# Extra heading')
    expect(result).not.toContain('![image]')
    expect(result).not.toContain('javascript:')
    expect(result).not.toContain('example.org')
  })
})
