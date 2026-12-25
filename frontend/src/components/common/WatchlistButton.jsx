import React from 'react';
import { Bookmark, Check } from 'lucide-react';

export function WatchlistButton({
  isSaved = false,
  isBusy = false,
  onClick,
  compact = false,
}) {
  return (
    <button
      type="button"
      disabled={isBusy}
      onClick={onClick}
      className={isSaved ? 'btn btn-secondary' : 'btn btn-secondary'}
      title={isSaved ? 'Remove from personal watchlist' : 'Add to personal watchlist'}
      aria-pressed={isSaved}
      style={{
        fontSize: compact ? '11px' : '12px',
        padding: compact ? '3px 8px' : '5px 10px',
        borderColor: isSaved ? 'var(--color-primary)' : 'var(--color-border)',
        backgroundColor: isSaved ? '#EFF6FF' : '#FFFFFF',
        color: isSaved ? 'var(--color-primary)' : 'var(--color-text-primary)',
        display: 'inline-flex',
        alignItems: 'center',
        gap: '5px',
      }}
    >
      {isSaved ? <Check size={compact ? 12 : 13} /> : <Bookmark size={compact ? 12 : 13} />}
      <span>{isBusy ? 'Saving...' : isSaved ? 'In Watchlist' : 'Watchlist'}</span>
    </button>
  );
}
