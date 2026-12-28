import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Calculator,
  PieChart,
  Activity,
  MessageSquare,
  ShieldAlert,
  Layers,
  Scale,
  Search,
  AlertTriangle,
  Info,
  ArrowRight,
  Sliders,
  BookOpen,
  CheckCircle2,
  Sparkles,
  Clock
} from 'lucide-react';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProgressiveDisclosureCard } from '../components/education/ProgressiveDisclosureCard';
import {
  QUICK_MONTHLY_AMOUNTS,
  DURATION_YEARS_OPTIONS,
  validateMonthlyBudget,
  computeMonthlyContributionPlan,
  computeAllocationSplit,
  computeShareAffordability,
  buildEligibleEquityRows,
} from '../utils/investmentExplorerMath';

function formatInr(amount) {
  if (amount === null || amount === undefined || !Number.isFinite(Number(amount))) return 'Unavailable';
  return `₹${Number(amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function getFreshnessMeta(status) {
  if (status === 'CURRENT_EOD') {
    return { label: 'Current EOD', cls: 'badge badge-success', isStale: false };
  }
  if (status === 'RECENT_TRADING_DAY') {
    return { label: 'Recent Trading Day', cls: 'badge badge-primary', isStale: false };
  }
  if (status === 'STALE' || status === 'DELAYED') {
    return { label: 'Past Closing Data', cls: 'badge badge-neutral', isStale: true };
  }
  return { label: 'Freshness Unconfirmed', cls: 'badge badge-neutral', isStale: true };
}

const LEARNING_CARDS = [
  {
    id: 'budget_vs_suitability',
    title: 'Investment Budget vs. Suitability',
    hasFormula: false,
    level1: 'Being able to afford a stock’s share price never proves that the company is financially strong or right for your goals.',
    level2: 'An investor might easily afford 20 shares of a struggling business while affording only 2 shares of a resilient company—business quality must always be researched separately.',
    level3: 'Affordability checks only how many whole shares fit your hypothetical budget; suitability depends on business fundamentals, risk tolerance, and time horizon.',
    limitations: 'EquityLens never recommends stocks or sizes your personal portfolio.',
  },
  {
    id: 'price_vs_valuation',
    title: 'Share Price vs. Company Valuation',
    hasFormula: true,
    level1: 'Share price is the market cost of 1 share; valuation multiples like P/E compare price against company profit.',
    level2: 'For example (hypothetical): a ₹3,500 stock can be less expensive on earnings than a ₹400 stock if it generates far higher profit per share.',
    level3: 'P/E Ratio = Closing Share Price / Earnings Per Share (vs. nominal price of 1 share).',
    limitations: 'Comparing share prices alone across different companies does not tell you which stock is cheaper.',
  },
  {
    id: 'diversification',
    title: 'Diversification & Concentration Risk',
    hasFormula: false,
    level1: 'Spreading your budget across unrelated sectors helps reduce the impact of a setback in any single company.',
    level2: 'Placing most of your monthly budget into one stock leaves all of that contribution exposed if that business faces a downturn.',
    level3: 'Remaining Budget highlights capital left outside a single-company allocation for diversification or cash reserves.',
    limitations: 'Diversification reduces single-company risk, though it cannot eliminate overall market risk.',
  },
  {
    id: 'risk_tolerance_capacity',
    title: 'Risk Tolerance vs. Risk Capacity',
    hasFormula: false,
    level1: 'Risk tolerance is how calmly you handle market swings; risk capacity is how much financial loss you can absorb without disrupting your goals.',
    level2: 'Reviewing a company’s largest historical drop alongside your timeline prevents taking risks your household finances cannot afford.',
    level3: 'Your comfort level and financial obligations together should guide how cautiously you evaluate stocks.',
    limitations: 'EquityLens does not collect personal income, savings, or liabilities.',
  },
  {
    id: 'long_term_sip',
    title: 'Long-Term Investing & SIP Method',
    hasFormula: true,
    level1: 'A Systematic Investment Plan (SIP) sets aside a fixed rupee sum regularly instead of trying to pick single-day lows.',
    level2: 'Regular monthly saving builds discipline and spreads purchases across changing market prices over several years.',
    level3: 'Total Contributions = Monthly Amount × 12 × Years (hypothetical capital contributed only).',
    limitations: 'Regular investing lowers timing risk but cannot guarantee profits during extended market declines.',
  },
  {
    id: 'stocks_mf_etf',
    title: 'Stocks, Mutual Funds & ETFs (Overview)',
    hasFormula: false,
    level1: 'Individual stocks give exposure to one business, whereas mutual funds and ETFs bundle many securities together.',
    level2: 'Many learners explore diversified funds alongside researching individual companies to avoid concentrating everything in one business.',
    level3: 'EquityLens covers individual Indian companies listed on NSE and BSE; mutual funds and ETFs are outside platform research scope.',
    limitations: 'Provided strictly for general financial learning—no fund ratings or brokerage orders are offered.',
  },
];

export function InvestmentExplorer() {
  const { selectedStock, selectStock } = useStock();
  const { syncPageContext, openCopilotWithPrompt } = useCopilotContext();
  const navigate = useNavigate();

  // Ephemeral calculator inputs strictly in React state (never persisted to DB, localStorage, or Gemini)
  const [monthlyInput, setMonthlyInput] = useState('10000');
  const [durationYears, setDurationYears] = useState(5);
  const [allocationPct, setAllocationPct] = useState(25);

  // Stored equity affordability table state (populated strictly via read-only endpoints)
  const [equities, setEquities] = useState([]);
  const [loadingEquities, setLoadingEquities] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [searchFilter, setSearchFilter] = useState('');
  const [sortBy, setSortBy] = useState('NAME_ASC'); // 'NAME_ASC' | 'PRICE_ASC' | 'AFFORDABILITY_DESC'
  const [navigatingTicker, setNavigatingTicker] = useState(null);

  useEffect(() => {
    syncPageContext({
      pageId: 'investment_explorer',
      stockId: selectedStock?.id ?? null,
      stockTicker: selectedStock?.ticker ?? null,
      stockExchange: selectedStock?.exchange ?? null,
      analysisPeriod: '1y',
      workflowId: null,
      resultId: null,
      isHistorical: false,
    });
  }, [selectedStock?.id, selectedStock?.ticker, selectedStock?.exchange, syncPageContext]);

  // Read-only fetch of already-stored equity prices (never initializes stocks or triggers research)
  useEffect(() => {
    let active = true;
    async function loadStoredEquities() {
      setLoadingEquities(true);
      setLoadError(null);
      try {
        const [watchRes, recentRes, overviewRes] = await Promise.allSettled([
          api.getWatchlist(),
          api.getRecentCompanies(),
          api.getMarketOverview({ refresh: false }),
        ]);

        if (!active) return;

        const wItems = watchRes.status === 'fulfilled' ? (watchRes.value?.items || []) : [];
        const rItems = recentRes.status === 'fulfilled' ? (recentRes.value?.items || []) : [];
        const oVal = overviewRes.status === 'fulfilled' ? overviewRes.value : {};

        const merged = buildEligibleEquityRows({
          watchlistItems: wItems,
          recentItems: rItems,
          movers: oVal?.movers || {},
          mostSearchedItems: oVal?.most_searched?.items || [],
        });

        setEquities(merged);
      } catch (err) {
        if (active) setLoadError(err?.message || 'Unable to load stored equity prices.');
      } finally {
        if (active) setLoadingEquities(false);
      }
    }

    loadStoredEquities();
    return () => {
      active = false;
    };
  }, []);

  const budgetCheck = useMemo(() => validateMonthlyBudget(monthlyInput), [monthlyInput]);
  const validMonthly = budgetCheck.valid ? budgetCheck.value : 0;

  const plan = useMemo(
    () => computeMonthlyContributionPlan(validMonthly, durationYears),
    [validMonthly, durationYears]
  );

  const allocSplit = useMemo(
    () => computeAllocationSplit(validMonthly, allocationPct),
    [validMonthly, allocationPct]
  );

  const computedRows = useMemo(() => {
    const q = searchFilter.trim().toLowerCase();
    const mapped = equities
      .map((eq) => {
        const aff = computeShareAffordability(allocSplit.allocatedAmount, eq.latest_price);
        return {
          ...eq,
          ...(aff || {
            affordableQuantity: null,
            estimatedPurchaseAmount: null,
            remainingAllocation: null,
          }),
        };
      })
      .filter((eq) => eq.affordableQuantity !== null)
      .filter((eq) => {
        if (!q) return true;
        return (
          eq.ticker.toLowerCase().includes(q) ||
          eq.company_name.toLowerCase().includes(q) ||
          (eq.sector && eq.sector.toLowerCase().includes(q))
        );
      });

    if (sortBy === 'PRICE_ASC') {
      mapped.sort((a, b) => a.latest_price - b.latest_price || a.ticker.localeCompare(b.ticker));
    } else if (sortBy === 'NAME_ASC') {
      mapped.sort((a, b) => a.company_name.localeCompare(b.company_name));
    } else {
      mapped.sort(
        (a, b) => (b.affordableQuantity - a.affordableQuantity) || a.company_name.localeCompare(b.company_name)
      );
    }
    return mapped;
  }, [equities, allocSplit.allocatedAmount, searchFilter, sortBy]);

  const handleOpenCompanyResearch = async (row, targetPath = '/app/overview') => {
    if (navigatingTicker) return;
    setNavigatingTicker(row.ticker);
    try {
      await selectStock(row.ticker, row.exchange, null, null, null, 'INVESTMENT_EXPLORER');
      navigate(targetPath);
    } catch {
      setNavigatingTicker(null);
    }
  };

  return (
    <ErrorBoundary fallbackTitle="Investment Explorer Notice">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Header & Purpose Disclosure */}
        <div
          className="enterprise-card"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '14px',
            marginBottom: 0,
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Investment Explorer &amp; Budget Planner
              </h1>
              <span className="badge badge-primary">Educational Planning Tool</span>
            </div>
            <p style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)', marginTop: '4px', maxWidth: '760px' }}>
              Explore how a hypothetical monthly budget translates into total contributions and how many whole shares fit at latest available closing prices. Your investment budget stays in this browser session and is not saved to your account.
            </p>
          </div>

          <button
            type="button"
            onClick={() =>
              openCopilotWithPrompt({
                prompt: 'What is the difference between share price and company valuation?',
                metricLabel: 'Share Price vs Valuation',
              })
            }
            className="btn btn-secondary"
            style={{ fontSize: '12px' }}
          >
            <Sparkles size={13} color="#285B9E" />
            <span>Ask Copilot About Valuation</span>
          </button>
        </div>

        {/* Concise Affordability Disclaimer + Collapsible 3-Step Guide */}
        <div
          style={{
            padding: '10px 14px',
            backgroundColor: '#F8FAFC',
            border: '1px solid #E2E8F0',
            borderLeft: '3px solid var(--color-primary)',
            borderRadius: '4px',
            fontSize: '12px',
            color: '#334155',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '8px',
          }}
        >
          <span>
            <strong>Key Distinction:</strong> Affordability tells you whether a share fits within your budget — not suitability for investment. Adjustments stay private in this session ({selectedStock ? `active workspace target: ${selectedStock.exchange}: ${selectedStock.ticker}` : 'workspace independent'}).
          </span>
        </div>

        <details
          className="enterprise-card"
          style={{
            marginBottom: 0,
            padding: '8px 14px',
            backgroundColor: '#FAFCFE',
            borderLeft: '4px solid var(--color-primary)',
          }}
        >
          <summary style={{ cursor: 'pointer', fontSize: '12px', fontWeight: 600, color: '#182B42' }}>
            How This Planner Works (3-Step Educational Guide &amp; Worked Example)
          </summary>
          <div style={{ marginTop: '10px', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))', gap: '12px', marginBottom: '10px' }}>
            <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-primary)', textTransform: 'uppercase' }}>Stage 1</div>
              <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42' }}>1. Plan your monthly budget</div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>Choose a monthly amount and duration to see total rupees saved over time (not investment returns).</div>
            </div>
            <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-primary)', textTransform: 'uppercase' }}>Stage 2</div>
              <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42' }}>2. Explore what your allocation could buy</div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>Test dedicating a percentage (e.g. 25%) to one stock and check whole shares at latest closing prices.</div>
            </div>
            <div style={{ padding: '10px 12px', backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-primary)', textTransform: 'uppercase' }}>Stage 3</div>
              <div style={{ fontSize: '13px', fontWeight: 700, color: '#182B42' }}>3. Research companies before making decisions</div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>Review financials, risks, and filings before forming any view.</div>
            </div>
          </div>
          <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
            Hypothetical Worked Example: ₹10,000/mo × 25% = ₹2,500 split (₹7,500 remaining unallocated budget).
          </div>
        </details>

        {/* Section A & Section B Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '16px' }}>
          {/* Section A — Monthly Investment Planning */}
          <section aria-labelledby="sec-a-heading" className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
              <div className="card-title" id="sec-a-heading">
                <Calculator size={16} color="var(--color-primary)" />
                <span>1. Plan Your Monthly Budget</span>
              </div>
              <span className="badge badge-neutral">Optional Planner</span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label htmlFor="monthly-budget-input" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Monthly Investment Budget (₹)
                </label>
                <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
                  Hypothetical amount you consider setting aside each month before testing share prices.
                </div>
                <input
                  id="monthly-budget-input"
                  type="number"
                  min={0}
                  step={500}
                  value={monthlyInput}
                  onChange={(e) => setMonthlyInput(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '9px 12px',
                    fontSize: '14px',
                    fontWeight: 600,
                    border: `1px solid ${budgetCheck.valid ? 'var(--color-border)' : 'var(--color-negative)'}`,
                    borderRadius: 'var(--radius-xs)',
                    color: 'var(--color-text-primary)',
                  }}
                />
                {!budgetCheck.valid && (
                  <div role="alert" style={{ fontSize: '11.5px', color: 'var(--color-negative)', marginTop: '4px' }}>
                    {budgetCheck.error}
                  </div>
                )}

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
                  {QUICK_MONTHLY_AMOUNTS.map((amt) => {
                    const isSelected = validMonthly === amt && budgetCheck.valid;
                    return (
                      <button
                        key={amt}
                        type="button"
                        onClick={() => setMonthlyInput(String(amt))}
                        style={{
                          padding: '5px 10px',
                          fontSize: '11.5px',
                          fontWeight: 600,
                          borderRadius: '4px',
                          border: `1px solid ${isSelected ? '#285B9E' : '#CBD5E1'}`,
                          backgroundColor: isSelected ? '#EBF2FA' : '#F8FAFC',
                          color: isSelected ? '#1E467B' : '#334155',
                          cursor: 'pointer',
                        }}
                      >
                        ₹{amt.toLocaleString('en-IN')}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <div style={{ fontSize: '12px', fontWeight: 600, color: '#334155', marginBottom: '6px' }}>
                  Contribution Duration
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  {DURATION_YEARS_OPTIONS.map((yr) => {
                    const isSelected = durationYears === yr;
                    return (
                      <button
                        key={yr}
                        type="button"
                        onClick={() => setDurationYears(yr)}
                        style={{
                          padding: '6px 12px',
                          fontSize: '12px',
                          fontWeight: 600,
                          borderRadius: '4px',
                          border: `1px solid ${isSelected ? '#285B9E' : '#CBD5E1'}`,
                          backgroundColor: isSelected ? '#172B45' : '#FFFFFF',
                          color: isSelected ? '#FFFFFF' : '#334155',
                          cursor: 'pointer',
                        }}
                      >
                        {yr} {yr === 1 ? 'Year' : 'Years'}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', paddingTop: '6px' }}>
                <div style={{ padding: '12px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>Annual Contribution</div>
                  <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, color: 'var(--color-text-primary)', marginTop: '3px' }}>
                    {formatInr(plan.annualContribution)}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#64748B', marginTop: '3px' }}>Monthly budget × 12 months</div>
                </div>
                <div style={{ padding: '12px', backgroundColor: '#EFF6FF', border: '1px solid #BFDBFE', borderRadius: '4px' }}>
                  <div style={{ fontSize: '11px', color: '#1E467B', fontWeight: 600 }}>
                    Total Contributions ({plan.durationYears}Y)
                  </div>
                  <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, color: '#172B45', marginTop: '3px' }}>
                    {formatInr(plan.totalContribution)}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#334155', marginTop: '3px' }}>Cash set aside only — not returns</div>
                </div>
              </div>

              <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Info size={12} color="#285B9E" style={{ flexShrink: 0 }} />
                <span>Total contributions equal monthly savings multiplied by months (`monthly × 12 × years`). This is not projected investment returns or guaranteed future portfolio value.</span>
              </div>
            </div>
          </section>

          {/* Section B — Hypothetical Allocation Simulator */}
          <section aria-labelledby="sec-b-heading" className="enterprise-card" style={{ marginBottom: 0 }}>
            <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
              <div className="card-title" id="sec-b-heading">
                <Sliders size={16} color="var(--color-primary)" />
                <span>2. Single-Company Allocation</span>
              </div>
              <span className="badge badge-neutral">Hypothetical Split</span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                  <label htmlFor="alloc-pct-range" style={{ fontSize: '12px', fontWeight: 600, color: '#334155' }}>
                    Allocation Percentage (One Company)
                  </label>
                  <span className="tabular-nums" style={{ fontSize: '13px', fontWeight: 700, color: '#1E467B' }}>
                    {allocSplit.allocationPct}%
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <input
                    id="alloc-pct-range"
                    className="equitylens-range"
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={allocSplit.allocationPct}
                    onChange={(e) => setAllocationPct(Number(e.target.value))}
                    style={{ flex: 1, cursor: 'pointer' }}
                  />
                  <input
                    type="number"
                    aria-label="Allocation percentage numeric input"
                    min={0}
                    max={100}
                    value={allocationPct}
                    onChange={(e) => {
                      const v = e.target.value === '' ? 0 : Math.min(100, Math.max(0, Number(e.target.value)));
                      setAllocationPct(Number.isFinite(v) ? v : 0);
                    }}
                    style={{
                      width: '68px',
                      padding: '5px 8px',
                      fontSize: '12.5px',
                      border: '1px solid var(--color-border)',
                      borderRadius: '4px',
                      textAlign: 'right',
                    }}
                  />
                </div>
              </div>

              {/* Accessible Visual Allocation Bar */}
              <div>
                <div
                  role="progressbar"
                  aria-label="Hypothetical single-company allocation percentage"
                  aria-valuenow={allocSplit.allocationPct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  style={{
                    height: '12px',
                    width: '100%',
                    backgroundColor: '#E2E8F0',
                    borderRadius: '999px',
                    overflow: 'hidden',
                    display: 'flex',
                  }}
                >
                  <div
                    style={{
                      width: `${allocSplit.allocationPct}%`,
                      backgroundColor: allocSplit.allocationPct > 50 ? '#D97706' : '#285B9E',
                      transition: 'width 0.15s ease',
                    }}
                  />
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: 'var(--color-text-secondary)', marginTop: '5px' }}>
                  <span>Hypothetical Single Stock ({allocSplit.allocationPct}%)</span>
                  <span>Remaining Budget ({Math.round((100 - allocSplit.allocationPct) * 100) / 100}%)</span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div style={{ padding: '12px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>Allocated Amount</div>
                  <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, color: '#182B42', marginTop: '3px' }}>
                    {formatInr(allocSplit.allocatedAmount)}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#64748B', marginTop: '3px' }}>Rupees tested per row below</div>
                </div>
                <div style={{ padding: '12px', backgroundColor: '#F8FAFC', border: '1px solid var(--color-border-subtle)', borderRadius: '4px' }}>
                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 600 }}>Remaining Monthly Budget</div>
                  <div className="tabular-nums" style={{ fontSize: '17px', fontWeight: 700, color: '#475569', marginTop: '3px' }}>
                    {formatInr(allocSplit.remainingAmount)}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#64748B', marginTop: '3px' }}>Kept unallocated from monthly plan</div>
                </div>
              </div>

              <div
                style={{
                  padding: '9px 11px',
                  borderRadius: '4px',
                  backgroundColor: allocSplit.allocationPct > 50 ? '#FFFBEB' : '#F8FAFC',
                  border: `1px solid ${allocSplit.allocationPct > 50 ? '#FDE68A' : '#E2E8F0'}`,
                  fontSize: '11.5px',
                  color: allocSplit.allocationPct > 50 ? '#92400E' : '#475569',
                }}
              >
                <strong>Diversification Note:</strong> Putting a high share of your monthly budget into one company increases risk if that business slows down. For example (hypothetical), keeping single-stock exposure smaller leaves room for diversification or cash reserves.
              </div>
            </div>
          </section>
        </div>

        {/* Section C — Company Affordability Explorer */}
        <section aria-labelledby="sec-c-heading" className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header" style={{ flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <div className="card-title" id="sec-c-heading">
                <CheckCircle2 size={16} color="var(--color-primary)" />
                <span>Whole-Share Affordability Explorer (Latest Available Closing Prices)</span>
              </div>
              <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)', marginTop: '3px' }}>
                Showing {computedRows.length} covered {computedRows.length === 1 ? 'company' : 'companies'} with available closing prices from your Watchlist, recent searches, and stored market records (limited covered list—not every NSE/BSE company).
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <div style={{ position: 'relative' }}>
                <Search size={13} style={{ position: 'absolute', left: '9px', top: '50%', transform: 'translateY(-50%)', color: '#94A3B8' }} />
                <input
                  type="text"
                  aria-label="Filter affordable companies"
                  placeholder="Filter ticker, name, sector..."
                  value={searchFilter}
                  onChange={(e) => setSearchFilter(e.target.value)}
                  style={{
                    padding: '6px 10px 6px 28px',
                    fontSize: '12px',
                    border: '1px solid var(--color-border)',
                    borderRadius: '4px',
                  }}
                />
              </div>

              <select
                aria-label="Sort affordability table"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                style={{
                  padding: '6px 10px',
                  fontSize: '12px',
                  border: '1px solid var(--color-border)',
                  borderRadius: '4px',
                  backgroundColor: '#FFFFFF',
                }}
              >
                <option value="NAME_ASC">Sort: Company Name (A → Z)</option>
                <option value="PRICE_ASC">Sort: Share Price (Low → High)</option>
                <option value="AFFORDABILITY_DESC">Sort: Whole Shares (High → Low)</option>
              </select>
            </div>
          </div>

          {/* Mandatory Affordability Boundary Disclosures */}
          <div
            style={{
              padding: '10px 14px',
              backgroundColor: '#F8FAFC',
              border: '1px solid #E2E8F0',
              borderRadius: '4px',
              marginBottom: '14px',
              fontSize: '11.5px',
              color: '#475569',
              display: 'flex',
              alignItems: 'flex-start',
              gap: '8px',
              lineHeight: 1.5,
            }}
          >
            <Info size={14} color="var(--color-primary)" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>Independent Row Explanation:</strong> Every company row below independently tests the same <strong>{formatInr(allocSplit.allocatedAmount)}</strong> allocation at its latest available unadjusted closing price (market indices excluded). Displayed rows do <strong>not</strong> form a combined portfolio. <strong>Whole Shares</strong> = whole shares fitting inside {formatInr(allocSplit.allocatedAmount)}; <strong>Remaining Budget / Unused Allocation</strong> = cash left over after that hypothetical purchase. Brokerage, STT, GST, and stamp duty are excluded, and live market prices may differ. <strong>Affordability tells you whether a share fits within your budget. It does not tell you whether the investment is suitable for you.</strong>
            </div>
          </div>

          {loadError && (
            <div style={{ padding: '12px', backgroundColor: '#FDF1F1', border: '1px solid #F9D5D5', borderRadius: '4px', color: '#C43D3D', fontSize: '12.5px', marginBottom: '12px' }}>
              {loadError}
            </div>
          )}

          {loadingEquities ? (
            <div style={{ padding: '24px', textAlign: 'center', fontSize: '13px', color: 'var(--color-text-secondary)' }}>
              Loading stored equity price observations...
            </div>
          ) : computedRows.length === 0 ? (
            <div style={{ padding: '28px', textAlign: 'center', fontSize: '13px', color: 'var(--color-text-secondary)' }}>
              No stored equities currently match your filter with valid unadjusted market prices. Visit{' '}
              <button
                type="button"
                onClick={() => navigate('/app/stock-explorer')}
                style={{ background: 'none', border: 'none', color: '#285B9E', fontWeight: 600, cursor: 'pointer', textDecoration: 'underline' }}
              >
                Stock Explorer
              </button>{' '}
              or your{' '}
              <button
                type="button"
                onClick={() => navigate('/app/watchlist')}
                style={{ background: 'none', border: 'none', color: '#285B9E', fontWeight: 600, cursor: 'pointer', textDecoration: 'underline' }}
              >
                Watchlist
              </button>{' '}
              to initialize stored company prices first.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table className="enterprise-table" style={{ width: '100%', fontSize: '12.5px' }}>
                <thead>
                  <tr>
                    <th>Company</th>
                    <th>Sector</th>
                    <th title="Actual unadjusted closing market price from the recorded session date">Closing Share Price</th>
                    <th>Date &amp; Data Freshness</th>
                    <th title="Whole shares fitting within your allocated rupee amount (floor division)">Whole Shares</th>
                    <th title="Whole shares multiplied by latest closing price">Est. Purchase</th>
                    <th title="Unused allocation cash left over after whole-share purchase">Unused Allocation</th>
                    <th>Research</th>
                  </tr>
                </thead>
                <tbody>
                  {computedRows.map((row) => {
                    const fresh = getFreshnessMeta(row.freshness_status);
                    return (
                      <tr key={row.stock_id}>
                        <td>
                          <div style={{ fontWeight: 700, color: 'var(--color-text-primary)' }}>{row.company_name}</div>
                          <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                            {row.exchange}: {row.ticker}
                          </div>
                        </td>
                        <td style={{ color: 'var(--color-text-secondary)' }}>{row.sector}</td>
                        <td className="tabular-nums" style={{ fontWeight: 600 }}>
                          {formatInr(row.latest_price)}
                        </td>
                        <td>
                          <div style={{ fontSize: '11.5px', display: 'flex', alignItems: 'center', gap: '5px' }}>
                            <Clock size={11} color="#64748B" />
                            <span>{row.observation_date || 'Date unrecorded'}</span>
                          </div>
                          <div style={{ marginTop: '3px' }}>
                            <span className={fresh.cls} style={{ fontSize: '10px' }}>
                              {fresh.label}
                            </span>
                            {fresh.isStale && (
                              <span style={{ display: 'block', fontSize: '10px', color: '#92400E', marginTop: '2px' }}>
                                Historical illustration only
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="tabular-nums">
                          <span style={{ fontSize: '15px', fontWeight: 700, color: row.affordableQuantity > 0 ? '#172B45' : '#64748B' }}>
                            {row.affordableQuantity}
                          </span>{' '}
                          <span style={{ fontSize: '11px', color: '#64748B' }}>shares</span>
                        </td>
                        <td className="tabular-nums">{formatInr(row.estimatedPurchaseAmount)}</td>
                        <td className="tabular-nums" style={{ color: '#475569' }}>{formatInr(row.remainingAllocation)}</td>
                        <td>
                          <button
                            type="button"
                            disabled={Boolean(navigatingTicker)}
                            onClick={() => handleOpenCompanyResearch(row, '/app/comprehensive-research')}
                            className="btn btn-secondary"
                            style={{ padding: '4px 9px', fontSize: '11px' }}
                          >
                            <span>{navigatingTicker === row.ticker ? 'Opening...' : 'Research'}</span>
                            <ArrowRight size={11} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Section D — Financial Learning (Collapsed by Default) */}
        <details className="enterprise-card" style={{ marginBottom: 0, padding: '10px 16px' }}>
          <summary style={{ cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '13px', fontWeight: 700, color: '#182B42' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '7px' }}>
              <BookOpen size={15} color="var(--color-primary)" />
              <span>Financial Concepts Explained ({LEARNING_CARDS.length} Topics — Expand Guide)</span>
            </span>
          </summary>

          <div style={{ marginTop: '12px', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(280px, 100%), 1fr))', gap: '10px' }}>
            {LEARNING_CARDS.map((card) => (
              <ProgressiveDisclosureCard
                key={card.id}
                title={card.title}
                hasFormula={card.hasFormula}
                level1={card.level1}
                level2={card.level2}
                level3={card.level3}
                limitations={card.limitations}
                compact={false}
              />
            ))}
          </div>
        </details>

        {/* Section E — Explicit Research Navigation */}
        <section aria-labelledby="sec-e-heading" className="enterprise-card" style={{ marginBottom: 0 }}>
          <div className="card-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
            <div className="card-title" id="sec-e-heading">
              <Layers size={16} color="var(--color-primary)" />
              <span>3. Research Companies Before Making Decisions</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              {selectedStock && (
                <span className="badge badge-primary">
                  Active Company: {selectedStock.exchange}: {selectedStock.ticker}
                </span>
              )}
              <button
                type="button"
                onClick={() =>
                  openCopilotWithPrompt({
                    prompt: 'What is the difference between affordability and suitability?',
                    metricLabel: 'Affordability vs Suitability',
                  })
                }
                className="btn btn-secondary"
                style={{ fontSize: '11.5px', padding: '4px 10px' }}
              >
                <Sparkles size={12} color="#285B9E" />
                <span>Ask Copilot: Affordability vs Suitability</span>
              </button>
            </div>
          </div>
          <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', marginBottom: '12px' }}>
            Changing your budget or allocation above stays private to this screen and never triggers automated analysis. Choose any page below when you are ready to inspect a company in depth:
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
            {[
              { label: 'Stock Explorer', path: '/app/stock-explorer', icon: Search },
              { label: 'Fundamental Analysis', path: '/app/agents/fundamental', icon: PieChart },
              { label: 'Technical Analysis', path: '/app/agents/technical', icon: Activity },
              { label: 'News & Sentiment', path: '/app/agents/sentiment', icon: MessageSquare },
              { label: 'Risk Analysis', path: '/app/agents/risk', icon: ShieldAlert },
              { label: 'Comprehensive Research', path: '/app/comprehensive-research', icon: Layers },
              { label: 'Compare Companies', path: '/app/compare-stocks', icon: Scale },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.path}
                  type="button"
                  onClick={() => navigate(item.path)}
                  className="btn btn-secondary"
                  style={{ fontSize: '12px' }}
                >
                  <Icon size={13} color="#285B9E" />
                  <span>{item.label}</span>
                  <ArrowRight size={11} />
                </button>
              );
            })}
          </div>
        </section>
      </div>
    </ErrorBoundary>
  );
}
