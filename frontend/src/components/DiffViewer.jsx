import React, { useState } from 'react';
import { FileCode, Copy, Check } from 'lucide-react';

export function DiffViewer({ diff, filename }) {
  const [copied, setCopied] = useState(false);

  if (!diff) {
    return (
      <div className="bg-[#0a0e1a] border border-[#1a2540] rounded-xl p-8 text-center text-[#6b7a99] font-mono text-sm">
        No unified diff available for this remediation.
      </div>
    );
  }

  const handleCopy = () => {
    navigator.clipboard.writeText(diff);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const lines = diff.split('\n');

  return (
    <div className="rounded-xl border border-[#1a2540] bg-[#0a0e1a] overflow-hidden shadow-2xl">
      {/* File Header */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-[#0f1628] border-b border-[#1a2540]">
        <div className="flex items-center gap-2 text-xs font-mono text-[#00d4ff]">
          <FileCode size={15} />
          <span>{filename || 'Proposed Patch / Unified Diff'}</span>
        </div>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 text-xs text-[#6b7a99] hover:text-[#e2e8f0] bg-white/5 hover:bg-white/10 px-2.5 py-1 rounded transition-colors"
        >
          {copied ? <Check size={13} className="text-[#00ff9d]" /> : <Copy size={13} />}
          {copied ? 'Copied' : 'Copy Diff'}
        </button>
      </div>

      {/* Code diff lines */}
      <div className="overflow-x-auto p-2 text-xs font-mono">
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => {
              let lineStyle = 'text-[#94a3b8]';
              let bg = 'transparent';

              if (line.startsWith('+++') || line.startsWith('---')) {
                lineStyle = 'text-[#7b61ff] font-semibold';
                bg = 'rgba(123, 97, 255, 0.08)';
              } else if (line.startsWith('@@')) {
                lineStyle = 'text-[#00d4ff] font-semibold';
                bg = 'rgba(0, 212, 255, 0.08)';
              } else if (line.startsWith('+')) {
                lineStyle = 'text-[#00ff9d]';
                bg = 'rgba(0, 255, 157, 0.12)';
              } else if (line.startsWith('-')) {
                lineStyle = 'text-[#ff3b5c]';
                bg = 'rgba(255, 59, 92, 0.12)';
              }

              return (
                <tr key={idx} style={{ backgroundColor: bg }}>
                  <td className="w-10 text-right pr-3 select-none text-[#475569] border-r border-[#1a2540] py-0.5">
                    {idx + 1}
                  </td>
                  <td className={`pl-4 py-0.5 whitespace-pre ${lineStyle}`}>
                    {line}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
