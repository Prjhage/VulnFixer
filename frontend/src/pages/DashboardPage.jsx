import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, PieChart, Pie,
} from 'recharts';
import {
  Shield, AlertTriangle, CheckCircle, XCircle, Search, GitBranch, ArrowRight, RefreshCw, Zap
} from 'lucide-react';
import { api } from '../api';
import { StatusBadge } from '../components/StatusBadge';

const SEV_COLORS = {
  CRITICAL: '#ff3b5c',
  HIGH: '#ff8c42',
  MEDIUM: '#ffd60a',
  LOW: '#00ff9d',
  UNKNOWN: '#6b7a99',
};

export function DashboardPage() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchStats = async () => {
    try {
      setLoading(true);
      const data = await api.getDashboard();
      setStats(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to connect to backend');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
    const timer = setInterval(fetchStats, 10000);
    return () => clearInterval(timer);
  }, []);

  const pieData = stats
    ? Object.entries(stats.by_severity || {}).map(([name, value]) => ({ name, value }))
    : [];

  const barData = stats
    ? Object.entries(stats.by_severity || {}).map(([name, count]) => ({
        severity: name,
        count,
        fill: SEV_COLORS[name] || '#6b7a99',
      }))
    : [];

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Page Title & Refresh */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#e2e8f0] flex items-center gap-2">
            <span>Security Overview</span>
            <span className="text-xs font-mono font-normal px-2.5 py-1 rounded bg-[#00d4ff]/10 text-[#00d4ff] border border-[#00d4ff]/20">
              REACT JS AGENT
            </span>
          </h1>
          <p className="text-sm text-[#6b7a99] mt-1">
            Real-time vulnerability detection and LangGraph autonomous repair telemetry.
          </p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={fetchStats}
            className="btn btn-ghost text-xs py-2 px-3 flex items-center gap-2"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
          <Link to="/repositories" className="btn btn-primary text-xs py-2 px-4 flex items-center gap-2">
            <Zap size={14} />
            New Scan
          </Link>
        </div>
      </div>

      {error && (
        <div className="card border-[#ff3b5c]/30 bg-[#ff3b5c]/10 text-[#ff3b5c] p-4 text-sm flex items-center gap-3">
          <AlertTriangle size={18} />
          <span>{error}. Ensure the FastAPI backend is running on port 8000.</span>
        </div>
      )}

      {/* Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card">
          <div className="flex items-center justify-between text-[#6b7a99] text-xs font-medium uppercase tracking-wider mb-2">
            <span>Repositories Scanned</span>
            <GitBranch size={16} className="text-[#00d4ff]" />
          </div>
          <div className="text-3xl font-bold text-[#e2e8f0] font-mono">
            {stats?.repositories_scanned ?? 0}
          </div>
          <div className="text-xs text-[#6b7a99] mt-2 flex items-center gap-1">
            <span className="text-[#00d4ff]">●</span> Connected repositories
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between text-[#6b7a99] text-xs font-medium uppercase tracking-wider mb-2">
            <span>Vulnerabilities Found</span>
            <AlertTriangle size={16} className="text-[#ff3b5c]" />
          </div>
          <div className="text-3xl font-bold text-[#ff3b5c] font-mono">
            {stats?.vulnerabilities_found ?? 0}
          </div>
          <div className="text-xs text-[#6b7a99] mt-2">
            From OSV.dev advisories
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between text-[#6b7a99] text-xs font-medium uppercase tracking-wider mb-2">
            <span>Remediations Validated</span>
            <CheckCircle size={16} className="text-[#00ff9d]" />
          </div>
          <div className="text-3xl font-bold text-[#00ff9d] font-mono">
            {stats?.repairs_validated ?? 0}
          </div>
          <div className="text-xs text-[#6b7a99] mt-2">
            Passed tests & security verify
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between text-[#6b7a99] text-xs font-medium uppercase tracking-wider mb-2">
            <span>Remediations Failed</span>
            <XCircle size={16} className="text-[#ff8c42]" />
          </div>
          <div className="text-3xl font-bold text-[#ff8c42] font-mono">
            {stats?.repairs_failed ?? 0}
          </div>
          <div className="text-xs text-[#6b7a99] mt-2">
            Flagged for human triage
          </div>
        </div>
      </div>

      {/* Visual Analytics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Severity Bar Chart */}
        <div className="card">
          <h2 className="text-base font-semibold text-[#e2e8f0] mb-1">Vulnerabilities by Severity</h2>
          <p className="text-xs text-[#6b7a99] mb-4">Advisory counts across all scanned codebases</p>
          <div className="h-60">
            {barData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={barData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a2540" />
                  <XAxis dataKey="severity" stroke="#6b7a99" fontSize={11} />
                  <YAxis stroke="#6b7a99" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f1628',
                      borderColor: '#1a2540',
                      borderRadius: '8px',
                      color: '#e2e8f0',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {barData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-[#6b7a99] text-xs">
                No vulnerabilities detected yet
              </div>
            )}
          </div>
        </div>

        {/* Severity Distribution Donut */}
        <div className="card">
          <h2 className="text-base font-semibold text-[#e2e8f0] mb-1">Severity Distribution</h2>
          <p className="text-xs text-[#6b7a99] mb-4">Proportion of high-risk security findings</p>
          <div className="h-60 flex items-center justify-center">
            {pieData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={80}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {pieData.map((entry, index) => (
                      <Cell
                        key={`pie-${index}`}
                        fill={SEV_COLORS[entry.name] || '#6b7a99'}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f1628',
                      borderColor: '#1a2540',
                      borderRadius: '8px',
                      color: '#e2e8f0',
                      fontSize: '12px',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-[#6b7a99] text-xs">No distribution data</div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Scans Section */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-[#e2e8f0]">Recent Scans</h2>
            <p className="text-xs text-[#6b7a99]">Latest autonomous remediation workflows</p>
          </div>
          <Link
            to="/scans"
            className="text-xs text-[#00d4ff] hover:underline flex items-center gap-1"
          >
            View all scans <ArrowRight size={13} />
          </Link>
        </div>

        {(!stats?.recent_scans || stats.recent_scans.length === 0) ? (
          <div className="text-center py-10 text-[#6b7a99] text-sm">
            <Search size={32} className="mx-auto mb-2 opacity-50" />
            <p>No scans recorded yet.</p>
            <Link to="/repositories" className="text-[#00d4ff] hover:underline mt-1 inline-block text-xs">
              Connect a repository to run your first scan →
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#1a2540] text-xs uppercase tracking-wider text-[#6b7a99]">
                <tr>
                  <th className="pb-3 pl-2">Scan ID</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3">Commit SHA</th>
                  <th className="pb-3">Manifests</th>
                  <th className="pb-3 text-right pr-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a2540]">
                {stats.recent_scans.map((scan) => (
                  <tr key={scan.id} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-3 pl-2 font-mono text-xs text-[#00d4ff]">
                      {scan.id.slice(0, 8)}...
                    </td>
                    <td className="py-3">
                      <StatusBadge status={scan.status} />
                    </td>
                    <td className="py-3 font-mono text-xs text-[#94a3b8]">
                      {scan.commit_sha ? scan.commit_sha.slice(0, 7) : '—'}
                    </td>
                    <td className="py-3 text-xs text-[#6b7a99]">
                      {scan.manifests_found?.join(', ') || '—'}
                    </td>
                    <td className="py-3 text-right pr-2">
                      <Link
                        to={`/scans/${scan.id}`}
                        className="btn btn-ghost text-xs py-1 px-2.5"
                      >
                        Inspect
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
