/**
 * Pure presentation helper formatting the illustrative ₹10,000 peak-to-trough drawdown example (W2-QA-02).
 * Does not modify RiskAgent math; consumes RiskAgent's non-negative max_drawdown_pct magnitude (0..100).
 */

export function computeHypotheticalDrawdownExample(rawMaxDrawdownPct, initialAmountInr = 10000) {
  if (rawMaxDrawdownPct === null || rawMaxDrawdownPct === undefined || rawMaxDrawdownPct === '') {
    return { valid: false, reason: 'MISSING' };
  }
  const pct = Number(rawMaxDrawdownPct);
  if (!Number.isFinite(pct) || pct < 0 || pct > 100) {
    return { valid: false, reason: 'INVALID_RANGE' };
  }
  const base = Number(initialAmountInr);
  if (!Number.isFinite(base) || base <= 0) {
    return { valid: false, reason: 'INVALID_INITIAL' };
  }

  const lossAmount = Number(((base * pct) / 100).toFixed(2));
  const remainingValue = Number((base - lossAmount).toFixed(2));

  const fmtInr = (val) =>
    val.toLocaleString('en-IN', {
      minimumFractionDigits: Number.isInteger(val) ? 0 : 2,
      maximumFractionDigits: 2,
    });

  return {
    valid: true,
    drawdownPct: pct,
    initialAmount: base,
    lossAmount,
    remainingValue,
    initialFormatted: fmtInr(base),
    lossFormatted: fmtInr(lossAmount),
    remainingFormatted: fmtInr(remainingValue),
  };
}
