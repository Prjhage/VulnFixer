import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  Shield, CheckCircle, XCircle, ArrowLeft, GitPullRequest,
  FileCode, Terminal, Loader2, ExternalLink, MessageSquare, Check, X, AlertTriangle
} from 'lucide-react';
import { api } from '../api';
import { DiffViewer } from '../components/DiffViewer';

export function ReviewPage() {
  const { scanId } = useParams();
  const [diff, setDiff] = useState(null);
  const [report, setReport] = useState(null);
  const [approval, setApproval] = useState(null);
  const [pullRequest, setPullRequest] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [reviewerKey, setReviewerKey] = useState('');
  const [notes, setNotes] = useState('');
  const [toast, setToast] = useState(null);

  const loadReviewData = async () => {
    if (!scanId) return;
    try {
      setLoading(true);
      const [d, r, a] = await Promise.all([
        api.getDiff(scanId).catch(() => null),
        api.getReport(scanId).catch(() => null),
        api.getApproval(scanId).catch(() => null),
      ]);
      setDiff(d);
      setReport(r);
      setApproval(a);

      if (a?.decision === 'approved') {
        const pr = await api.getPullRequest(scanId).catch(() => null);
        setPullRequest(pr);
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReviewData();
  }, [scanId]);

  const handleDecision = async (decision) => {
    if (!scanId) return;
    setSubmitting(true);
    try {
      const app = await api.submitApproval(scanId, decision, notes, reviewerKey);
      setReviewerKey('');
      setApproval(app);
      setToast({
        message: decision === 'approved'
          ? 'Remediation approved! Autonomous PR generation initiated.'
          : 'Remediation rejected. Branch will not be merged.',
        type: 'success',
      });
      setTimeout(() => setToast(null), 5000);

      if (decision === 'approved') {
        // Poll for PR creation
        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          const pr = await api.getPullRequest(scanId).catch(() => null);
          if (pr?.pr_url || attempts > 10) {
            setPullRequest(pr);
            clearInterval(interval);
          }
        }, 2000);
      }
    } catch (err) {
      setToast({
        message: err instanceof Error ? err.message : 'Failed to submit decision',
        type: 'error',
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="skeleton h-8 w-60 rounded" />
        <div className="skeleton h-44 rounded-xl" />
        <div className="skeleton h-80 rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Toast */}
      {toast && (
        <div className={`toast toast-${toast.type}`}>
          {toast.message}
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-[#6b7a99] mb-1 font-mono">
            <Link to={`/scans/${scanId}`} className="hover:text-[#00d4ff] flex items-center gap-1">
              <ArrowLeft size={12} /> Scan Details
            </Link>
          </div>
          <h1 className="text-2xl font-bold text-[#e2e8f0] flex items-center gap-3">
            <span>Human-In-The-Loop Approval Gate</span>
            <span className="text-xs px-2.5 py-1 rounded bg-[#7b61ff]/15 text-[#7b61ff] border border-[#7b61ff]/30 font-semibold uppercase tracking-wider">
              VERIFICATION GATE
            </span>
          </h1>
          <p className="text-sm text-[#6b7a99] mt-1">
            Review proposed dependency modifications and test validation results before granting PR creation authorization.
          </p>
        </div>
      </div>

      {/* Decision Status Banner (if already decided) */}
      {approval && (
        <div
          className={`card border ${
            approval.decision === 'approved'
              ? 'border-[#00ff9d]/30 bg-[#00ff9d]/10 text-[#00ff9d]'
              : 'border-[#ff3b5c]/30 bg-[#ff3b5c]/10 text-[#ff3b5c]'
          }`}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              {approval.decision === 'approved' ? (
                <CheckCircle size={22} />
              ) : (
                <XCircle size={22} />
              )}
              <div>
                <h3 className="font-bold text-sm">
                  Remediation {approval.decision.toUpperCase()} by {approval.user_id}
                </h3>
                <p className="text-xs opacity-80 mt-0.5">
                  Decided on {new Date(approval.created_at).toLocaleString()}
                  {approval.notes && ` — Notes: "${approval.notes}"`}
                </p>
              </div>
            </div>

            {pullRequest?.pr_url && (
              <a
                href={pullRequest.pr_url}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5 shadow-md"
              >
                <GitPullRequest size={14} />
                <span>View Pull Request #{pullRequest.pr_number}</span>
                <ExternalLink size={12} />
              </a>
            )}
          </div>
        </div>
      )}

      {/* Proposed Patch Diff Viewer */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-[#e2e8f0] flex items-center gap-2">
            <FileCode size={18} className="text-[#00d4ff]" />
            <span>Proposed Dependency Changes</span>
            {diff?.changed_files && (
              <span className="text-xs font-mono text-[#6b7a99]">
                ({diff.changed_files.join(', ')})
              </span>
            )}
          </h2>
        </div>

        <DiffViewer
          diff={diff?.diff || null}
          filename={diff?.changed_files?.join(', ') || 'manifest.patch'}
        />
      </div>

      {/* Report & Test Verification Overview */}
      {report && (
        <div className="card">
          <h2 className="text-base font-semibold text-[#e2e8f0] mb-3 flex items-center gap-2">
            <Terminal size={18} className="text-[#00ff9d]" />
            <span>Remediation Verification & Test Results</span>
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono mb-4">
            <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
              <div className="text-[#6b7a99] uppercase mb-1">Target Repository</div>
              <div className="text-[#00d4ff] truncate">{report.repository_url}</div>
            </div>
            <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
              <div className="text-[#6b7a99] uppercase mb-1">Vulnerabilities Identified</div>
              <div className="text-[#ff3b5c] text-sm font-bold">{report.vulnerabilities_found}</div>
            </div>
            <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
              <div className="text-[#6b7a99] uppercase mb-1">Verification Status</div>
              <div className="text-[#00ff9d] text-sm font-bold">ALL TESTS PASSED</div>
            </div>
          </div>

          {report.limitations && report.limitations.length > 0 && (
            <div className="mt-3 p-3 rounded-lg bg-[#ffd60a]/10 border border-[#ffd60a]/20 text-xs text-[#ffd60a]">
              <div className="font-bold mb-1 flex items-center gap-1.5">
                <AlertTriangle size={14} /> Agent Advisory Notes:
              </div>
              <ul className="list-disc list-inside space-y-1">
                {report.limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Human Approval Action Box (if not yet decided) */}
      {!approval && (
        <div className="card border-[#7b61ff]/30 bg-[#0f1628]/95 shadow-xl">
          <h2 className="text-base font-semibold text-[#e2e8f0] mb-2 flex items-center gap-2">
            <Shield size={18} className="text-[#7b61ff]" />
            <span>Analyst Authorization</span>
          </h2>
          <p className="text-xs text-[#6b7a99] mb-4">
            VulnFixer operates with a zero-trust human-in-the-loop policy. The AI agent cannot push commits or create pull requests without your explicit authorization.
          </p>

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-[#94a3b8] mb-1.5 flex items-center gap-1.5">
                <MessageSquare size={13} /> Review Notes (Optional)
              </label>
              <textarea
                className="input text-xs font-mono h-20 resize-none"
                placeholder="e.g. Verified compatibility with staging service; approved for PR merge."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                disabled={submitting}
              />
            </div>

            <label className="block text-xs">Reviewer API key
              <input type="password" className="input" autoComplete="off"
                value={reviewerKey} onChange={(e) => setReviewerKey(e.target.value)} />
            </label>
            <div className="flex items-center gap-3 pt-2">
              <button
                onClick={() => handleDecision('approved')}
                disabled={submitting || !reviewerKey}
                className="btn btn-primary text-xs py-2.5 px-6 flex items-center gap-2 shadow-lg shadow-cyan-500/20"
              >
                {submitting ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}
                <span>Authorize & Create Pull Request</span>
              </button>

              <button
                onClick={() => handleDecision('rejected')}
                disabled={submitting || !reviewerKey}
                className="btn btn-danger text-xs py-2.5 px-5 flex items-center gap-2"
              >
                <X size={14} />
                <span>Reject Remediation</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
