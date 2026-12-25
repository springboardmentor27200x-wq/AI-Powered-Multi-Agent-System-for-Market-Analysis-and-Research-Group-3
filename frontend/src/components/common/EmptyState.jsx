import React from 'react';
import { AlertCircle } from 'lucide-react';

export function EmptyState({ icon: Icon = AlertCircle, title, description, action }) {
  return (
    <div
      style={{
        textAlign: 'center',
        padding: '48px 24px',
        backgroundColor: '#FFFFFF',
        borderRadius: 'var(--radius-sm)',
        border: '1px dashed var(--color-border)',
        margin: '16px 0'
      }}
    >
      <div style={{ display: 'inline-flex', padding: '12px', borderRadius: '50%', backgroundColor: '#F1F5F9', marginBottom: '12px' }}>
        <Icon size={24} color="var(--color-text-secondary)" />
      </div>
      <h3 style={{ fontSize: '15px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '4px' }}>
        {title}
      </h3>
      <p style={{ fontSize: '13px', color: 'var(--color-text-secondary)', maxWidth: '400px', margin: '0 auto 16px' }}>
        {description}
      </p>
      {action && <div>{action}</div>}
    </div>
  );
}
