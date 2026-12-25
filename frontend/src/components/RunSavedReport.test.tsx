import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../lib/api'
import { RunSavedReport } from './RunSavedReport'

vi.mock('../lib/api', async importOriginal => {
  const actual = await importOriginal<typeof import('../lib/api')>()
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

const mockApiFetch = vi.mocked(apiFetch)

describe('RunSavedReport', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('renders visible panel, surfaces AI-unconfigured warning, starter chips, and scope preview', async () => {
    mockApiFetch.mockResolvedValueOnce({
      status: 'ok',
      version: '0.1.0',
      database: 'ok',
      provider_mode: 'live',
      report_ai_configured: false,
    })

    const onCreated = vi.fn()
    render(<RunSavedReport instrumentId={1} period="2Y" onCreated={onCreated} />)

    expect(
      screen.getByText(/Ask a question to focus the report\./i),
    ).toBeTruthy()

    expect(
      await screen.findByText(/Reports use a summary built from the source evidence/i),
    ).toBeTruthy()

    expect(screen.getByText(/Runs all 4 analyses \(fundamental, technical, news, risk\)\./i)).toBeTruthy()

    // Click news starter chip
    fireEvent.click(screen.getByText('Example questions'))
    fireEvent.click(screen.getByRole('button', { name: 'What do recent news headlines and sentiment say?' }))
    const input = screen.getByLabelText(/Research question/i) as HTMLInputElement
    expect(input.value).toBe('What do recent news headlines and sentiment say?')
    expect(screen.getByText(/Focuses on/i).textContent).toContain('news')
    expect(screen.getByText(/Skipped sections:/i).textContent).toContain('fundamental, technical, risk')

    // Test finance fallback rule matching supervisor.py:56
    fireEvent.change(input, { target: { value: 'How are recent earnings?' } })
    const scopeLine = screen.getByText(/Scope preview:/i).closest('p')
    expect(scopeLine?.textContent).toContain('fundamental, technical')
    expect(scopeLine?.textContent).toContain('news, risk')

    // Click full overview chip to reset
    fireEvent.click(screen.getByRole('button', { name: 'All 4 analyses (Full overview)' }))
    expect(input.value).toBe('')
    expect(screen.getByText(/Runs all 4 analyses/i)).toBeTruthy()
  })

  it('submits report, surfaces skipped_sections/scope_note during polling, and calls onCreated', async () => {
    mockApiFetch
      .mockResolvedValueOnce({
        status: 'ok',
        version: '0.1.0',
        database: 'ok',
        provider_mode: 'live',
        report_ai_configured: true,
      })
      .mockResolvedValueOnce({ task_id: 42 })
      .mockResolvedValueOnce({
        task_id: 42,
        status: 'running',
        agents: [{ agent: 'news', status: 'running', quality: null, attempts: 1, error: null }],
        error: null,
        report_id: null,
        skipped_sections: ['fundamental', 'technical', 'risk'],
        scope_note: 'Focused on news based on your question. Skipped sections: fundamental, technical, risk.',
      })
      .mockResolvedValueOnce({
        task_id: 42,
        status: 'completed',
        agents: [{ agent: 'news', status: 'completed', quality: 'success', attempts: 1, error: null }],
        error: null,
        report_id: 99,
        skipped_sections: ['fundamental', 'technical', 'risk'],
        scope_note: 'Focused on news based on your question. Skipped sections: fundamental, technical, risk.',
      })

    const onCreated = vi.fn()
    render(<RunSavedReport instrumentId={1} period="2Y" onCreated={onCreated} />)

    fireEvent.click(screen.getByText('Example questions'))
    fireEvent.click(screen.getByRole('button', { name: 'What do recent news headlines and sentiment say?' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save research report' }))

    expect(
      await screen.findByText(/Focused on news based on your question\. Skipped sections: fundamental, technical, risk\./i),
    ).toBeTruthy()

    await waitFor(() => {
      expect(onCreated).toHaveBeenCalledWith(99)
    }, { timeout: 3000 })
  })

  it('hides the progress box and displays the error alert when polling reports failed', async () => {
    mockApiFetch
      .mockResolvedValueOnce({
        status: 'ok',
        version: '0.1.0',
        database: 'ok',
        provider_mode: 'live',
        report_ai_configured: true,
      })
      .mockResolvedValueOnce({ task_id: 43 })
      .mockResolvedValueOnce({
        task_id: 43,
        status: 'failed',
        agents: [{ agent: 'news', status: 'failed', quality: null, attempts: 1, error: 'Timeout' }],
        error: 'Report generation failed due to upstream timeout.',
        report_id: null,
        skipped_sections: [],
        scope_note: null,
      })

    render(<RunSavedReport instrumentId={1} period="2Y" onCreated={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Save research report' }))

    expect(await screen.findByText('Report generation failed due to upstream timeout.')).toBeTruthy()
    expect(screen.queryByText('Generating saved report')).toBeNull()
  })
})

it('retries status checks without resubmitting or relabeling the original request', async () => {
  mockApiFetch.mockReset()
    .mockResolvedValueOnce({ report_ai_configured: false })
    .mockResolvedValueOnce({ task_id: 25 })
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ status: 'completed', report_id: 100, agents: [] })
  const onCreated = vi.fn()
  const { rerender } = render(<RunSavedReport instrumentId={1} period="2Y" onCreated={onCreated} />)
  fireEvent.click(screen.getByRole('button', { name: 'Save research report' }))
  await screen.findByText(/Retrying the status check/)
  rerender(<RunSavedReport instrumentId={1} period="5Y" onCreated={onCreated} />)
  expect(screen.getByText('2Y window')).toBeTruthy()
  await waitFor(() => expect(onCreated).toHaveBeenCalledWith(100), { timeout: 3000 })
  expect(mockApiFetch.mock.calls.map(([path]) => path)).toEqual([
    '/api/health', '/api/research', '/api/research/25', '/api/research/25',
  ])
})

it('keeps a pending task after repeated provider failures and resumes without any extra submission', async () => {
  vi.useFakeTimers()
  try {
    mockApiFetch.mockReset()
      .mockResolvedValueOnce({ report_ai_configured: true })
      .mockResolvedValueOnce({ task_id: 18 })
      .mockRejectedValue(new Error('connection interrupted'))
    const created = vi.fn()
    render(<RunSavedReport instrumentId={15} period="1Y" onCreated={created} />)
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Save research report' })) })
    await act(async () => { await vi.advanceTimersByTimeAsync(8000) })
    expect(screen.getByText(/Status checks paused/)).toBeTruthy()
    mockApiFetch.mockResolvedValueOnce({ status: 'completed', report_id: 91, agents: [] })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Resume status checks' })) })
    expect(created).toHaveBeenCalledWith(91)
    expect(mockApiFetch.mock.calls.filter(([path]) => path === '/api/research')).toHaveLength(1)
    expect(mockApiFetch.mock.calls.at(-1)?.[0]).toBe('/api/research/18')
  } finally {
    vi.useRealTimers()
  }
})
