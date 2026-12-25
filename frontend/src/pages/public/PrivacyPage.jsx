import React from 'react';
import { Link } from 'react-router-dom';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { BRANDING } from '../../config/branding';

export function PrivacyPage() {
  return (
    <PublicLayout>
      <div style={{ maxWidth: '820px', margin: '40px auto', padding: '0 24px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <h1 style={{ fontSize: '24px', fontWeight: 700, color: '#182B42', marginBottom: '12px' }}>
            Privacy Policy — {BRANDING.productName}
          </h1>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '16px' }}>
            {BRANDING.productName} ({BRANDING.officialProjectTitle}) collects only the minimum account and research activity information necessary to provide secure, personalized access to historical financial research.
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>1. Account & Session Information</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '14px' }}>
            Registration collects your name, email address, optional organization and professional role, and a strongly hashed credential stored with Argon2id. Authentication uses HttpOnly, SameSite session cookies. Plaintext passwords are never stored or logged.
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>2. Research Isolation & AI Data Handling</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '14px' }}>
            Saved equity research outputs, watchlists, and Copilot conversations are strictly isolated per authenticated account. User questions sent to external AI synthesis (Google Gemini API) pass through automatic pre-prompt redaction that strips email addresses, credential/secret strings, government/tax identifiers (e.g., PAN/Aadhaar patterns), and contact phone numbers before leaving the server. Avoid pasting confidential personal or account credentials into research queries.
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>3. Operational Telemetry Governance</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '14px' }}>
            Administrative monitoring records only non-PII technical metrics (such as resolved query intent class, latency breakdowns, token usage counts, and provider error categories) and never exposes private Copilot prompts or answers in system analytics.
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>4. Demo Requests</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '20px' }}>
            Contact details submitted through the demo scheduling form are used solely to review and coordinate platform walkthroughs.
          </p>
          <Link to="/" className="btn btn-secondary" style={{ textDecoration: 'none' }}>Back to Homepage</Link>
        </div>
      </div>
    </PublicLayout>
  );
}

export default PrivacyPage;
