import React from 'react';
import { NavLink, Link } from 'react-router-dom';
import {
  Shield,
  LayoutDashboard,
  GitBranch,
  Search,
  Bug,
  Settings,
} from 'lucide-react';
import clsx from 'clsx';

const navItems = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/repositories', label: 'Repositories', icon: GitBranch },
  { to: '/scans', label: 'Scans', icon: Search },
  { to: '/findings', label: 'Findings', icon: Bug },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function Sidebar() {
  return (
    <aside
      className="fixed left-0 top-0 h-full w-64 flex flex-col z-50 bg-[#0d1225] border-r border-[#1a2540]"
      style={{
        background: 'linear-gradient(180deg, #0d1225 0%, #0a0e1a 100%)',
      }}
    >
      {/* Brand Header */}
      <div className="px-6 py-6 border-b border-[#1a2540]">
        <Link to="/dashboard" className="flex items-center gap-3 group">
          <div
            className="w-9 h-9 rounded-lg flex items-center justify-center shadow-lg shadow-cyan-500/20 group-hover:scale-105 transition-transform"
            style={{ background: 'linear-gradient(135deg, #00d4ff, #7b61ff)' }}
          >
            <Shield size={20} className="text-black font-bold" />
          </div>
          <div>
            <div className="font-bold text-base text-[#e2e8f0] tracking-tight">VulnFixer</div>
            <div className="text-xs text-[#6b7a99] font-mono">Agentic Remediation</div>
          </div>
        </Link>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 px-3 py-5 space-y-1 overflow-y-auto">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              clsx(
                'flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all duration-200',
                isActive
                  ? 'text-[#00d4ff] bg-[#00d4ff]/10 border-l-[3px] border-[#00d4ff]'
                  : 'text-[#6b7a99] hover:text-[#e2e8f0] hover:bg-white/5 border-l-[3px] border-transparent'
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon size={18} className={isActive ? 'text-[#00d4ff]' : 'text-[#6b7a99]'} />
                <span>{label}</span>
                {isActive && (
                  <div className="ml-auto w-1.5 h-1.5 rounded-full bg-[#00d4ff] shadow-sm shadow-cyan-400" />
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* System Status Panel */}
      <div className="p-4 mx-3 mb-4 rounded-xl border border-[#1a2540] bg-[#0f1628]/80 text-xs">
        <div className="flex items-center justify-between text-[#94a3b8] mb-2 font-mono">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#00ff9d] animate-pulse" />
            AGENT CORE
          </span>
          <span className="text-[#00d4ff]">React JS</span>
        </div>
        <div className="space-y-1 text-[#6b7a99]">
          <div className="flex justify-between">
            <span>LangGraph:</span>
            <span className="text-[#e2e8f0] font-mono">Connected</span>
          </div>
          <div className="flex justify-between">
            <span>Scanner:</span>
            <span className="text-[#e2e8f0] font-mono">OSV.dev</span>
          </div>
          <div className="flex justify-between">
            <span>Sandbox:</span>
            <span className="text-[#e2e8f0] font-mono">Isolated</span>
          </div>
        </div>
      </div>
    </aside>
  );
}
