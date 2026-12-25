import type { ReactNode } from 'react'
import { BrandLink } from './BrandMark'

export function AuthLayout({ title, description, children, alternate }: {
  title: string
  description: string
  children: ReactNode
  alternate: ReactNode
}) {
  return (
    <main className="grid min-h-full grid-rows-[auto_1fr] bg-panel md:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)] md:grid-rows-1">
      <div className="auth-side flex min-w-0 flex-col justify-between gap-10 px-5 py-4 sm:px-8 md:px-10 md:py-8 lg:px-14 lg:py-10">
        <BrandLink className="self-start text-white" />
        <div className="hidden w-full max-w-lg pb-8 md:block">
          <p className="max-w-md font-serif text-4xl leading-[1.16] tracking-tight text-balance text-white lg:text-5xl">
            Stock research in context
          </p>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-mint">
            Review price history, company financials, news, and historical risk for US and Indian listings.
          </p>

          <div aria-hidden="true" className="auth-plot relative mt-10 h-38 overflow-hidden border-y border-white/20 lg:h-48">
            <div className="research-loading-trace absolute inset-3" />
          </div>
        </div>
        <p className="hidden text-xs text-mint md:block">For research and education.</p>
      </div>

      <div className="flex min-w-0 items-start justify-center px-5 py-8 sm:px-8 sm:py-12 md:items-center">
        <section className="w-full max-w-[25rem]" aria-labelledby="auth-title">
          <h1 id="auth-title" className="font-serif text-3xl leading-tight tracking-tight sm:text-4xl">{title}</h1>
          <p className="mt-2 text-sm leading-relaxed text-muted">{description}</p>
          <div className="mt-7">{children}</div>
          <p className="mt-6 border-t border-rule pt-4 text-sm text-muted">{alternate}</p>
        </section>
      </div>
    </main>
  )
}
