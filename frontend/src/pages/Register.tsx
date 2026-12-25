import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { AuthLayout } from '../components/AuthLayout'
import { PasswordField } from '../components/PasswordField'
import { useRetryAfter } from '../hooks/useRetryAfter'
import { ApiError } from '../lib/api'

export function Register() {
  const { status, register } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const { waiting, seconds, backOff } = useRetryAfter()
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated') {
    return <Navigate to="/research" replace />
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault()
    if (submitting || waiting) return
    setError(null)
    setFieldErrors({})
    setSubmitting(true)
    try {
      await register(email, password, fullName)
      navigate('/research', { replace: true })
    } catch (caught) {
      backOff(caught)
      if (caught instanceof ApiError) {
        if (caught.details && caught.details.length > 0) {
          setFieldErrors(
            Object.fromEntries(caught.details.map((detail) => [detail.field, detail.message])),
          )
        } else if (caught.code === 'email_taken') {
          setFieldErrors({ email: 'An account with this email already exists.' })
        } else {
          setError(caught.message)
        }
      } else {
        setError('Could not reach the registration service. Try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  const fieldError = (name: string) =>
    fieldErrors[name] ?? fieldErrors[`body.${name}`] ?? null

  const emailError = fieldError('email')
  const nameError = fieldError('full_name')
  return (
    <AuthLayout title="Create your account" description="One account covers both US and Indian markets."
      alternate={<>Already have an account? <Link to="/login" className="text-link">Sign in</Link></>}>
      <form onSubmit={onSubmit} className="space-y-4" aria-busy={submitting}>
        <div>
          <label htmlFor="register-name" className="field-label">
            Full name <span className="font-normal text-muted">(optional)</span>
          </label>
          <input id="register-name" type="text" autoComplete="name" maxLength={120} className="field px-3 py-2.5"
            value={fullName} onChange={event => setFullName(event.target.value)}
            aria-invalid={Boolean(nameError)} aria-describedby={nameError ? 'register-name-error' : undefined} />
          {nameError && <p role="alert" id="register-name-error" className="mt-1.5 text-xs text-loss">{nameError}</p>}
        </div>
        <div>
          <label htmlFor="register-email" className="field-label">Email</label>
          <input id="register-email" type="email" required autoComplete="email" autoCapitalize="none"
            value={email} onChange={event => setEmail(event.target.value)} className="field px-3 py-2.5"
            aria-invalid={Boolean(emailError)} aria-describedby={emailError ? 'register-email-error' : undefined} />
          {emailError && <p role="alert" id="register-email-error" className="mt-1.5 text-xs text-loss">{emailError}</p>}
        </div>
        <PasswordField value={password} onChange={setPassword} newPassword error={fieldError('password')} />
        {error && <p role="alert" className="form-error">{error}</p>}
        <button type="submit" disabled={submitting || waiting} className="btn-primary w-full">
          {waiting ? `Try again in ${seconds}s` : submitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>
    </AuthLayout>
  )
}
