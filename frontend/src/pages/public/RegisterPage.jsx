import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, AlertCircle, ArrowLeft, UserPlus, Shield } from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { useAuth } from '../../context/AuthContext';
import { BRANDING } from '../../config/branding';
import { api } from '../../services/api';

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [accessPolicy, setAccessPolicy] = useState({
    public_registration_enabled: true,
    academic_demo_mode: false,
    registration_capacity_reached: false,
    registration_open: true,
    checked: false,
  });

  const isCapacityReached = accessPolicy.checked && accessPolicy.public_registration_enabled && accessPolicy.registration_capacity_reached;
  const isPolicyDisabled = accessPolicy.checked && !accessPolicy.public_registration_enabled;
  const isRegistrationBlocked = isPolicyDisabled || isCapacityReached;

  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    organization: '',
    professional_role: '',
    password: '',
    confirm_password: '',
    accepted_terms: false
  });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    api.getAccessPolicy()
      .then((pol) => {
        if (active && pol) {
          const publicEnabled = Boolean(pol.public_registration_enabled);
          const capacityReached = Boolean(pol.registration_capacity_reached);
          setAccessPolicy({
            public_registration_enabled: publicEnabled,
            academic_demo_mode: Boolean(pol.academic_demo_mode),
            registration_capacity_reached: capacityReached,
            registration_open: pol.registration_open !== undefined ? Boolean(pol.registration_open) : (publicEnabled && !capacityReached),
            checked: true,
          });
        }
      })
      .catch(() => {
        if (active) setAccessPolicy((prev) => ({ ...prev, checked: true }));
      });
    return () => { active = false; };
  }, []);

  const handleChange = (field) => (e) => {
    const val = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    setFormData((prev) => ({ ...prev, [field]: val }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (formData.password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (formData.password !== formData.confirm_password) {
      setError('Passwords do not match.');
      return;
    }
    if (!formData.accepted_terms) {
      setError('Please accept the Terms of Use and Privacy Policy to continue.');
      return;
    }

    setIsSubmitting(true);
    try {
      await register({
        full_name: formData.full_name.trim(),
        email: formData.email.trim(),
        organization: formData.organization.trim() || null,
        professional_role: formData.professional_role.trim() || null,
        password: formData.password,
        confirm_password: formData.confirm_password,
        accepted_terms: formData.accepted_terms
      });
      navigate('/login', {
        replace: true,
        state: { registeredMessage: 'Account created successfully. Please sign in.' }
      });
    } catch (err) {
      if (err?.status === 403 && (err.message || '').toLowerCase().includes('registration capacity')) {
        setAccessPolicy((prev) => ({
          ...prev,
          registration_capacity_reached: true,
          registration_open: false,
          checked: true,
        }));
        setError(null);
      } else {
        setError(err.message || 'Unable to complete registration.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '500px', margin: '44px auto', padding: '0 20px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <div style={{ marginBottom: '20px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#285B9E', fontSize: '12px', fontWeight: 700, marginBottom: '8px' }}>
              <UserPlus size={14} /> CREATE ANALYST ACCOUNT
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#182B42', marginBottom: '4px' }}>
              Register for {BRANDING.productName}
            </h1>
            <p style={{ fontSize: '13px', color: '#64748B' }}>
              Create your research account to explore covered Indian equities and save analyses.
            </p>
          </div>

          {isPolicyDisabled && (
            <div
              role="status"
              style={{
                padding: '12px 14px',
                backgroundColor: '#FFFBEB',
                border: '1px solid #FDE68A',
                borderRadius: '4px',
                color: '#92400E',
                fontSize: '12.5px',
                display: 'flex',
                alignItems: 'flex-start',
                gap: '8px',
                marginBottom: '16px',
                lineHeight: 1.5,
              }}
            >
              <Shield size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>
                <strong>Restricted Demonstration Mode Active:</strong> Self-service public registration is currently disabled by administrator policy. Existing accounts may sign in normally via the <Link to="/login" style={{ color: '#285B9E', fontWeight: 700 }}>Sign In</Link> page.
              </span>
            </div>
          )}

          {isCapacityReached && (
            <div
              role="status"
              data-testid="registration-capacity-banner"
              style={{
                padding: '12px 14px',
                backgroundColor: '#FFFBEB',
                border: '1px solid #FDE68A',
                borderRadius: '4px',
                color: '#92400E',
                fontSize: '12.5px',
                display: 'flex',
                alignItems: 'flex-start',
                gap: '8px',
                marginBottom: '16px',
                lineHeight: 1.5,
              }}
            >
              <Shield size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
              <div>
                <div>
                  EquityLens has reached its current registration capacity. Please contact the administrator for access. Existing users can continue to sign in.
                </div>
                <div style={{ marginTop: '8px' }}>
                  <Link to="/login" style={{ color: '#285B9E', fontWeight: 700, textDecoration: 'none' }}>
                    Go to Sign In &rarr;
                  </Link>
                </div>
              </div>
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

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <div>
              <label htmlFor="reg-name" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                Full name *
              </label>
              <input
                id="reg-name"
                type="text"
                required
                disabled={isRegistrationBlocked || isSubmitting}
                value={formData.full_name}
                onChange={handleChange('full_name')}
                placeholder="e.g. Ananya Sharma"
                style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
              />
            </div>

            <div>
              <label htmlFor="reg-email" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                Email address *
              </label>
              <input
                id="reg-email"
                type="email"
                required
                disabled={isRegistrationBlocked || isSubmitting}
                value={formData.email}
                onChange={handleChange('email')}
                placeholder="name@organization.com"
                style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <div>
                <label htmlFor="reg-org" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                  Organization (optional)
                </label>
                <input
                  id="reg-org"
                  type="text"
                  disabled={isRegistrationBlocked || isSubmitting}
                  value={formData.organization}
                  onChange={handleChange('organization')}
                  placeholder="Firm or institution"
                  style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
              <div>
                <label htmlFor="reg-role" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                  Professional role (optional)
                </label>
                <input
                  id="reg-role"
                  type="text"
                  disabled={isRegistrationBlocked || isSubmitting}
                  value={formData.professional_role}
                  onChange={handleChange('professional_role')}
                  placeholder="e.g. Equity Analyst"
                  style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
            </div>

            <div>
              <label htmlFor="reg-pass" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                Password *
              </label>
              <div style={{ position: 'relative' }}>
                <input
                  id="reg-pass"
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  maxLength={128}
                  disabled={isRegistrationBlocked || isSubmitting}
                  value={formData.password}
                  onChange={handleChange('password')}
                  placeholder="At least 8 characters (passphrases welcome)"
                  style={{ width: '100%', padding: '9px 38px 9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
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
                    color: '#64748B'
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div>
              <label htmlFor="reg-confirm" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                Confirm password *
              </label>
              <input
                id="reg-confirm"
                type={showPassword ? 'text' : 'password'}
                required
                minLength={8}
                maxLength={128}
                disabled={isRegistrationBlocked || isSubmitting}
                value={formData.confirm_password}
                onChange={handleChange('confirm_password')}
                placeholder="Re-enter your password"
                style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
              />
            </div>

            <label style={{ display: 'flex', alignItems: 'flex-start', gap: '8px', fontSize: '12px', color: '#64748B', cursor: 'pointer', marginTop: '4px' }}>
              <input
                type="checkbox"
                disabled={isRegistrationBlocked || isSubmitting}
                checked={formData.accepted_terms}
                onChange={handleChange('accepted_terms')}
                style={{ marginTop: '3px' }}
              />
              <span>
                I acknowledge that {BRANDING.productName} is an informational research platform and accept the{' '}
                <Link to="/terms" style={{ color: '#285B9E', fontWeight: 600 }}>Terms of Use</Link> and{' '}
                <Link to="/privacy" style={{ color: '#285B9E', fontWeight: 600 }}>Privacy Policy</Link>.
              </span>
            </label>

            <button
              type="submit"
              disabled={isSubmitting || isRegistrationBlocked}
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px', fontSize: '14px', fontWeight: 600, marginTop: '6px' }}
            >
              {isCapacityReached
                ? 'Registration capacity reached'
                : isPolicyDisabled
                  ? 'Registration disabled'
                  : isSubmitting
                    ? 'Creating account...'
                    : 'Create account'}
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
              fontSize: '12px'
            }}
          >
            <span>
              Already registered?{' '}
              <Link to="/login" style={{ color: '#285B9E', fontWeight: 600, textDecoration: 'none' }}>Sign in</Link>
            </span>
            <Link to="/" style={{ color: '#64748B', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
              <ArrowLeft size={13} /> Homepage
            </Link>
          </div>
        </div>
      </div>
    </PublicLayout>
  );
}

export default RegisterPage;
