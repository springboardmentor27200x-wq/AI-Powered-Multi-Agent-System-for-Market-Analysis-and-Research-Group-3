import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, AlertCircle, KeyRound, ArrowLeft, Info } from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { api } from '../../services/api';

function extractResetTokenFromLocation() {
  if (typeof window === 'undefined') return '';
  const rawHash = window.location.hash || '';
  if (rawHash.startsWith('#')) {
    const hashParams = new URLSearchParams(rawHash.slice(1));
    const t = hashParams.get('token');
    if (t && t.trim()) return t.trim();
  }
  const searchParams = new URLSearchParams(window.location.search || '');
  const fallback = searchParams.get('token');
  return fallback && fallback.trim() ? fallback.trim() : '';
}

export function ResetPasswordPage() {
  const navigate = useNavigate();
  const [resetToken] = useState(() => extractResetTokenFromLocation());
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    const meta = document.querySelector('meta[name="referrer"]');
    const prev = meta?.getAttribute('content') || 'strict-origin-when-cross-origin';
    if (meta) {
      meta.setAttribute('content', 'no-referrer');
    }
    if (typeof window !== 'undefined' && (window.location.hash || window.location.search)) {
      window.history.replaceState({}, document.title, '/reset-password');
    }
    return () => {
      if (meta) {
        meta.setAttribute('content', prev);
      }
    };
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (!resetToken) {
      setError('No valid reset link token is active. Please open the link from your email or request a new one.');
      return;
    }
    if (newPassword.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await api.resetPassword({
        token: resetToken,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setNewPassword('');
      setConfirmPassword('');
      navigate('/login', {
        replace: true,
        state: {
          registeredMessage:
            res?.message || 'Your password has been reset successfully. Please sign in with your new password.',
        },
      });
    } catch (err) {
      setError(err.message || 'Unable to reset password. Please request a new reset link.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '460px', margin: '56px auto', padding: '0 20px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <div style={{ marginBottom: '20px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#285B9E', fontSize: '12px', fontWeight: 700, marginBottom: '8px' }}>
              <KeyRound size={14} /> SET NEW PASSWORD
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>
              Reset your password
            </h1>
            <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
              Choose a new password for your EquityLens account. Completing this step will sign out all active sessions for security.
            </p>
          </div>

          <div
            style={{
              padding: '10px 12px',
              backgroundColor: '#F8FAFC',
              border: '1px solid var(--color-border-subtle)',
              borderRadius: '4px',
              color: '#475569',
              fontSize: '12px',
              display: 'flex',
              alignItems: 'flex-start',
              gap: '8px',
              marginBottom: '16px',
              lineHeight: 1.45,
            }}
          >
            <Info size={15} style={{ flexShrink: 0, marginTop: '2px', color: '#285B9E' }} />
            <span>
              For your security, the reset token has been cleared from your browser address bar. If you reload this page before submitting, reopen the original link from your email.
            </span>
          </div>

          {!resetToken && (
            <div
              role="alert"
              style={{
                padding: '12px 14px',
                backgroundColor: 'var(--color-negative-bg)',
                border: '1px solid var(--color-negative-subtle)',
                borderRadius: '4px',
                color: 'var(--color-negative)',
                fontSize: '12.5px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
                marginBottom: '16px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 600 }}>
                <AlertCircle size={15} /> Reset link missing or expired
              </div>
              <span style={{ fontSize: '12px' }}>
                This page requires an active reset link from your email. Request a fresh link if yours expired or if the page was refreshed.
              </span>
              <Link to="/forgot-password" style={{ color: '#285B9E', fontWeight: 600, fontSize: '12px' }}>
                Request a new reset link →
              </Link>
            </div>
          )}

          {error && (
            <div
              role="alert"
              style={{
                padding: '10px 12px',
                backgroundColor: 'var(--color-negative-bg)',
                border: '1px solid var(--color-negative-subtle)',
                borderRadius: '4px',
                color: 'var(--color-negative)',
                fontSize: '12px',
                display: 'flex',
                flexDirection: 'column',
                gap: '6px',
                marginBottom: '16px',
                lineHeight: 1.45,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
                <AlertCircle size={15} style={{ flexShrink: 0, marginTop: '2px' }} />
                <span>{error}</span>
              </div>
              <Link to="/forgot-password" style={{ color: '#285B9E', fontWeight: 600, fontSize: '11.5px', marginLeft: '23px' }}>
                Request a new reset link
              </Link>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '15px' }}>
            <div>
              <label
                htmlFor="reset-new-password"
                style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '6px' }}
              >
                New password *
              </label>
              <div style={{ position: 'relative' }}>
                <input
                  id="reset-new-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  maxLength={128}
                  autoComplete="new-password"
                  disabled={!resetToken || isSubmitting}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters (passphrases welcome)"
                  style={{
                    width: '100%',
                    padding: '9px 38px 9px 12px',
                    fontSize: '13px',
                    border: '1px solid var(--color-border)',
                    borderRadius: 'var(--radius-xs)',
                    backgroundColor: '#FFFFFF',
                  }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  style={{
                    position: 'absolute',
                    right: '10px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    background: 'none',
                    border: 'none',
                    cursor: 'pointer',
                    color: '#64748B',
                    padding: '2px',
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              <div style={{ fontSize: '11.5px', color: '#64748B', marginTop: '5px' }}>
                Use 8–128 characters, avoid common passwords, and choose something different from your email, name, or previous password.
              </div>
            </div>

            <div>
              <label
                htmlFor="reset-confirm-password"
                style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '6px' }}
              >
                Confirm new password *
              </label>
              <input
                id="reset-confirm-password"
                type={showPassword ? 'text' : 'password'}
                required
                minLength={8}
                maxLength={128}
                autoComplete="new-password"
                disabled={!resetToken || isSubmitting}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter your new password"
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  fontSize: '13px',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-xs)',
                  backgroundColor: '#FFFFFF',
                }}
              />
            </div>

            <button
              type="submit"
              disabled={!resetToken || isSubmitting}
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px', fontSize: '14px', fontWeight: 600, marginTop: '4px' }}
            >
              {isSubmitting ? 'Updating password...' : 'Update Password'}
            </button>
          </form>

          <div
            style={{
              marginTop: '20px',
              paddingTop: '16px',
              borderTop: '1px solid var(--color-border-subtle)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              fontSize: '12px',
            }}
          >
            <Link
              to="/login"
              style={{ color: '#285B9E', fontWeight: 600, textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            >
              <ArrowLeft size={13} /> Back to sign in
            </Link>
            <Link to="/forgot-password" style={{ color: '#64748B', textDecoration: 'none' }}>
              Request new link
            </Link>
          </div>
        </div>
      </div>
    </PublicLayout>
  );
}

export default ResetPasswordPage;
