import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import { BRANDING } from '../../config/branding';
import { useAuth } from '../../context/AuthContext';

export function PublicLayout({ children }) {
  const { isAuthenticated, isAdmin } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname, location.hash]);

  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setMobileMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileMenuOpen]);

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', backgroundColor: '#F5F7FA' }}>
      {/* Enterprise Public Navigation Header */}
      <header
        style={{
          backgroundColor: '#172B45',
          color: '#FFFFFF',
          borderBottom: '1px solid rgba(255,255,255,0.1)',
          position: 'sticky',
          top: 0,
          zIndex: 100
        }}
      >
        <div className="public-header-inner">
          {/* Logo & Brand */}
          <Link
            to="/"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              textDecoration: 'none',
              color: '#FFFFFF',
              flexShrink: 0
            }}
          >
            <div
              style={{
                width: '30px',
                height: '30px',
                borderRadius: '6px',
                backgroundColor: '#285B9E',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 700,
                fontSize: '15px',
                color: '#FFFFFF'
              }}
            >
              E
            </div>
            <span style={{ fontWeight: 700, fontSize: '17px', letterSpacing: '-0.02em' }}>
              {BRANDING.productName}
            </span>
          </Link>

          {/* Desktop Navigation Links */}
          <nav aria-label="Primary navigation" className="public-nav-desktop">
            <a href="/#platform" style={{ color: '#E2E8F0', textDecoration: 'none' }}>
              Platform
            </a>
            <a href="/#solutions" style={{ color: '#E2E8F0', textDecoration: 'none' }}>
              Solutions
            </a>
            <a href="/#about" style={{ color: '#E2E8F0', textDecoration: 'none' }}>
              About
            </a>
          </nav>

          {/* Desktop Action Buttons */}
          <div className="public-actions-desktop">
            {isAuthenticated ? (
              <button
                type="button"
                onClick={() => navigate(isAdmin ? '/admin/overview' : '/app/overview')}
                className="btn btn-primary"
                style={{ fontSize: '13px', padding: '7px 14px' }}
              >
                Open Workspace
              </button>
            ) : (
              <>
                <Link
                  to="/login"
                  style={{
                    color: '#E2E8F0',
                    textDecoration: 'none',
                    fontSize: '13px',
                    fontWeight: 600,
                    padding: '7px 12px'
                  }}
                >
                  Sign in
                </Link>
                <Link
                  to="/demo"
                  className="btn btn-primary"
                  style={{ fontSize: '13px', padding: '7px 16px', textDecoration: 'none' }}
                >
                  Schedule a Demo
                </Link>
              </>
            )}
          </div>

          {/* Mobile Menu Toggle Button */}
          <button
            type="button"
            className="public-mobile-toggle"
            aria-expanded={mobileMenuOpen}
            aria-controls="public-mobile-nav"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
            <span>{mobileMenuOpen ? 'Close' : 'Menu'}</span>
          </button>
        </div>

        {/* Mobile Drawer Menu */}
        {mobileMenuOpen && (
          <nav
            id="public-mobile-nav"
            aria-label="Mobile navigation"
            className="public-mobile-drawer"
          >
            <a
              href="/#platform"
              onClick={() => setMobileMenuOpen(false)}
              style={{ color: '#E2E8F0', textDecoration: 'none', fontSize: '14px', padding: '6px 4px' }}
            >
              Platform
            </a>
            <a
              href="/#solutions"
              onClick={() => setMobileMenuOpen(false)}
              style={{ color: '#E2E8F0', textDecoration: 'none', fontSize: '14px', padding: '6px 4px' }}
            >
              Solutions
            </a>
            <a
              href="/#about"
              onClick={() => setMobileMenuOpen(false)}
              style={{ color: '#E2E8F0', textDecoration: 'none', fontSize: '14px', padding: '6px 4px' }}
            >
              About
            </a>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', paddingTop: '6px', borderTop: '1px solid rgba(255,255,255,0.12)' }}>
              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    navigate(isAdmin ? '/admin/overview' : '/app/overview');
                  }}
                  className="btn btn-primary"
                  style={{ fontSize: '13px', padding: '8px 14px', width: '100%' }}
                >
                  Open Workspace
                </button>
              ) : (
                <>
                  <Link
                    to="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    style={{
                      color: '#FFFFFF',
                      textDecoration: 'none',
                      fontSize: '13px',
                      fontWeight: 600,
                      padding: '8px 14px',
                      border: '1px solid rgba(255,255,255,0.28)',
                      borderRadius: '4px',
                      flex: '1 1 110px',
                      textAlign: 'center'
                    }}
                  >
                    Sign in
                  </Link>
                  <Link
                    to="/demo"
                    onClick={() => setMobileMenuOpen(false)}
                    className="btn btn-primary"
                    style={{ fontSize: '13px', padding: '8px 14px', textDecoration: 'none', flex: '1 1 130px' }}
                  >
                    Schedule a Demo
                  </Link>
                </>
              )}
            </div>
          </nav>
        )}
      </header>

      {/* Main Public Content */}
      <main style={{ flex: 1 }}>{children}</main>

      {/* Enterprise Footer */}
      <footer
        style={{
          backgroundColor: '#172B45',
          color: '#CBD5E1',
          borderTop: '1px solid rgba(255,255,255,0.1)',
          padding: '40px 24px 28px'
        }}
      >
        <div style={{ maxWidth: '1200px', margin: '0 auto' }}>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '32px',
              paddingBottom: '28px',
              borderBottom: '1px solid rgba(255,255,255,0.12)'
            }}
          >
            <div>
              <div style={{ fontWeight: 700, fontSize: '16px', color: '#FFFFFF', marginBottom: '8px' }}>
                {BRANDING.productName}
              </div>
              <p style={{ fontSize: '12px', lineHeight: 1.6, color: '#94A3B8' }}>
                AI-powered investment research and financial learning workspace built for {BRANDING.marketCoverage}.
              </p>
            </div>

            <div>
              <div style={{ fontWeight: 600, fontSize: '12px', color: '#FFFFFF', textTransform: 'uppercase', marginBottom: '10px', letterSpacing: '0.04em' }}>
                Platform
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '13px' }}>
                <a href="/#platform" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Research Overview</a>
                <a href="/#solutions" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Solutions</a>
                <Link to="/demo" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Schedule a Demo</Link>
              </div>
            </div>

            <div>
              <div style={{ fontWeight: 600, fontSize: '12px', color: '#FFFFFF', textTransform: 'uppercase', marginBottom: '10px', letterSpacing: '0.04em' }}>
                Company & Legal
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '13px' }}>
                <a href="/#about" style={{ color: '#CBD5E1', textDecoration: 'none' }}>About</a>
                <Link to="/demo" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Contact</Link>
                <Link to="/privacy" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Privacy Policy</Link>
                <Link to="/terms" style={{ color: '#CBD5E1', textDecoration: 'none' }}>Terms of Use</Link>
              </div>
            </div>
          </div>

          <div style={{ paddingTop: '20px', fontSize: '11px', color: '#94A3B8', lineHeight: 1.6 }}>
            <strong style={{ color: '#CBD5E1' }}>Financial Research Disclaimer:</strong> {BRANDING.disclaimer}
          </div>
          <div style={{ marginTop: '10px', fontSize: '11px', color: '#64748B' }}>
            © {new Date().getFullYear()} {BRANDING.productName} ({BRANDING.officialProjectTitle}). All rights reserved.
          </div>
        </div>
      </footer>
    </div>
  );
}

export default PublicLayout;
