import React from 'react';

export function StatusIndicator({ status, label }) {
  const getDotColor = () => {
    switch (status?.toUpperCase()) {
      case 'AVAILABLE':
      case 'SUCCESS':
      case 'CONNECTED':
        return 'var(--color-positive)';
      case 'STALE':
      case 'WARNING':
        return 'var(--color-warning)';
      case 'IN_PROGRESS':
      case 'RUNNING':
        return 'var(--color-primary)';
      case 'FAILED':
      case 'DISCONNECTED':
        return 'var(--color-negative)';
      case 'RESTRICTED':
      case 'UNAVAILABLE':
      default:
        return 'var(--color-text-muted)';
    }
  };

  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
      <span
        style={{
          width: '8px',
          height: '8px',
          borderRadius: '50%',
          backgroundColor: getDotColor(),
          display: 'inline-block'
        }}
      />
      <span style={{ fontSize: '12px', fontWeight: 500, color: 'var(--color-text-secondary)' }}>
        {label || status}
      </span>
    </div>
  );
}
