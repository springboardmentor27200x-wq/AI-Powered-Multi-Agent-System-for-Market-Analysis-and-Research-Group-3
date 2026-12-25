import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { PERIODS } from '../lib/types'
import type { Market, Period } from '../lib/types'

const markets = { US: 'United States', IN: 'India' } as const

export function Preferences() {
  const { user, updateMe } = useAuth()
  const [market, setMarket] = useState<Market>(user?.market_pref ?? 'US')
  const [period, setPeriod] = useState<Period>(user?.default_period ?? '2Y')
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved' | 'failed'>('idle')
  const changed = market !== user?.market_pref || period !== user?.default_period
  const saving = status === 'saving'

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving || !changed) return
    setStatus('saving')
    try {
      await updateMe({ market_pref: market, default_period: period })
      setStatus('saved')
    } catch {
      setStatus('failed')
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <header>
        <h1 className="font-serif text-4xl leading-tight tracking-tight">Research preferences</h1>
        <p className="mt-1 wrap-anywhere text-sm text-muted">{user?.email}</p>
      </header>

      <form onSubmit={save} onChange={() => setStatus('idle')}
        className="panel divide-y divide-rule px-5 sm:px-7">
        <div className="grid items-center gap-3 py-6 sm:grid-cols-[1fr_16rem] sm:gap-8">
          <div>
            <label htmlFor="market" className="field-label">Preferred market</label>
            <p id="market-hint" className="text-sm text-muted">
              Both markets stay searchable. When matches are equally relevant, listings from your market appear first.
            </p>
          </div>
          <select id="market" aria-describedby="market-hint" value={market} disabled={saving}
            onChange={event => setMarket(event.target.value as Market)} className="field px-3">
            {Object.entries(markets).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
        </div>

        <div className="grid items-center gap-3 py-6 sm:grid-cols-[1fr_16rem] sm:gap-8">
          <div>
            <label htmlFor="period" className="field-label">Default analysis period</label>
            <p id="period-hint" className="text-sm text-muted">
              Choose the initial price history for new research. You can change it on the chart before saving a report.
            </p>
          </div>
          <select id="period" aria-describedby="period-hint" value={period} disabled={saving}
            onChange={event => setPeriod(event.target.value as Period)} className="field px-3">
            {PERIODS.map(value => (
              <option key={value} value={value}>{value.slice(0, -1)} {value === '1Y' ? 'year' : 'years'}</option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 py-5">
          <Link to="/research" className="text-link text-sm">Back to research</Link>
          <div className="flex flex-wrap items-center gap-3">
            {status === 'saved' && <p role="status" className="text-sm text-gain">Preferences saved.</p>}
            {status === 'failed' && <p role="alert" className="form-error">Could not save preferences. Try again.</p>}
            <button type="submit" disabled={saving || !changed}
              className={`btn-primary ${saving ? '' : 'disabled:cursor-default'}`}>
              {saving ? 'Saving…' : 'Save preferences'}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
