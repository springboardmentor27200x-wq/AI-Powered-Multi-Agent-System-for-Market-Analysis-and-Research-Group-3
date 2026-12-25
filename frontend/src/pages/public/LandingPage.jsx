import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  FileText,
  Newspaper,
  ShieldCheck,
  CheckCircle2,
  Layers,
  Clock,
  Briefcase,
  Search,
  Calculator,
  Sparkles,
  ShieldAlert
} from 'lucide-react';
import { PublicLayout } from '../../components/layout/PublicLayout';
import { BRANDING } from '../../config/branding';
import { useAuth } from '../../context/AuthContext';

export function LandingPage() {
  const { isAuthenticated, isAdmin } = useAuth();
  const navigate = useNavigate();

  const handleExplore = () => {
    if (isAuthenticated) {
      navigate(isAdmin ? '/admin/overview' : '/app/overview');
    } else {
      navigate('/login');
    }
  };

  return (
    <PublicLayout>
      {/* 1. Hero Section */}
      <section
        style={{
          backgroundColor: '#172B45',
          color: '#FFFFFF',
          padding: '56px 20px 64px',
          borderBottom: '1px solid #243B55'
        }}
      >
        <div style={{ maxWidth: '1120px', margin: '0 auto', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '36px', alignItems: 'center' }}>
          <div>
            <div
              style={{
                display: 'inline-block',
                padding: '4px 10px',
                borderRadius: '4px',
                backgroundColor: 'rgba(40, 91, 158, 0.45)',
                border: '1px solid rgba(147, 197, 253, 0.3)',
                fontSize: '11px',
                fontWeight: 600,
                letterSpacing: '0.05em',
                textTransform: 'uppercase',
                color: '#BFDBFE',
                marginBottom: '18px'
              }}
            >
              AI-Powered Investment Research · Indian Equities
            </div>
            <h1
              style={{
                fontSize: 'clamp(30px, 5vw, 42px)',
                fontWeight: 700,
                lineHeight: 1.15,
                letterSpacing: '-0.025em',
                color: '#FFFFFF',
                marginBottom: '18px'
              }}
            >
              Understand before you invest.
            </h1>
            <p
              style={{
                fontSize: '16px',
                lineHeight: 1.65,
                color: '#CBD5E1',
                marginBottom: '20px',
                maxWidth: '540px'
              }}
            >
              Explore Indian companies, understand their financial performance, plan your investment budget and evaluate risks — all in one AI-powered research workspace.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginBottom: '24px', maxWidth: '560px' }}>
              {[
                'Explore covered Indian companies',
                'Understand financial health',
                'Plan an optional monthly budget',
                'Compare companies side by side',
                'Evaluate investment risks',
                'Learn with AI Copilot'
              ].map((benefit) => (
                <span
                  key={benefit}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                    fontSize: '12px',
                    color: '#E2E8F0',
                    backgroundColor: 'rgba(255,255,255,0.08)',
                    border: '1px solid rgba(255,255,255,0.16)',
                    borderRadius: '4px',
                    padding: '4px 9px'
                  }}
                >
                  <CheckCircle2 size={12} color="#34D399" />
                  {benefit}
                </span>
              ))}
            </div>
            <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={handleExplore}
                className="btn btn-primary"
                style={{ padding: '11px 22px', fontSize: '14px', fontWeight: 600 }}
              >
                <span>Explore the Platform</span>
                <ArrowRight size={16} />
              </button>
              <Link
                to="/demo"
                style={{
                  padding: '11px 22px',
                  fontSize: '14px',
                  fontWeight: 600,
                  borderRadius: '4px',
                  border: '1px solid rgba(255,255,255,0.28)',
                  color: '#FFFFFF',
                  textDecoration: 'none',
                  display: 'inline-flex',
                  alignItems: 'center',
                  backgroundColor: 'rgba(255,255,255,0.06)'
                }}
              >
                Schedule a Demo
              </Link>
            </div>
          </div>

          {/* 2. Sanitized Product Preview Card */}
          <div
            id="platform"
            style={{
              backgroundColor: '#FFFFFF',
              color: '#182B42',
              borderRadius: '8px',
              border: '1px solid #CBD5E1',
              boxShadow: '0 20px 45px rgba(0, 0, 0, 0.25)',
              overflow: 'hidden'
            }}
          >
            <div
              style={{
                padding: '10px 16px',
                backgroundColor: '#F8FAFC',
                borderBottom: '1px solid #E2E8F0',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                fontSize: '11px',
                color: '#64748B'
              }}
            >
              <span style={{ fontWeight: 700, color: '#172B45' }}>{BRANDING.productName} Workspace</span>
              <span>Illustrative Platform Preview</span>
            </div>
            <div style={{ padding: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', gap: '8px', flexWrap: 'wrap' }}>
                <div>
                  <div style={{ fontSize: '15px', fontWeight: 700, color: '#182B42' }}>Indian Company Research View</div>
                  <div style={{ fontSize: '11px', color: '#64748B' }}>Covered NSE & BSE Stocks • Source-Backed Insights</div>
                </div>
                <span style={{ fontSize: '11px', fontWeight: 600, padding: '3px 8px', borderRadius: '4px', backgroundColor: '#EBF2FA', color: '#285B9E' }}>
                  Evidence-Based
                </span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: '10px', marginBottom: '16px' }}>
                <div style={{ padding: '10px', backgroundColor: '#F8FAFC', border: '1px solid #E2E8F0', borderRadius: '4px' }}>
                  <div style={{ fontSize: '10px', color: '#64748B', fontWeight: 600 }}>PRICE TRENDS</div>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42', marginTop: '3px' }}>Price History</div>
                  <div style={{ fontSize: '10px', color: '#21865B', marginTop: '2px' }}>Interactive Charts</div>
                </div>
                <div style={{ padding: '10px', backgroundColor: '#F8FAFC', border: '1px solid #E2E8F0', borderRadius: '4px' }}>
                  <div style={{ fontSize: '10px', color: '#64748B', fontWeight: 600 }}>FINANCIALS</div>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42', marginTop: '3px' }}>Reports &amp; Ratios</div>
                  <div style={{ fontSize: '10px', color: '#285B9E', marginTop: '2px' }}>Source-Cited</div>
                </div>
                <div style={{ padding: '10px', backgroundColor: '#F8FAFC', border: '1px solid #E2E8F0', borderRadius: '4px' }}>
                  <div style={{ fontSize: '10px', color: '#64748B', fontWeight: 600 }}>PLANNING &amp; AI</div>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42', marginTop: '3px' }}>Budget &amp; Copilot</div>
                  <div style={{ fontSize: '10px', color: '#64748B', marginTop: '2px' }}>Plain English Q&amp;A</div>
                </div>
              </div>

              <div style={{ padding: '12px', backgroundColor: '#FAFCFE', border: '1px solid #DCE2E9', borderRadius: '4px' }}>
                <div style={{ fontSize: '11px', fontWeight: 700, color: '#172B45', marginBottom: '4px' }}>
                  Clear Company Research Brief &amp; Savings Planner
                </div>
                <p style={{ fontSize: '12px', color: '#64748B', lineHeight: 1.5, margin: 0 }}>
                  Brings together company profitability, market trends, official filings, curated news, investment risks, and an optional monthly budget planner in one workspace.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Customer Benefits & Value Proposition */}
      <section id="solutions" style={{ padding: '56px 20px', backgroundColor: '#FFFFFF', borderBottom: '1px solid #DCE2E9' }}>
        <div style={{ maxWidth: '1120px', margin: '0 auto' }}>
          <div style={{ maxWidth: '680px', marginBottom: '32px' }}>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#285B9E', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '6px' }}>
              Why {BRANDING.productName}
            </div>
            <h2 style={{ fontSize: '28px', fontWeight: 700, color: '#182B42', marginBottom: '10px' }}>
              Make sense of the market, not just the numbers.
            </h2>
            <p style={{ fontSize: '14px', color: '#64748B', lineHeight: 1.6 }}>
              Reading financial statements, charts, and market news across separate websites can feel overwhelming. {BRANDING.productName} turns company records into clear, traceable explanations alongside optional budget planning.
            </p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(250px, 100%), 1fr))', gap: '20px' }}>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <ShieldCheck size={22} color="#285B9E" style={{ marginBottom: '12px' }} />
              <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>Transparent Financial Evidence</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.6 }}>
                Financial ratios and risk indicators follow documented formulas with clear source attribution and explicit notes whenever underlying filings are unavailable.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Clock size={22} color="#285B9E" style={{ marginBottom: '12px' }} />
              <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>Understand Without Jargon</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.6 }}>
                Expandable plain-English definitions and an interactive AI Copilot explain what financial numbers mean before you form an opinion.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Layers size={22} color="#285B9E" style={{ marginBottom: '12px' }} />
              <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>Saved History &amp; Planning</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.6 }}>
                Access official company documents, explore hypothetical monthly budgets, compare businesses side by side, and revisit saved research reports anytime.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 4. Core Platform Capabilities */}
      <section style={{ padding: '56px 20px', backgroundColor: '#F5F7FA', borderBottom: '1px solid #DCE2E9' }}>
        <div style={{ maxWidth: '1120px', margin: '0 auto' }}>
          <div style={{ textAlign: 'center', maxWidth: '640px', margin: '0 auto 36px' }}>
            <h2 style={{ fontSize: '26px', fontWeight: 700, color: '#182B42', marginBottom: '10px' }}>
              Everything You Need to Research a Company
            </h2>
            <p style={{ fontSize: '14px', color: '#64748B', lineHeight: 1.6 }}>
              Six practical tools working together across financial performance, market history, news, risk, budget planning, and guided Q&amp;A.
            </p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(260px, 100%), 1fr))', gap: '16px' }}>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <BarChart3 size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>Company Financial Performance</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                Understand revenue growth, profit margins, return on equity, debt balance, and valuation ratios clearly.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Search size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>Historical Market Trends</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                View interactive price charts, trading volume, and moving averages across timeframes from 1 month to 5 years.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Newspaper size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>Company News &amp; Filings</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                Browse filtered financial journalism alongside official annual reports, quarterly results, and corporate disclosures.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <ShieldAlert size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>Investment Risks</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                Review historical peak-to-bottom drops, price volatility, balance-sheet leverage, and conflicting signals clearly.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Calculator size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>Investment Explorer</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                Explore hypothetical monthly contributions and see how many whole shares fit a sample budget using stored closing prices.
              </p>
            </div>
            <div className="enterprise-card" style={{ marginBottom: 0 }}>
              <Sparkles size={20} color="#285B9E" style={{ marginBottom: '10px' }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#182B42', marginBottom: '6px' }}>AI Copilot &amp; Saved Reports</h3>
              <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.55 }}>
                Ask plain-English questions anchored to active company data and revisit or export your saved research briefs anytime.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 5. Customer Journey */}
      <section style={{ padding: '56px 20px', backgroundColor: '#FFFFFF', borderBottom: '1px solid #DCE2E9' }}>
        <div style={{ maxWidth: '1120px', margin: '0 auto' }}>
          <h2 style={{ fontSize: '26px', fontWeight: 700, color: '#182B42', marginBottom: '10px', textAlign: 'center' }}>
            How {BRANDING.productName} Works: Plan → Explore → Understand → Evaluate
          </h2>
          <p style={{ fontSize: '13.5px', color: '#64748B', textAlign: 'center', marginBottom: '28px' }}>
            Budget planning is completely optional — start with a monthly plan or jump straight into exploring covered NSE and BSE companies.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: '16px' }}>
            {[
              {
                step: '01 · Plan (Optional)',
                title: 'Explore Your Budget',
                desc: 'Test hypothetical monthly contributions and check single-company allocation limits privately in your browser session.'
              },
              {
                step: '02 · Explore',
                title: 'Pick Covered Companies',
                desc: 'Search supported NSE or BSE companies, track favorites in your Watchlist, and inspect price trends and official filings.'
              },
              {
                step: '03 · Understand',
                title: 'Learn With Plain Context',
                desc: 'Read plain-English breakdowns of financial ratios, news updates, and downside risks, or ask AI Copilot directly.'
              },
              {
                step: '04 · Evaluate',
                title: 'Compare & Save Insights',
                desc: 'Compare companies side by side, review missing-data disclosures, and keep historical reports in your personal archive.'
              }
            ].map((item) => (
              <div
                key={item.step}
                style={{
                  padding: '20px',
                  borderRadius: '6px',
                  border: '1px solid #DCE2E9',
                  backgroundColor: '#F8FAFC'
                }}
              >
                <div style={{ fontSize: '12px', fontWeight: 700, color: '#285B9E', marginBottom: '8px' }}>
                  {item.step}
                </div>
                <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '8px' }}>{item.title}</h3>
                <p style={{ fontSize: '13px', color: '#64748B', lineHeight: 1.6, margin: 0 }}>{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 6. Intended Audience & Educational Boundary */}
      <section id="about" style={{ padding: '56px 20px', backgroundColor: '#F5F7FA', borderBottom: '1px solid #DCE2E9' }}>
        <div style={{ maxWidth: '1120px', margin: '0 auto', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(270px, 100%), 1fr))', gap: '32px', alignItems: 'center' }}>
          <div>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#285B9E', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '6px' }}>
              Research &amp; Learning First
            </div>
            <h2 style={{ fontSize: '26px', fontWeight: 700, color: '#182B42', marginBottom: '12px' }}>
              Built for curious investors and serious researchers.
            </h2>
            <p style={{ fontSize: '14px', color: '#64748B', lineHeight: 1.65, marginBottom: '16px' }}>
              {BRANDING.productName} prioritizes source traceability, deterministic financial calculations, and clear missing-data disclosures. It helps both everyday learners and experienced analysts inspect evidence before forming their own views — strictly for research and financial education, never personalized investment advice or trade execution.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px', color: '#182B42' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <CheckCircle2 size={16} color="#21865B" /> Strictly informational &amp; educational — no stock tips or trade orders
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <CheckCircle2 size={16} color="#21865B" /> Private per-user watchlists and saved research archives
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <CheckCircle2 size={16} color="#21865B" /> Transparent source attribution and missing-data disclosures
              </div>
            </div>
          </div>

          <div className="enterprise-card" style={{ marginBottom: 0 }}>
            <Briefcase size={24} color="#285B9E" style={{ marginBottom: '12px' }} />
            <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#182B42', marginBottom: '10px' }}>Who {BRANDING.productName} Is Designed For</h3>
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: '#64748B', lineHeight: 1.8 }}>
              <li><strong>First-time investors:</strong> Plain-English concepts and optional budget planning before putting money at risk.</li>
              <li><strong>Individual investors:</strong> Organized company financials, charts, news, and risk views in one personal workspace.</li>
              <li><strong>Financial analysts and researchers:</strong> Repeatable financial calculations, source tracking, and archived snapshots.</li>
              <li><strong>Students and financial learners:</strong> Transparent, hands-on learning across covered Indian equities.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* 7. Final Call to Action */}
      <section style={{ padding: '52px 20px', backgroundColor: '#FFFFFF', textAlign: 'center' }}>
        <div style={{ maxWidth: '640px', margin: '0 auto' }}>
          <h2 style={{ fontSize: '26px', fontWeight: 700, color: '#182B42', marginBottom: '10px' }}>
            Ready to explore companies with greater clarity?
          </h2>
          <p style={{ fontSize: '14px', color: '#64748B', marginBottom: '24px', lineHeight: 1.6 }}>
            Sign in or create an account to explore the workspace, or request a guided walkthrough.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '12px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={handleExplore}
              className="btn btn-primary"
              style={{ padding: '10px 22px', fontSize: '14px' }}
            >
              Explore the Platform
            </button>
            <Link
              to="/demo"
              className="btn btn-secondary"
              style={{ padding: '10px 22px', fontSize: '14px', textDecoration: 'none' }}
            >
              Schedule a Demo
            </Link>
          </div>
        </div>
      </section>
    </PublicLayout>
  );
}

export default LandingPage;
