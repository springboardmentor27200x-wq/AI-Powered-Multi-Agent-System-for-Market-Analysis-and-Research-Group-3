import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ResearchSource } from '../lib/types'
import { SourceLink } from './SourceLink'

const source: ResearchSource = {
  title: 'Story',
  url: 'https://example.com/story',
  publisher: 'Publisher',
  published_at: null,
  updated_at: null,
  retrieved_at: '2025-01-01T00:00:00Z',
}

describe('SourceLink', () => {
  it('links external sources', () => {
    render(<SourceLink source={source}>Story</SourceLink>)

    const link = screen.getByRole('link', { name: 'Story' })
    expect(link.getAttribute('href')).toBe('https://example.com/story')
    expect(link.getAttribute('rel')).toBe('noreferrer')
  })

  it('renders plain text for invalid URLs', () => {
    render(<SourceLink source={{ ...source, url: 'not a url' }}>Story</SourceLink>)

    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText('Story')).toBeTruthy()
  })

  it('renders plain text for unsafe links', () => {
    render(<SourceLink source={{ ...source, url: 'javascript:alert(1)' }}>Story</SourceLink>)

    expect(screen.queryByRole('link')).toBeNull()
  })
})
