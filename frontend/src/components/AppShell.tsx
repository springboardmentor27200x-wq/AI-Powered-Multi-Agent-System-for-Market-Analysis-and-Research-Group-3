import { useLayoutEffect, useState } from 'react'
import { Link, useLocation, useNavigationType } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from '../auth/AuthContext'
import { BrandLink } from './BrandMark'
import { GlossaryDrawer } from './GlossaryDrawer'

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const { pathname, hash } = useLocation()
  const navigationType = useNavigationType()
  const onResearch = pathname.startsWith('/research')
  const onReports = pathname.startsWith('/reports')

  const [logoutStatus, setLogoutStatus] = useState<'idle' | 'pending' | 'failed'>('idle')

  async function signOut() {
    setLogoutStatus('pending')
    try {
      await logout()
    } catch {
      setLogoutStatus('failed')
    }
  }

  const [glossaryOpen, setGlossaryOpen] = useState(false)

  useLayoutEffect(() => {
    if (navigationType !== 'POP' && !hash) window.scrollTo(0, 0)
  }, [pathname, hash, navigationType])

  return (
    <div className="flex min-h-full flex-col">
      <a href="#main-content" className="sr-only rounded-md bg-panel px-4 py-2 text-accent focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50">
        Skip to main content
      </a>
      <header className="z-40 border-b border-rule bg-panel lg:sticky lg:top-0 print:hidden">
        <div className="mx-auto grid max-w-7xl grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 px-4 sm:px-6 md:grid-cols-[auto_minmax(0,1fr)_auto] md:gap-x-6">
          <BrandLink className="py-3 text-ink" />
          <nav aria-label="Workspace" className="col-span-2 row-start-2 flex flex-wrap items-center gap-x-5 md:col-span-1 md:col-start-2 md:row-start-1 md:justify-center">
            <Link
              to="/research"
              aria-current={onResearch ? 'page' : undefined}
              className="workspace-link"
            >
              Research
            </Link>
            <Link
              to="/reports"
              aria-current={onReports ? 'page' : undefined}
              className="workspace-link"
            >
              Saved reports
            </Link>
            <Link
              to="/preferences"
              aria-current={pathname === '/preferences' ? 'page' : undefined}
              className="workspace-link"
            >
              Preferences
            </Link>
          </nav>
          {user && (
            <div className="col-start-2 row-start-1 flex min-w-0 items-center gap-3 md:col-start-3">
              <span className="hidden max-w-44 truncate text-xs text-muted lg:inline" title={user.email}>{user.email}</span>
              <button
                type="button"
                onClick={() => void signOut()}
                disabled={logoutStatus === 'pending'}
                className="btn-quiet min-h-10 whitespace-nowrap px-2.5 sm:px-3"
              >
                {logoutStatus === 'pending' ? 'Signing out…' : 'Log out'}
              </button>
            </div>
          )}
        </div>
        {logoutStatus === 'failed' && <p role="alert" className="form-error">
          Sign-out failed. Your session may still be active. Check your connection and try again.
        </p>}
      </header>

      <aside aria-label="Market data timing" className="border-b border-rule bg-accent-soft/70 print:hidden">
        <p className="mx-auto max-w-7xl px-4 py-2.5 text-xs leading-relaxed sm:px-6">
          <strong className="font-semibold text-accent">Daily market data.</strong>{' '}
          Prices can be delayed. Check the closing date and retrieval time before using a figure.
        </p>
      </aside>

      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 focus:outline-none sm:px-6 sm:py-6 lg:scroll-mt-20">{children}</main>

      <footer className="border-t border-rule print:hidden">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 px-4 py-2 text-xs text-muted sm:px-6">
          <p>Educational research only. Not personalized investment advice.</p>
          <button type="button" aria-haspopup="dialog" onClick={() => setGlossaryOpen(true)}
            className="text-link min-h-10">
            Investing 101
          </button>
        </div>
      </footer>

      <GlossaryDrawer open={glossaryOpen} onClose={() => setGlossaryOpen(false)} />
    </div>
  )
}
