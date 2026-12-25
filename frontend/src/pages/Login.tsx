import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { AuthLayout } from '../components/AuthLayout'
import { PasswordField } from '../components/PasswordField'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError } from '../lib/api'

export function Login() {
  const { status, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const { waiting, seconds, backOff } = useRetryAfter()
  const [submitting, setSubmitting] = useState(false)

  const from = (location.state as { from?: string } | null)?.from ?? '/research'

  if (status === 'authenticated') {
    return <Navigate to={from} replace />
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault()
    if (submitting || waiting) return
    setError(null)
    setSubmitting(true)
    try {
      await login(email, password)
      navigate(from, { replace: true })
    } catch (caught) {
      backOff(caught)
      if (caught instanceof ApiError) {
        setError(caught.code === 'invalid_credentials' ? 'Invalid email or password.' : caught.message)
      } else {
        setError('Could not reach the sign-in service. Try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout title="Sign in" description="Access validated prices and company research."
      alternate={<>New here? <Link to="/register" className="text-link">Create an account</Link></>}>
      <form onSubmit={onSubmit} className="space-y-4" aria-busy={submitting}>
        <div>
          <label htmlFor="login-email" className="field-label">Email</label>
          <input id="login-email" type="email" required autoComplete="email" autoCapitalize="none"
            value={email} onChange={event => setEmail(event.target.value)} className="field px-3 py-2.5" />
        </div>
        <PasswordField value={password} onChange={setPassword} />
        {error && <p role="alert" className="form-error">{error}</p>}
        <button type="submit" disabled={submitting || waiting} className="btn-primary w-full">
          {waiting ? `Try again in ${seconds}s` : submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </AuthLayout>
  )
}
