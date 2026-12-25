import type { ReactNode } from 'react'
import { sourceHref } from '../lib/reportSources'
import type { ResearchSource } from '../lib/types'

export function SourceLink({ source, children }: { source: ResearchSource; children: ReactNode }) {
  const href = sourceHref(source)
  if (!href) {
    return <span>{children}</span>
  }
  return <a href={href} target="_blank" rel="noreferrer" className="text-link break-words">
    {children}
  </a>
}
