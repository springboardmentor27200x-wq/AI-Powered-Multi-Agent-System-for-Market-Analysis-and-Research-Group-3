/**
 * Pure Deterministic Calculation Helpers for Investment Explorer (Phase 5A.2 — Category C).
 * Strictly client-side budget planning & whole-share affordability arithmetic:
 *  - Zero return projections or future stock price predictions.
 *  - Zero Gemini calls, zero persistence, zero provider calls.
 */

export const MAX_MONTHLY_BUDGET_INR = 100000000; // ₹10 Cr upper sanity bound
export const QUICK_MONTHLY_AMOUNTS = [5000, 10000, 20000, 30000, 50000];
export const DURATION_YEARS_OPTIONS = [1, 3, 5, 10];

const KNOWN_INDEX_TICKERS = new Set(['NIFTY50', 'SENSEX', 'NIFTYBANK', 'INDIAVIX']);
const KNOWN_INDEX_EXCHANGES = new Set(['NSE_INDEX', 'BSE_INDEX', 'INDEX']);

function roundCurrency(val) {
  return Math.round((val + Number.EPSILON) * 100) / 100;
}

/**
 * Validates finite non-negative monthly budget input within bounded range.
 */
export function validateMonthlyBudget(rawInput) {
  if (rawInput === '' || rawInput === null || rawInput === undefined) {
    return { valid: false, value: 0, error: 'Enter a monthly investment budget (₹0 or above).' };
  }
  const num = typeof rawInput === 'number' ? rawInput : Number(String(rawInput).trim());
  if (!Number.isFinite(num) || Number.isNaN(num)) {
    return { valid: false, value: 0, error: 'Please enter a valid finite rupee amount.' };
  }
  if (num < 0) {
    return { valid: false, value: 0, error: 'Monthly investment amount cannot be negative.' };
  }
  if (num > MAX_MONTHLY_BUDGET_INR) {
    return {
      valid: false,
      value: 0,
      error: `Monthly amount must not exceed ₹${MAX_MONTHLY_BUDGET_INR.toLocaleString('en-IN')}.`,
    };
  }
  return { valid: true, value: roundCurrency(num), error: null };
}

/**
 * Computes annual and cumulative contributions (strictly contributions, never investment returns).
 */
export function computeMonthlyContributionPlan(monthlyAmount, durationYears) {
  const safeMonthly = Number.isFinite(monthlyAmount) && monthlyAmount >= 0 ? monthlyAmount : 0;
  const safeYears = Number.isFinite(durationYears) && durationYears > 0 ? durationYears : 1;
  const annualContribution = roundCurrency(safeMonthly * 12);
  const totalContribution = roundCurrency(annualContribution * safeYears);
  return {
    monthlyAmount: roundCurrency(safeMonthly),
    durationYears: safeYears,
    annualContribution,
    totalContribution,
  };
}

/**
 * Splits monthly budget manually using user-chosen allocation percentage (0–100).
 */
export function computeAllocationSplit(monthlyBudget, rawPercentage) {
  const safeBudget = Number.isFinite(monthlyBudget) && monthlyBudget >= 0 ? monthlyBudget : 0;
  const numPct = Number(rawPercentage);
  const pct = Number.isFinite(numPct) ? Math.min(100, Math.max(0, numPct)) : 0;
  const allocatedAmount = roundCurrency((safeBudget * pct) / 100);
  const remainingAmount = roundCurrency(Math.max(0, safeBudget - allocatedAmount));
  return {
    allocationPct: roundCurrency(pct),
    allocatedAmount,
    remainingAmount,
  };
}

/**
 * Computes independent whole-share affordability against unadjusted EOD share price.
 * Returns null if sharePrice is missing, non-finite, or <= 0.
 */
export function computeShareAffordability(allocatedAmount, sharePrice) {
  const alloc = Number(allocatedAmount);
  const price = Number(sharePrice);
  if (!Number.isFinite(alloc) || alloc < 0 || !Number.isFinite(price) || price <= 0) {
    return null;
  }
  const affordableQuantity = Math.floor(alloc / price);
  const estimatedPurchaseAmount = roundCurrency(affordableQuantity * price);
  const remainingAllocation = roundCurrency(Math.max(0, alloc - estimatedPurchaseAmount));
  return {
    affordableQuantity,
    estimatedPurchaseAmount,
    remainingAllocation,
  };
}

/**
 * Derives conservative EOD freshness status label from observation date when backend
 * freshness_status is unavailable (e.g. movers/most-searched summary items).
 */
export function inferFreshnessStatus(rawFreshness, observationDateIso, nowRef = new Date()) {
  if (rawFreshness) return rawFreshness;
  if (!observationDateIso) return 'NO_DATA';
  const obs = new Date(`${String(observationDateIso).slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(obs.getTime())) return 'UNKNOWN';
  const diffDays = Math.floor((nowRef.getTime() - obs.getTime()) / (1000 * 60 * 60 * 24));
  if (diffDays <= 3) return 'CURRENT_EOD';
  if (diffDays <= 5) return 'RECENT_TRADING_DAY';
  return 'STALE';
}

/**
 * Deduplicates stored equity entries from read-only endpoints, excluding market indices
 * and companies without valid finite positive unadjusted closing prices.
 */
export function buildEligibleEquityRows({ watchlistItems = [], recentItems = [], movers = {}, mostSearchedItems = [] }) {
  const byStockId = new Map();

  const absorb = (item, sourceTag) => {
    if (!item || item.stock_id == null) return;
    const ticker = String(item.ticker || '').trim().toUpperCase();
    const exchange = String(item.exchange || 'NSE').trim().toUpperCase();
    const instrType = String(item.instrument_type || 'EQUITY').trim().toUpperCase();
    if (
      instrType !== 'EQUITY' ||
      KNOWN_INDEX_TICKERS.has(ticker) ||
      KNOWN_INDEX_EXCHANGES.has(exchange)
    ) {
      return;
    }

    const rawPrice = item.latest_price;
    const priceNum = rawPrice === null || rawPrice === undefined ? NaN : Number(rawPrice);
    if (!Number.isFinite(priceNum) || priceNum <= 0) {
      return;
    }

    const sid = Number(item.stock_id);
    const existing = byStockId.get(sid);
    const obsDate = item.latest_trading_date || item.observation_date || null;
    const freshness = inferFreshnessStatus(item.freshness_status, obsDate);

    if (!existing) {
      byStockId.set(sid, {
        stock_id: sid,
        ticker,
        company_name: item.company_name || item.name || ticker,
        exchange,
        sector: item.sector || 'Unavailable',
        latest_price: roundCurrency(priceNum),
        observation_date: obsDate,
        freshness_status: freshness,
        sourceTags: [sourceTag],
      });
    } else {
      if (!existing.sector || existing.sector === 'Unavailable') {
        if (item.sector) existing.sector = item.sector;
      }
      if (!existing.sourceTags.includes(sourceTag)) {
        existing.sourceTags.push(sourceTag);
      }
      if (item.freshness_status && (existing.freshness_status === 'UNKNOWN' || !existing.freshness_status)) {
        existing.freshness_status = item.freshness_status;
      }
    }
  };

  for (const it of watchlistItems || []) absorb(it, 'Watchlist');
  for (const it of recentItems || []) absorb(it, 'Recent');
  for (const it of mostSearchedItems || []) absorb(it, 'Popular Search');
  for (const it of movers?.gainers || []) absorb(it, 'Market Stored');
  for (const it of movers?.losers || []) absorb(it, 'Market Stored');
  for (const it of movers?.most_active || []) absorb(it, 'Market Stored');

  return Array.from(byStockId.values());
}
