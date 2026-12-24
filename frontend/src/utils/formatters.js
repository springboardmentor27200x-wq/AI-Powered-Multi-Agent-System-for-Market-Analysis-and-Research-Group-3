export function formatChangePercent(value) {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`;
  }
  if (typeof value === 'string' && value.trim()) return value;
  return '—';
}
