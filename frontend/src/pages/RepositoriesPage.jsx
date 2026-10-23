import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  GitBranch, Plus, ExternalLink, Loader2, AlertCircle, Shield, CheckCircle2
} from 'lucide-react';
import { api } from '../api';

export function RepositoriesPage() {
  const navigate = useNavigate();
  const [repos, setRepos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [urlInput, setUrlInput] = useState('');
  const [adding, setAdding] = useState(false);
  const [scanningId, setScanningId] = useState(null);
  const [error, setError] = useState(null);
  const [toast, setToast] = useState(null);

  const loadRepos = async () => {
    try {
      setLoading(true);
      const data = await api.getRepositories();
      setRepos(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch repositories');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRepos();
  }, []);

  const handleAddRepo = async (e) => {
    e.preventDefault();
    if (!urlInput.trim()) return;

    setAdding(true);
    setError(null);
    try {
      const created = await api.createRepository(urlInput.trim());
      setToast(`Repository ${created.owner}/${created.name} added!`);
      setUrlInput('');
      await loadRepos();
      setTimeout(() => setToast(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to connect repository');
    } finally {
      setAdding(false);
    }
  };

  const handleStartScan = async (repoId) => {
    setScanningId(repoId);
    setError(null);
    try {
      const scan = await api.createScan(repoId);
      navigate(`/scans/${scan.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to launch remediation scan');
      setScanningId(null);
    }
  };

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Toast */}
      {toast && (
        <div className="toast toast-success flex items-center gap-2">
          <CheckCircle2 size={16} />
          <span>{toast}</span>
        </div>
      )}

      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-[#e2e8f0]">Repositories</h1>
        <p className="text-sm text-[#6b7a99] mt-1">
          Target GitHub repositories monitored and remediated by the autonomous security agent.
        </p>
      </div>

      {/* Add Repository Box */}
      <div className="card border-[#00d4ff]/20 bg-[#0f1628]/90">
        <h2 className="text-sm font-semibold text-[#e2e8f0] uppercase tracking-wider mb-3 flex items-center gap-2">
          <Plus size={16} className="text-[#00d4ff]" />
          Connect Target Repository
        </h2>
        <form onSubmit={handleAddRepo} className="flex flex-col sm:flex-row gap-3">
          <input
            type="url"
            className="input flex-1 text-sm font-mono"
            placeholder="https://github.com/owner/repository"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            disabled={adding}
            required
          />
          <button
            type="submit"
            className="btn btn-primary text-xs py-2 px-5 flex items-center justify-center gap-2 whitespace-nowrap"
            disabled={adding || !urlInput.trim()}
          >
            {adding ? <Loader2 size={14} className="animate-spin" /> : <GitBranch size={14} />}
            <span>{adding ? 'Connecting...' : 'Connect Repository'}</span>
          </button>
        </form>
        <p className="text-xs text-[#6b7a99] mt-2">
          Example: <code className="text-[#00d4ff]">https://github.com/octocat/Hello-World</code> or your own repo URL.
        </p>
      </div>

      {error && (
        <div className="card border-[#ff3b5c]/30 bg-[#ff3b5c]/10 text-[#ff3b5c] p-4 text-sm flex items-center gap-3">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* Repositories List */}
      <div>
        <h2 className="text-base font-semibold text-[#e2e8f0] mb-4 flex items-center gap-2">
          <span>Connected Repositories</span>
          <span className="text-xs font-mono text-[#6b7a99]">({repos.length})</span>
        </h2>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="skeleton h-36 rounded-xl" />
            <div className="skeleton h-36 rounded-xl" />
          </div>
        ) : repos.length === 0 ? (
          <div className="card text-center py-12 text-[#6b7a99]">
            <GitBranch size={40} className="mx-auto mb-3 opacity-40 text-[#00d4ff]" />
            <p className="text-sm font-medium text-[#e2e8f0]">No repositories connected yet.</p>
            <p className="text-xs mt-1">Paste a GitHub repository URL above to get started.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {repos.map((repo) => (
              <div key={repo.id} className="card hover:border-[#00d4ff]/40 flex flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="text-xs text-[#6b7a99] font-mono">{repo.owner}</div>
                      <h3 className="text-lg font-bold text-[#e2e8f0] mt-0.5">{repo.name}</h3>
                    </div>
                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[#6b7a99] hover:text-[#00d4ff] p-1.5 transition-colors"
                      title="Open on GitHub"
                    >
                      <ExternalLink size={16} />
                    </a>
                  </div>

                  <div className="mt-4 flex items-center gap-3 text-xs text-[#6b7a99]">
                    <div className="flex items-center gap-1 font-mono">
                      <GitBranch size={13} className="text-[#00d4ff]" />
                      <span>{repo.default_branch}</span>
                    </div>
                    <span>•</span>
                    <div>Added {new Date(repo.created_at).toLocaleDateString()}</div>
                  </div>
                </div>

                <div className="mt-6 pt-4 border-t border-[#1a2540] flex items-center justify-between">
                  <span className="text-xs text-[#6b7a99] font-mono">
                    ID: {repo.id.slice(0, 8)}
                  </span>
                  <button
                    onClick={() => handleStartScan(repo.id)}
                    disabled={scanningId === repo.id}
                    className="btn btn-primary text-xs py-1.5 px-3.5 flex items-center gap-1.5"
                  >
                    {scanningId === repo.id ? (
                      <>
                        <Loader2 size={13} className="animate-spin" />
                        <span>Initializing...</span>
                      </>
                    ) : (
                      <>
                        <Shield size={13} />
                        <span>Launch Scan</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
