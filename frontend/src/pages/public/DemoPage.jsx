import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Calendar, CheckCircle2, AlertCircle, ArrowLeft } from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { api } from '../../services/api';
import { BRANDING } from '../../config/branding';

const TIMEZONES = [
  'IST (Asia/Kolkata, UTC+05:30)',
  'UTC (GMT+00:00)',
  'EST (America/New_York)',
  'GMT (Europe/London)',
  'SGT (Asia/Singapore)'
];

export function DemoPage() {
  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    organization: '',
    professional_role: '',
    preferred_datetime: '',
    timezone: TIMEZONES[0],
    requirements: ''
  });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [submittedMsg, setSubmittedMsg] = useState(null);

  const handleChange = (field) => (e) => {
    setFormData((prev) => ({ ...prev, [field]: e.target.value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const res = await api.submitDemoRequest({
        ...formData,
        requirements: formData.requirements.trim() || null
      });
      setSubmittedMsg(res.message || 'Your demo request has been submitted.');
    } catch (err) {
      setError(err.message || 'Unable to submit demo request. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '620px', margin: '44px auto', padding: '0 20px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <div style={{ marginBottom: '20px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#285B9E', fontSize: '12px', fontWeight: 700, marginBottom: '8px' }}>
              <Calendar size={14} /> PLATFORM WALKTHROUGH
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>
              Schedule an {BRANDING.productName} Demo
            </h1>
            <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
              Request a guided walkthrough of our Indian equities research workspace. Our team reviews every request before confirming availability.
            </p>
          </div>

          {submittedMsg ? (
            <div
              style={{
                padding: '24px',
                backgroundColor: 'var(--color-positive-bg)',
                border: '1px solid var(--color-positive-subtle)',
                borderRadius: '6px',
                textAlign: 'center'
              }}
            >
              <CheckCircle2 size={32} color="var(--color-positive)" style={{ margin: '0 auto 12px' }} />
              <h2 style={{ fontSize: '17px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>
                {submittedMsg}
              </h2>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.6, marginBottom: '18px' }}>
                Your request is marked as pending review. An administrator will evaluate your preferred window and follow up with scheduling confirmation.
              </p>
              <Link to="/" className="btn btn-primary" style={{ textDecoration: 'none' }}>
                Return to Homepage
              </Link>
            </div>
          ) : (
            <>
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
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label htmlFor="demo-name" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Full name *
                    </label>
                    <input
                      id="demo-name"
                      type="text"
                      required
                      value={formData.full_name}
                      onChange={handleChange('full_name')}
                      placeholder="Full name"
                      style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                    />
                  </div>
                  <div>
                    <label htmlFor="demo-email" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Work email *
                    </label>
                    <input
                      id="demo-email"
                      type="email"
                      required
                      value={formData.email}
                      onChange={handleChange('email')}
                      placeholder="name@organization.com"
                      style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label htmlFor="demo-org" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Organization *
                    </label>
                    <input
                      id="demo-org"
                      type="text"
                      required
                      value={formData.organization}
                      onChange={handleChange('organization')}
                      placeholder="Company or research firm"
                      style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                    />
                  </div>
                  <div>
                    <label htmlFor="demo-role" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Professional role *
                    </label>
                    <input
                      id="demo-role"
                      type="text"
                      required
                      value={formData.professional_role}
                      onChange={handleChange('professional_role')}
                      placeholder="e.g. Portfolio Analyst"
                      style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label htmlFor="demo-dt" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Preferred date & time *
                    </label>
                    <input
                      id="demo-dt"
                      type="datetime-local"
                      required
                      value={formData.preferred_datetime}
                      onChange={handleChange('preferred_datetime')}
                      style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                    />
                  </div>
                  <div>
                    <label htmlFor="demo-tz" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                      Timezone *
                    </label>
                    <select
                      id="demo-tz"
                      value={formData.timezone}
                      onChange={handleChange('timezone')}
                      style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)', backgroundColor: '#FFFFFF' }}
                    >
                      {TIMEZONES.map((tz) => (
                        <option key={tz} value={tz}>{tz}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label htmlFor="demo-req" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#182B42', marginBottom: '5px' }}>
                    Research requirements (optional)
                  </label>
                  <textarea
                    id="demo-req"
                    rows={3}
                    maxLength={2000}
                    value={formData.requirements}
                    onChange={handleChange('requirements')}
                    placeholder="Share coverage sectors, team size, or specific research workflows of interest..."
                    style={{ width: '100%', padding: '9px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)', fontFamily: 'inherit' }}
                  />
                </div>

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="btn btn-primary"
                  style={{ width: '100%', padding: '10px', fontSize: '14px', fontWeight: 600, marginTop: '4px' }}
                >
                  {isSubmitting ? 'Submitting request...' : 'Submit Demo Request'}
                </button>
              </form>

              <div style={{ marginTop: '18px', paddingTop: '14px', borderTop: '1px solid var(--color-border-subtle)', textAlign: 'right' }}>
                <Link to="/" style={{ fontSize: '12px', color: '#64748B', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                  <ArrowLeft size={13} /> Back to homepage
                </Link>
              </div>
            </>
          )}
        </div>
      </div>
    </PublicLayout>
  );
}

export default DemoPage;
