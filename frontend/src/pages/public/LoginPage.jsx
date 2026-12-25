import React, { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Eye, EyeOff, AlertCircle, CheckCircle2, ArrowLeft, Lock } from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { useAuth } from '../../context/AuthContext';
import { BRANDING } from '../../config/branding';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const registrationMessage = location.state?.registeredMessage || null;
  const fromPath = location.state?.from?.pathname || null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const user = await login(email.trim(), password);
      const isAdmin = (user?.role || '').toUpperCase() === 'ADMIN';
      if (fromPath && ((isAdmin && fromPath.startsWith('/admin')) || (!isAdmin && fromPath.startsWith('/app')))) {
        navigate(fromPath, { replace: true });
      } else {
        navigate(isAdmin ? '/admin/overview' : '/app/overview', { replace: true });
      }
    } catch (err) {
      setError(err.message || 'Invalid email or password.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '440px', margin: '56px auto', padding: '0 20px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <div style={{ marginBottom: '22px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#285B9E', fontSize: '12px', fontWeight: 700, marginBottom: '8px' }}>
              <Lock size={14} /> SECURE WORKSPACE ACCESS
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#182B42', marginBottom: '4px' }}>
              Sign in to {BRANDING.productName}
            </h1>
            <p style={{ fontSize: '13px', color: '#64748B' }}>
              Access your personal research workspace and saved equity analyses.
            </p>
          </div>

          {registrationMessage && (
            <div
              style={{
                padding: '10px 12px',
                backgroundColor: 'var(--color-positive-bg)',
                border: '1px solid var(--color-positive-subtle)',
                borderRadius: '4px',
                color: 'var(--color-positive)',
                fontSize: '12px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                marginBottom: '16px'
              }}
            >
              <CheckCircle2 size={15} style={{ flexShrink: 0 }} />
              <span>{registrationMessage}</span>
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
                alignItems: 'center',
                gap: '8px',
                marginBottom: '16px'
              }}
            >
              <AlertCircle size={15} style={{ flexShrink: 0 }} />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div>
              <label
                htmlFor="login-email"
                style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '6px' }}
              >
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@organization.com"
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  fontSize: '13px',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-xs)',
                  backgroundColor: '#FFFFFF'
                }}
              />
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <label
                  htmlFor="login-password"
                  style={{ fontSize: '12px', fontWeight: 600, color: '#182B42' }}
                >
                  Password
                </label>
                <Link
                  to="/forgot-password"
                  style={{ fontSize: '12px', color: '#285B9E', fontWeight: 600, textDecoration: 'none' }}
                >
                  Forgot password?
                </Link>
              </div>
              <div style={{ position: 'relative' }}>
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  style={{
                    width: '100%',
                    padding: '9px 38px 9px 12px',
                    fontSize: '13px',
                    border: '1px solid var(--color-border)',
                    borderRadius: 'var(--radius-xs)',
                    backgroundColor: '#FFFFFF'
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
                    padding: '2px'
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px', fontSize: '14px', fontWeight: 600, marginTop: '4px' }}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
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
              gap: '8px'
            }}
          >
            <Link to="/register" style={{ color: '#285B9E', fontWeight: 600, textDecoration: 'none' }}>
              Create an account
            </Link>
            <Link
              to="/"
              style={{ color: '#64748B', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            >
              <ArrowLeft size={13} /> Back to homepage
            </Link>
          </div>
        </div>
      </div>
    </PublicLayout>
  );
}

export default LoginPage;
