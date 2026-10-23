import React, { useEffect, useState } from 'react';
import {
  Shield, Cpu, Database, CheckCircle2, RefreshCw
} from 'lucide-react';

export function SettingsPage() {
  const [backendHealth, setBackendHealth] = useState('checking');

  const checkHealth = async () => {
    setBackendHealth('checking');
    try {
      const res = await fetch('/api/health');
      if (res.ok) {
        setBackendHealth('healthy');
      } else {
        setBackendHealth('down');
      }
    } catch {
      setBackendHealth('down');
    }
  };

  useEffect(() => {
    checkHealth();
  }, []);

  return (
    <div className="space-y-6 animate-fade-in max-w-4xl">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#e2e8f0]">Platform Settings & Diagnostics</h1>
          <p className="text-sm text-[#6b7a99] mt-1">
            System configuration, agent parameters, and infrastructure connectivity.
          </p>
        </div>
        <button
          onClick={checkHealth}
          className="btn btn-ghost text-xs py-2 px-3 flex items-center gap-1.5"
        >
          <RefreshCw size={13} className={backendHealth === 'checking' ? 'animate-spin' : ''} />
          Check Connectivity
        </button>
      </div>

      {/* Backend Status Card */}
      <div className="card">
        <h2 className="text-base font-semibold text-[#e2e8f0] mb-3 flex items-center gap-2">
          <Database size={18} className="text-[#00d4ff]" />
          <span>Core API & Database Connectivity</span>
        </h2>
        <div className="flex items-center justify-between p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
          <div className="flex items-center gap-3">
            <span
              className={`w-3 h-3 rounded-full ${
                backendHealth === 'healthy'
                  ? 'bg-[#00ff9d] shadow-sm shadow-emerald-400'
                  : backendHealth === 'down'
                  ? 'bg-[#ff3b5c] shadow-sm shadow-red-400'
                  : 'bg-[#ffd60a] animate-pulse'
              }`}
            />
            <div>
              <div className="text-sm font-medium text-[#e2e8f0]">FastAPI Backend</div>
              <div className="text-xs text-[#6b7a99] font-mono">http://localhost:8000/api/health</div>
            </div>
          </div>
          <span
            className={`text-xs font-mono font-bold uppercase px-2.5 py-1 rounded ${
              backendHealth === 'healthy'
                ? 'bg-[#00ff9d]/10 text-[#00ff9d] border border-[#00ff9d]/30'
                : backendHealth === 'down'
                ? 'bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30'
                : 'bg-[#ffd60a]/10 text-[#ffd60a] border border-[#ffd60a]/30'
            }`}
          >
            {backendHealth}
          </span>
        </div>
      </div>

      {/* Agent & LangGraph Configuration */}
      <div className="card space-y-4">
        <h2 className="text-base font-semibold text-[#e2e8f0] flex items-center gap-2">
          <Cpu size={18} className="text-[#7b61ff]" />
          <span>Autonomous Agent Parameters</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono">
          <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
            <div className="text-[#6b7a99] uppercase mb-1">Frontend Stack</div>
            <div className="text-[#e2e8f0] font-bold">React.js (JavaScript + JSX)</div>
            <div className="text-[11px] text-[#6b7a99] mt-1 font-sans">
              Ultra-fast HMR powered by Vite 6 and Tailwind CSS
            </div>
          </div>

          <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
            <div className="text-[#6b7a99] uppercase mb-1">Max Repair Attempts</div>
            <div className="text-[#00d4ff] font-bold">3 attempts per vulnerability</div>
            <div className="text-[11px] text-[#6b7a99] mt-1 font-sans">
              Strict loop-breaking route stops retry storms
            </div>
          </div>

          <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
            <div className="text-[#6b7a99] uppercase mb-1">Failure Classification</div>
            <div className="text-[#00ff9d] font-bold">Heuristic + LLM Analysis</div>
            <div className="text-[11px] text-[#6b7a99] mt-1 font-sans">
              Identifies removed APIs, deprecations, syntax errors
            </div>
          </div>

          <div className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1a2540]">
            <div className="text-[#6b7a99] uppercase mb-1">Human Gate Enforcement</div>
            <div className="text-[#7b61ff] font-bold">Database State-Driven Gate</div>
            <div className="text-[11px] text-[#6b7a99] mt-1 font-sans">
              Requires explicit analyst approval prior to PR creation
            </div>
          </div>
        </div>
      </div>

      {/* Security & Sandbox Policies */}
      <div className="card space-y-3">
        <h2 className="text-base font-semibold text-[#e2e8f0] flex items-center gap-2">
          <Shield size={18} className="text-[#00d4ff]" />
          <span>Execution Isolation & Safety Guardrails</span>
        </h2>
        <ul className="space-y-2 text-xs text-[#94a3b8]">
          <li className="flex items-start gap-2">
            <CheckCircle2 size={15} className="text-[#00ff9d] shrink-0 mt-0.5" />
            <span>Path Traversal Defense: All manifest edits and git operations are strictly verified within the isolated workspace path.</span>
          </li>
          <li className="flex items-start gap-2">
            <CheckCircle2 size={15} className="text-[#00ff9d] shrink-0 mt-0.5" />
            <span>Secret Redaction: GitHub tokens, API keys, and bearer tokens are automatically masked from all logs and SSE events.</span>
          </li>
          <li className="flex items-start gap-2">
            <CheckCircle2 size={15} className="text-[#00ff9d] shrink-0 mt-0.5" />
            <span>Deterministic Version Pinning: Dependency upgrades pin exact semver identifiers in requirements.txt and package.json.</span>
          </li>
        </ul>
      </div>
    </div>
  );
}
