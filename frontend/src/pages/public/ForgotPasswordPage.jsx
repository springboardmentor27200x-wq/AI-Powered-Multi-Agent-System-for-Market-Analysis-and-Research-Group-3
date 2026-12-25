import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Mail, AlertCircle, CheckCircle2, ArrowLeft, Shield } from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { api } from '../../services/api';
import { BRANDING } from '../../config/branding';

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedMessage, setSubmittedMessage] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const meta = document.querySelector('meta[name="referrer"]');
    const prev = meta?.getAttribute('content') || 'strict-origin-when-cross-origin';
    if (meta) {
      meta.setAttribute('content', 'no-referrer');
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
    setSubmittedMessage(null);
    setIsSubmitting(true);
    try {
      const res = await api.forgotPassword(email.trim());
      setSubmittedMessage(
        res?.message ||
          'If an active account matches that email address, you will receive password reset instructions.'
      );
    } catch (err) {
      setError(err.message || 'Unable to process password reset request at this time.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '460px', margin: '56px auto', padding: '0 20px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <div style={{ marginBottom: '22px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#285B9E', fontSize: '12px', fontWeight: 700, marginBottom: '8px' }}>
              <Shield size={14} /> ACCOUNT RECOVERY
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>
              Forgot your password?
            </h1>
            <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
              Enter the email address registered with your {BRANDING.productName} account. If an active account matches, we will send a single-use reset link valid for 15 minutes.
            </p>
          </div>

          {submittedMessage && (
            <div
              role="status"
              style={{
                padding: '12px 14px',
                backgroundColor: 'var(--color-positive-bg)',
                border: '1px solid var(--color-positive-subtle)',
                borderRadius: '4px',
                color: 'var(--color-positive)',
                fontSize: '12.5px',
                display: 'flex',
                alignItems: 'flex-start',
                gap: '8px',
                marginBottom: '16px',
                lineHeight: 1.5,
              }}
            >
              <CheckCircle2 size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{submittedMessage}</span>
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
                alignItems: 'flex-start',
                gap: '8px',
                marginBottom: '16px',
                lineHeight: 1.45,
              }}
            >
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div>
              <label
                htmlFor="forgot-email"
                style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '6px' }}
              >
                Registered email address
              </label>
              <div style={{ position: 'relative' }}>
                <input
                  id="forgot-email"
                  type="email"
                  required
                  autoComplete="email"
                  maxLength={256}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@organization.com"
                  style={{
                    width: '100%',
                    padding: '9px 12px 9px 36px',
                    fontSize: '13px',
                    border: '1px solid var(--color-border)',
                    borderRadius: 'var(--radius-xs)',
                    backgroundColor: '#FFFFFF',
                  }}
                />
                <Mail
                  size={15}
                  style={{
                    position: 'absolute',
                    left: '11px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: '#64748B',
                    pointerEvents: 'none',
                  }}
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={isSubmitting || !email.trim()}
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px', fontSize: '14px', fontWeight: 600 }}
            >
              {isSubmitting ? 'Sending instructions...' : 'Send Reset Instructions'}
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
              flexWrap: 'wrap',
              gap: '8px',
            }}
          >
            <Link
              to="/login"
              style={{ color: '#285B9E', fontWeight: 600, textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            >
              <ArrowLeft size={13} /> Back to sign in
            </Link>
            <Link to="/register" style={{ color: '#64748B', textDecoration: 'none' }}>
              Need an account?
            </Link>
          </div>
        </div>
      </div>
    </PublicLayout>
  );
}

export default ForgotPasswordPage;
