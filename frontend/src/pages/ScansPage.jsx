import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Search, Shield, Clock, ChevronRight, RefreshCw, GitCommit, FileCode
} from 'lucide-react';
import { api } from '../api';
import { StatusBadge } from '../components/StatusBadge';

export function ScansPage() {
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all');

  const loadScans = async () => {
    try {
      setLoading(true);
      const data = await api.getScans();
      setScans(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load scans');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadScans();
    const interval = setInterval(loadScans, 8000);
    return () => clearInterval(interval);
  }, []);

  const filtered = scans.filter((s) => {
    if (filter === 'all') return true;
    return s.status === filter;
  });

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#e2e8f0]">Remediation Scans</h1>
          <p className="text-sm text-[#6b7a99] mt-1">
            History of dependency vulnerability inspection runs and automated repair workflows.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            className="input text-xs py-2 w-44 font-medium"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">All Statuses</option>
            <option value="running">Running</option>
            <option value="awaiting_approval">Awaiting Approval</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
          </select>
          <button
            onClick={loadScans}
            className="btn btn-ghost text-xs py-2 px-3 flex items-center gap-1.5"
            title="Refresh list"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="card border-[#ff3b5c]/30 bg-[#ff3b5c]/10 text-[#ff3b5c] p-4 text-sm flex items-center gap-3">
          <span>{error}</span>
        </div>
      )}

      {/* Scans Table */}
      <div className="card p-0 overflow-hidden">
        {loading && scans.length === 0 ? (
          <div className="p-8 space-y-3">
            <div className="skeleton h-10 w-full" />
            <div className="skeleton h-10 w-full" />
            <div className="skeleton h-10 w-full" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="text-center py-12 text-[#6b7a99]">
            <Search size={36} className="mx-auto mb-2 opacity-40 text-[#00d4ff]" />
            <p className="text-sm">No scans found.</p>
            {filter !== 'all' && (
              <button
                onClick={() => setFilter('all')}
                className="text-[#00d4ff] text-xs hover:underline mt-1"
              >
                Clear status filter
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#0a0e1a]/80 border-b border-[#1a2540] text-xs uppercase tracking-wider text-[#6b7a99]">
                <tr>
                  <th className="py-3.5 px-4">Scan Identifier</th>
                  <th className="py-3.5 px-4">Status</th>
                  <th className="py-3.5 px-4">Commit Target</th>
                  <th className="py-3.5 px-4">Manifests Detected</th>
                  <th className="py-3.5 px-4">Execution Time</th>
                  <th className="py-3.5 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a2540]">
                {filtered.map((scan) => (
                  <tr key={scan.id} className="hover:bg-white/[0.02] transition-colors group">
                    <td className="py-3 px-4 font-mono text-xs text-[#00d4ff]">
                      <Link
                        to={`/scans/${scan.id}`}
                        className="hover:underline flex items-center gap-1.5"
                      >
                        <Shield size={14} className="text-[#00d4ff]" />
                        <span>{scan.id.slice(0, 10)}...</span>
                      </Link>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={scan.status} />
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#94a3b8]">
                      {scan.commit_sha ? (
                        <span className="flex items-center gap-1">
                          <GitCommit size={12} className="text-[#6b7a99]" />
                          {scan.commit_sha.slice(0, 7)}
                        </span>
                      ) : (
                        <span className="text-[#6b7a99]">—</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-[#6b7a99]">
                      {scan.manifests_found && scan.manifests_found.length > 0 ? (
                        <span className="flex items-center gap-1 font-mono text-[#94a3b8]">
                          <FileCode size={12} className="text-[#00d4ff]" />
                          {scan.manifests_found.join(', ')}
                        </span>
                      ) : (
                        'None detected'
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-[#6b7a99]">
                      {scan.started_at ? (
                        <span className="flex items-center gap-1">
                          <Clock size={12} />
                          {new Date(scan.started_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="py-3 px-4 text-right space-x-2">
                      {scan.status === 'awaiting_approval' && (
                        <Link
                          to={`/review/${scan.id}`}
                          className="btn btn-primary text-xs py-1 px-3 inline-flex items-center gap-1"
                        >
                          Review & Approve
                        </Link>
                      )}
                      <Link
                        to={`/scans/${scan.id}`}
                        className="btn btn-ghost text-xs py-1 px-3 inline-flex items-center gap-1"
                      >
                        Details <ChevronRight size={13} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
