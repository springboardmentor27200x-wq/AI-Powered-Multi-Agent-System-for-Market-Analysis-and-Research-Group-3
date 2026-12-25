import React from 'react';

export function Skeleton({ width = '100%', height = '20px', borderRadius = 'var(--radius-xs)', className = '' }) {
  return (
    <div
      className={`skeleton-loader ${className}`}
      style={{
        width,
        height,
        borderRadius,
        backgroundColor: '#E2E8F0',
        animation: 'pulse 1.5s ease-in-out infinite'
      }}
    />
  );
}
