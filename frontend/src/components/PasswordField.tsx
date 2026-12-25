import { useId, useState } from 'react'

export function PasswordField({ value, onChange, newPassword = false, error }: {
  value: string
  onChange: (value: string) => void
  newPassword?: boolean
  error?: string | null
}) {
  const id = useId()
  const [revealed, setRevealed] = useState(false)
  const hintId = newPassword ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined

  return (
    <div>
      <label htmlFor={id} className="field-label">Password</label>
      <div className="relative">
        <input
          id={id}
          type={revealed ? 'text' : 'password'}
          required
          minLength={newPassword ? 10 : undefined}
          autoComplete={newPassword ? 'new-password' : 'current-password'}
          autoCapitalize="none"
          spellCheck={false}
          value={value}
          onChange={event => onChange(event.target.value)}
          aria-invalid={Boolean(error)}
          aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
          className="field w-full py-2.5 pr-16 pl-3"
        />
        <button type="button" onClick={() => setRevealed(previous => !previous)} aria-controls={id}
          aria-label={revealed ? 'Hide password' : 'Show password'}
          className="absolute inset-y-1 right-1 rounded-sm px-2.5 text-xs font-semibold text-accent hover:bg-accent-soft">
          {revealed ? 'Hide' : 'Show'}
        </button>
      </div>
      {hintId && <p id={hintId} className="mt-1.5 text-xs text-muted">At least 10 characters.</p>}
      {error && <p id={errorId} role="alert" className="mt-1.5 text-xs text-loss">{error}</p>}
    </div>
  )
}
