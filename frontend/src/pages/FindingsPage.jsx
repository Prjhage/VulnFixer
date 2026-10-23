import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bug, Search, ExternalLink, ChevronRight
} from 'lucide-react';
import { api } from '../api';
import { SeverityBadge } from '../components/SeverityBadge';

export function FindingsPage() {
  const [findings, setFindings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [sevFilter, setSevFilter] = useState('all');
  const [ecoFilter, setEcoFilter] = useState('all');

  useEffect(() => {
    const fetchAllFindings = async () => {
      try {
        setLoading(true);
        const scans = await api.getScans();
        const all = [];

        await Promise.all(
          scans.slice(0, 15).map(async (scan) => {
            try {
              const list = await api.getFindings(scan.id);
              list.forEach((f) => all.push({ finding: f, scan }));
            } catch {
              // ignore scan failure
            }
          })
        );

        setFindings(all);
      } catch {
        // ignore
      } finally {
        setLoading(false);
      }
    };

    fetchAllFindings();
  }, []);

  const filtered = findings.filter(({ finding }) => {
    if (sevFilter !== 'all' && (finding.severity || 'UNKNOWN').toUpperCase() !== sevFilter) {
      return false;
    }
    if (ecoFilter !== 'all' && finding.ecosystem.toLowerCase() !== ecoFilter.toLowerCase()) {
      return false;
    }
    if (search.trim()) {
      const q = search.toLowerCase();
      const matchPkg = finding.package_name.toLowerCase().includes(q);
      const matchAdv = finding.advisory_id?.toLowerCase().includes(q);
      const matchDesc = finding.description?.toLowerCase().includes(q);
      if (!matchPkg && !matchAdv && !matchDesc) return false;
    }
    return true;
  });

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-[#e2e8f0]">Security Findings Inventory</h1>
        <p className="text-sm text-[#6b7a99] mt-1">
          Catalog of all identified package vulnerabilities, security advisories, and recommended version pins.
        </p>
      </div>

      {/* Filter & Search Bar */}
      <div className="card p-4 flex flex-col md:flex-row items-center gap-3">
        <div className="relative flex-1 w-full">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6b7a99]" />
          <input
            type="text"
            className="input pl-9 text-xs"
            placeholder="Search by package name, advisory ID (GHSA/CVE)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="flex items-center gap-2 w-full md:w-auto">
          <select
            className="input text-xs py-2 w-36 font-medium"
            value={sevFilter}
            onChange={(e) => setSevFilter(e.target.value)}
          >
            <option value="all">All Severities</option>
            <option value="CRITICAL">Critical</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </select>

          <select
            className="input text-xs py-2 w-32 font-medium"
            value={ecoFilter}
            onChange={(e) => setEcoFilter(e.target.value)}
          >
            <option value="all">All Ecosystems</option>
            <option value="PyPI">PyPI (Python)</option>
            <option value="npm">npm (Node.js)</option>
          </select>
        </div>
      </div>

      {/* Findings Table */}
      <div className="card p-0 overflow-hidden">
        {loading ? (
          <div className="p-8 space-y-3">
            <div className="skeleton h-10 w-full" />
            <div className="skeleton h-10 w-full" />
            <div className="skeleton h-10 w-full" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="text-center py-12 text-[#6b7a99]">
            <Bug size={36} className="mx-auto mb-2 opacity-40 text-[#00d4ff]" />
            <p className="text-sm">No vulnerabilities match the criteria.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#0a0e1a]/80 border-b border-[#1a2540] text-xs uppercase tracking-wider text-[#6b7a99]">
                <tr>
                  <th className="py-3 px-4">Package</th>
                  <th className="py-3 px-4">Ecosystem</th>
                  <th className="py-3 px-4">Severity</th>
                  <th className="py-3 px-4">Installed</th>
                  <th className="py-3 px-4">Fixed Version</th>
                  <th className="py-3 px-4">Advisory</th>
                  <th className="py-3 px-4 text-right">Scan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a2540]">
                {filtered.map(({ finding, scan }) => (
                  <tr key={finding.id} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-3 px-4 font-mono font-bold text-xs text-[#e2e8f0]">
                      {finding.package_name}
                    </td>
                    <td className="py-3 px-4 text-xs font-mono text-[#94a3b8]">
                      {finding.ecosystem}
                    </td>
                    <td className="py-3 px-4">
                      <SeverityBadge severity={finding.severity} />
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#ff8c42]">
                      {finding.installed_version}
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#00ff9d]">
                      {finding.fixed_version ? (
                        <span className="bg-[#00ff9d]/10 px-1.5 py-0.5 rounded border border-[#00ff9d]/20">
                          {finding.fixed_version}
                        </span>
                      ) : (
                        <span className="text-[#6b7a99]">—</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs font-mono">
                      {finding.advisory_id ? (
                        <a
                          href={`https://osv.dev/vulnerability/${finding.advisory_id}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[#00d4ff] hover:underline flex items-center gap-1"
                        >
                          <span>{finding.advisory_id}</span>
                          <ExternalLink size={11} />
                        </a>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <Link
                        to={`/scans/${scan.id}`}
                        className="btn btn-ghost text-xs py-1 px-2.5 inline-flex items-center gap-1"
                      >
                        Inspect <ChevronRight size={12} />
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
