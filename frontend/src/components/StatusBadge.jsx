import React from 'react';
import { Loader2 } from 'lucide-react';

const STATUS_CONFIG = {
  pending: { label: 'Pending', color: '#6b7a99', bg: 'rgba(107, 122, 153, 0.15)' },
  running: { label: 'Running', color: '#00d4ff', bg: 'rgba(0, 212, 255, 0.15)' },
  completed: { label: 'Completed', color: '#00ff9d', bg: 'rgba(0, 255, 157, 0.15)' },
  failed: { label: 'Failed', color: '#ff3b5c', bg: 'rgba(255, 59, 92, 0.15)' },
  awaiting_approval: { label: 'Awaiting Approval', color: '#7b61ff', bg: 'rgba(123, 97, 255, 0.15)' },
  approved: { label: 'Approved', color: '#00ff9d', bg: 'rgba(0, 255, 157, 0.15)' },
  rejected: { label: 'Rejected', color: '#ff3b5c', bg: 'rgba(255, 59, 92, 0.15)' },
  pr_created: { label: 'PR Created', color: '#00ff9d', bg: 'rgba(0, 255, 157, 0.15)' },
  detected: { label: 'Detected', color: '#6b7a99', bg: 'rgba(107, 122, 153, 0.15)' },
  validation_passed: { label: 'Passed', color: '#00ff9d', bg: 'rgba(0, 255, 157, 0.15)' },
  validation_failed: { label: 'Failed Tests', color: '#ff3b5c', bg: 'rgba(255, 59, 92, 0.15)' },
  manual_review_required: { label: 'Manual Review', color: '#ff8c42', bg: 'rgba(255, 140, 66, 0.15)' },
};

export function StatusBadge({ status }) {
  const norm = status?.toLowerCase() || 'pending';
  const config = STATUS_CONFIG[norm] || { label: status, color: '#6b7a99', bg: 'rgba(107, 122, 153, 0.15)' };
  const isRunning = norm === 'running';

  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider select-none"
      style={{
        backgroundColor: config.bg,
        color: config.color,
        border: `1px solid ${config.color}35`,
      }}
    >
      {isRunning ? (
        <Loader2 size={11} className="animate-spin text-[#00d4ff]" />
      ) : (
        <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: config.color }} />
      )}
      {config.label}
    </span>
  );
}
