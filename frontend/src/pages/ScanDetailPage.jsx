import React, { useEffect, useState, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  Shield, AlertTriangle, CheckCircle, Clock, Loader2,
  ChevronRight, Terminal, RefreshCw, Bug, ArrowLeft, ExternalLink, Zap
} from 'lucide-react';
import { api } from '../api';
import { SeverityBadge } from '../components/SeverityBadge';
import { StatusBadge } from '../components/StatusBadge';

export function ScanDetailPage() {
  const { scanId } = useParams();
  const [scan, setScan] = useState(null);
  const [findings, setFindings] = useState([]);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [repairing, setRepairing] = useState(false);
  const [sevFilter, setSevFilter] = useState('all');
  const [toast, setToast] = useState(null);
  const eventLogRef = useRef(null);

  const loadData = async () => {
    if (!scanId) return;
    try {
      const [s, f] = await Promise.all([api.getScan(scanId), api.getFindings(scanId)]);
      setScan(s);
      setFindings(f);
    } catch {
      // silently handle poll errors
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 4000);
    return () => clearInterval(timer);
  }, [scanId]);

  // Live SSE stream for agent execution events
  useEffect(() => {
    if (!scanId) return;
    const url = api.getEventsUrl(scanId);
    const es = new EventSource(url);

    es.onmessage = (e) => {
      try {
        const cleaned = e.data
          .replace(/'/g, '"')
          .replace(/None/g, 'null')
          .replace(/True/g, 'true')
          .replace(/False/g, 'false');
        const data = JSON.parse(cleaned);

        if (data.type === 'done') {
          es.close();
          loadData();
          return;
        }

        setEvents((prev) => {
          if (prev.some((ev) => ev.id === data.id)) return prev;
          const next = [...prev, data].slice(-150);
          setTimeout(() => {
            if (eventLogRef.current) {
              eventLogRef.current.scrollTop = eventLogRef.current.scrollHeight;
            }
          }, 50);
          return next;
        });
      } catch {
        // ignore format variations
      }
    };

    es.onerror = () => {
      es.close();
    };

    return () => es.close();
  }, [scanId]);

  const toggleSelect = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const selectAll = () => {
    if (selectedIds.size === filteredFindings.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(filteredFindings.map((f) => f.id)));
    }
  };

  const triggerRepair = async () => {
    if (!scanId || selectedIds.size === 0) return;
    setRepairing(true);
    try {
      await api.triggerRepair(scanId, Array.from(selectedIds));
      setToast({ message: `Autonomous repair agent dispatched for ${selectedIds.size} vulnerability!`, type: 'success' });
      setSelectedIds(new Set());
      setTimeout(() => setToast(null), 5000);
      loadData();
    } catch (err) {
      setToast({ message: err instanceof Error ? err.message : 'Repair trigger failed', type: 'error' });
    } finally {
      setRepairing(false);
    }
  };

  const filteredFindings = findings.filter((f) => {
    if (sevFilter === 'all') return true;
    return (f.severity || 'UNKNOWN').toUpperCase() === sevFilter;
  });

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="skeleton h-8 w-60 rounded" />
        <div className="skeleton h-32 rounded-xl" />
        <div className="skeleton h-72 rounded-xl" />
      </div>
    );
  }

  if (!scan) {
    return (
      <div className="card text-center py-16">
        <AlertTriangle size={40} className="mx-auto mb-3 text-[#ff3b5c]" />
        <h2 className="text-lg font-bold text-[#e2e8f0]">Scan Not Found</h2>
        <p className="text-sm text-[#6b7a99] mt-1">The requested scan ID does not exist in the database.</p>
        <Link to="/scans" className="btn btn-ghost text-xs mt-4 inline-flex items-center gap-1.5">
          <ArrowLeft size={14} /> Back to Scans
        </Link>
      </div>
    );
  }

  const isRunning = scan.status === 'running' || scan.status === 'pending';

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Toast Alert */}
      {toast && (
        <div className={`toast toast-${toast.type}`}>
          {toast.message}
        </div>
      )}

      {/* Breadcrumb & Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-[#6b7a99] mb-1.5 font-mono">
            <Link to="/scans" className="hover:text-[#00d4ff] flex items-center gap-1">
              <ArrowLeft size={12} /> Scans
            </Link>
            <ChevronRight size={13} />
            <span className="text-[#00d4ff]">{scanId?.slice(0, 10)}...</span>
          </div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-[#e2e8f0]">Remediation Workflow</h1>
            <StatusBadge status={scan.status} />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
            className="btn btn-ghost text-xs py-2 px-3 flex items-center gap-1.5"
          >
            <RefreshCw size={13} className={isRunning ? 'animate-spin text-[#00d4ff]' : ''} />
            Refresh
          </button>
          {scan.status === 'awaiting_approval' && (
            <Link
              to={`/review/${scan.id}`}
              className="btn btn-primary text-xs py-2 px-4 flex items-center gap-1.5 shadow-lg shadow-cyan-500/20"
            >
              <Shield size={14} /> Review & Approve
            </Link>
          )}
        </div>
      </div>

      {/* Scan Metadata Cards */}
      <div className="card">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
          <div>
            <div className="text-[#6b7a99] uppercase tracking-wider mb-1 font-mono">Repository ID</div>
            <div className="font-mono text-[#00d4ff] truncate">{scan.repository_id}</div>
          </div>
          <div>
            <div className="text-[#6b7a99] uppercase tracking-wider mb-1 font-mono">Commit SHA</div>
            <div className="font-mono text-[#e2e8f0]">{scan.commit_sha ? scan.commit_sha.slice(0, 10) : '—'}</div>
          </div>
          <div>
            <div className="text-[#6b7a99] uppercase tracking-wider mb-1 font-mono">Manifests Scanned</div>
            <div className="font-mono text-[#e2e8f0]">{scan.manifests_found?.join(', ') || '—'}</div>
          </div>
          <div>
            <div className="text-[#6b7a99] uppercase tracking-wider mb-1 font-mono">Started</div>
            <div className="text-[#e2e8f0]">
              {scan.started_at ? new Date(scan.started_at).toLocaleTimeString() : '—'}
            </div>
          </div>
        </div>
      </div>

      {/* Findings Section */}
      <div className="card">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold text-[#e2e8f0] flex items-center gap-2">
              <Bug size={18} className="text-[#00d4ff]" />
              <span>Detected Vulnerabilities</span>
              <span className="text-xs font-mono font-normal text-[#6b7a99]">
                ({filteredFindings.length} of {findings.length})
              </span>
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <select
              className="input text-xs py-1.5 w-36 font-medium"
              value={sevFilter}
              onChange={(e) => setSevFilter(e.target.value)}
            >
              <option value="all">All Severities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </select>

            {filteredFindings.length > 0 && (
              <button
                onClick={selectAll}
                className="btn btn-ghost text-xs py-1.5 px-3"
              >
                {selectedIds.size === filteredFindings.length ? 'Deselect All' : 'Select All'}
              </button>
            )}

            {selectedIds.size > 0 && (
              <button
                onClick={triggerRepair}
                disabled={repairing}
                className="btn btn-primary text-xs py-1.5 px-3.5 flex items-center gap-1.5 shadow-lg shadow-cyan-500/20"
              >
                {repairing ? <Loader2 size={13} className="animate-spin" /> : <Zap size={13} />}
                <span>Remediate ({selectedIds.size})</span>
              </button>
            )}
          </div>
        </div>

        {filteredFindings.length === 0 ? (
          <div className="text-center py-10 text-[#6b7a99]">
            {isRunning ? (
              <div className="flex flex-col items-center justify-center gap-2">
                <Loader2 size={24} className="animate-spin text-[#00d4ff]" />
                <p className="text-sm text-[#e2e8f0]">Autonomous agent is inspecting dependencies...</p>
                <p className="text-xs">Querying OSV.dev database for advisories</p>
              </div>
            ) : (
              <div>
                <CheckCircle size={36} className="mx-auto mb-2 text-[#00ff9d]" />
                <p className="text-sm text-[#e2e8f0] font-medium">No vulnerabilities found!</p>
                <p className="text-xs mt-1">All parsed package dependencies are at secure versions.</p>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            {filteredFindings.map((finding) => {
              const selected = selectedIds.has(finding.id);
              return (
                <div
                  key={finding.id}
                  className={`p-3.5 rounded-lg border transition-all cursor-pointer ${
                    selected
                      ? 'bg-[#00d4ff]/5 border-[#00d4ff]/40 shadow-sm shadow-cyan-500/10'
                      : 'bg-[#0a0e1a]/60 border-[#1a2540] hover:border-[#1a2540]/80'
                  }`}
                  onClick={() => toggleSelect(finding.id)}
                >
                  <div className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      checked={selected}
                      onChange={() => toggleSelect(finding.id)}
                      onClick={(e) => e.stopPropagation()}
                      className="mt-1 accent-[#00d4ff] rounded cursor-pointer"
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <span className="font-mono text-sm font-bold text-[#e2e8f0]">
                          {finding.package_name}
                        </span>
                        <span className="text-xs font-mono text-[#6b7a99] bg-white/5 px-1.5 py-0.5 rounded">
                          {finding.ecosystem}
                        </span>
                        <SeverityBadge severity={finding.severity} />
                        <span className="text-xs font-mono text-[#ff8c42]">
                          Installed: {finding.installed_version}
                        </span>
                        {finding.fixed_version && (
                          <span className="text-xs font-mono text-[#00ff9d] bg-[#00ff9d]/10 px-1.5 py-0.5 rounded border border-[#00ff9d]/20">
                            → Fix: {finding.fixed_version}
                          </span>
                        )}
                        {finding.advisory_id && (
                          <a
                            href={`https://osv.dev/vulnerability/${finding.advisory_id}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="text-xs font-mono text-[#00d4ff] hover:underline flex items-center gap-1 ml-auto"
                          >
                            <span>{finding.advisory_id}</span>
                            <ExternalLink size={11} />
                          </a>
                        )}
                      </div>

                      {finding.description && (
                        <p className="text-xs text-[#94a3b8] line-clamp-2 mt-1 leading-relaxed">
                          {finding.description}
                        </p>
                      )}

                      <div className="flex items-center gap-4 text-[11px] text-[#6b7a99] mt-2 font-mono">
                        {finding.manifest_file && (
                          <span>File: {finding.manifest_file}</span>
                        )}
                        <span>Status: {finding.status}</span>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Live Agent Terminal / SSE Event Log */}
      <div className="card p-0 overflow-hidden border-[#1a2540] bg-[#0a0e1a]">
        <div className="flex items-center justify-between px-4 py-2.5 bg-[#0f1628] border-b border-[#1a2540]">
          <div className="flex items-center gap-2 text-xs font-mono text-[#e2e8f0]">
            <Terminal size={14} className="text-[#00d4ff]" />
            <span>Agent Telemetry & Event Stream</span>
            {isRunning && (
              <span className="flex items-center gap-1 text-[11px] text-[#00ff9d] font-sans">
                <span className="w-2 h-2 rounded-full bg-[#00ff9d] animate-ping" />
                Live
              </span>
            )}
          </div>
          <span className="text-xs font-mono text-[#6b7a99]">{events.length} events logged</span>
        </div>

        <div
          ref={eventLogRef}
          className="p-4 font-mono text-xs max-h-72 overflow-y-auto space-y-1.5 bg-[#0a0e1a]"
        >
          {events.length === 0 ? (
            <div className="text-[#6b7a99] text-center py-6">
              Awaiting agent events...
            </div>
          ) : (
            events.map((ev, i) => {
              let tagColor = '#6b7a99';
              if (ev.event_type?.includes('start')) tagColor = '#00d4ff';
              if (ev.event_type?.includes('done') || ev.event_type?.includes('success')) tagColor = '#00ff9d';
              if (ev.event_type?.includes('fail') || ev.event_type?.includes('error')) tagColor = '#ff3b5c';
              if (ev.event_type?.includes('plan')) tagColor = '#ffd60a';

              return (
                <div key={ev.id || i} className="flex items-start gap-2 leading-relaxed">
                  <span className="text-[#475569] select-none text-[11px]">
                    {new Date(ev.created_at).toLocaleTimeString()}
                  </span>
                  <span
                    className="px-1.5 py-0.2 rounded text-[10px] uppercase font-bold shrink-0"
                    style={{ backgroundColor: `${tagColor}20`, color: tagColor }}
                  >
                    {ev.node || ev.event_type}
                  </span>
                  <span className="text-[#cbd5e1]">{ev.message}</span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
