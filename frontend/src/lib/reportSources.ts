import type { ResearchSource } from './types'

export function sourceHref(source: ResearchSource): string | null {
  try {
    const url = new URL(source.url)
    if (!['http:', 'https:'].includes(url.protocol)) return null
    if (url.hostname === 'example.org') return null
    return url.href
  } catch {
    return null
  }
}
