import React from 'react';

const SEV_COLORS = {
  CRITICAL: { bg: 'rgba(255, 59, 92, 0.15)', text: '#ff3b5c', border: 'rgba(255, 59, 92, 0.3)' },
  HIGH: { bg: 'rgba(255, 140, 66, 0.15)', text: '#ff8c42', border: 'rgba(255, 140, 66, 0.3)' },
  MEDIUM: { bg: 'rgba(255, 214, 10, 0.15)', text: '#ffd60a', border: 'rgba(255, 214, 10, 0.3)' },
  LOW: { bg: 'rgba(0, 255, 157, 0.1)', text: '#00ff9d', border: 'rgba(0, 255, 157, 0.3)' },
  UNKNOWN: { bg: 'rgba(107, 122, 153, 0.15)', text: '#6b7a99', border: 'rgba(107, 122, 153, 0.3)' },
};

export function SeverityBadge({ severity }) {
  const s = (severity || 'UNKNOWN').toUpperCase();
  const theme = SEV_COLORS[s] || SEV_COLORS.UNKNOWN;

  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider select-none"
      style={{
        backgroundColor: theme.bg,
        color: theme.text,
        border: `1px solid ${theme.border}`,
      }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: theme.text }} />
      {s}
    </span>
  );
}
