import React from 'react';
import { Link } from 'react-router-dom';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { BRANDING } from '../../config/branding';

export function TermsPage() {
  return (
    <PublicLayout>
      <div style={{ maxWidth: '820px', margin: '40px auto', padding: '0 24px' }}>
        <div className="enterprise-card" style={{ padding: '32px' }}>
          <h1 style={{ fontSize: '24px', fontWeight: 700, color: '#182B42', marginBottom: '12px' }}>
            Terms of Use — {BRANDING.productName}
          </h1>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>1. Informational Research Scope Only</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '14px' }}>
            {BRANDING.disclaimer}
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>2. Market Data Timing, Sources & Attribution</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '14px' }}>
            Historical equity and index series rely on public feeds (yfinance) strictly for academic/research demonstration and represent end-of-day/delayed observations rather than guaranteed real-time exchange feeds. Corporate disclosures and news headlines remain attributed to their original publishers and exchange/IR portals and may not be redistributed commercially.
          </p>
          <h2 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>3. AI Synthesis & Acceptable Use</h2>
          <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.7, marginBottom: '20px' }}>
            Quantitative calculations run deterministically in Python while narrative summaries use Google Gemini subject to provider quota controls. Users agree not to paste confidential personal data into AI prompts or attempt unauthorized access to administrative endpoints, other users' research archives, or external scraping limits.
          </p>
          <Link to="/" className="btn btn-secondary" style={{ textDecoration: 'none' }}>Back to Homepage</Link>
        </div>
      </div>
    </PublicLayout>
  );
}

export default TermsPage;
