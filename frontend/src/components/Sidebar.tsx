// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Left navigation.
// WHY: One-click access to every page.
// WORKS WITH: layout.tsx.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  AlertTriangle,
  Brain,
  CheckSquare,
  FileText,
  FolderKanban,
  LayoutDashboard,
  Menu,
  Network,
  X,
  Zap,
} from 'lucide-react';

// Plain-language labels first; the technical stage is secondary help text.
const navItems = [
  { href: '/projects', label: 'Workspaces', hint: 'Your products', icon: FolderKanban },
  { href: '/', label: 'Backlog', hint: 'Ranked feedback themes', icon: LayoutDashboard },
  { href: '/review', label: 'Review & approve', hint: 'Nothing publishes without you', icon: CheckSquare },
  { href: '/prd', label: 'PRDs & stories', hint: 'Requirements per theme', icon: FileText },
  { href: '/trace', label: 'Traceability', hint: 'Story → feedback proof', icon: Network },
  { href: '/conflicts', label: 'Conflicts', hint: 'Features that clash', icon: AlertTriangle },
  { href: '/precedents', label: 'Past decisions', hint: 'Institutional memory', icon: Brain },
];

export default function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [model, setModel] = useState<string>('');

  // Close the mobile drawer on navigation
  useEffect(() => setOpen(false), [pathname]);

  // Show the model the server actually uses (this used to be a hard-coded, wrong name)
  useEffect(() => {
    fetch('/api/backend/health')
      .then((r) => (r.ok ? r.json() : null))
      .then((h) => h?.model && setModel(h.model))
      .catch(() => {});
  }, []);

  if (pathname === '/login') return null;

  const nav = (
    <nav aria-label="Main" className="px-3 py-4 space-y-1">
      {navItems.map((item) => {
        const Icon = item.icon;
        const isActive = item.href === '/' ? pathname === '/' : pathname === item.href || pathname?.startsWith(item.href + '/');
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={isActive ? 'page' : undefined}
            className={`flex items-center gap-3 px-3 py-2.5 min-h-[44px] rounded-lg transition-colors ${
              isActive
                ? 'bg-accent/20 text-white border border-accent/40'
                : 'text-slate-300 hover:text-white hover:bg-slate-800/60 border border-transparent'
            }`}
          >
            <Icon className={`w-5 h-5 shrink-0 ${isActive ? 'text-indigo-300' : 'text-slate-400'}`} aria-hidden />
            <span className="leading-tight">
              <span className="block text-sm font-semibold">{item.label}</span>
              <span className="block text-xs text-slate-400">{item.hint}</span>
            </span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <>
      {/* Mobile top bar */}
      <div className="lg:hidden fixed top-0 inset-x-0 z-40 h-12 bg-card border-b border-border flex items-center px-3 gap-3 print:hidden">
        <button
          type="button"
          className="p-2 rounded-md text-slate-200 hover:bg-slate-800"
          aria-label={open ? 'Close menu' : 'Open menu'}
          aria-expanded={open}
          aria-controls="sidebar-drawer"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X className="w-5 h-5" aria-hidden /> : <Menu className="w-5 h-5" aria-hidden />}
        </button>
        <span className="font-bold text-white">AgentoPM</span>
      </div>

      <aside
        id="sidebar-drawer"
        className={`bg-card border-r border-border flex-col justify-between h-screen z-30 select-none print:hidden w-72 lg:w-64
          fixed lg:sticky top-0 left-0 pt-12 lg:pt-0 ${open ? 'flex' : 'hidden lg:flex'}`}
      >
        <div>
          <div className="hidden lg:flex h-16 items-center px-5 border-b border-border gap-3">
            <div className="w-9 h-9 rounded-lg bg-accent/20 border border-accent/40 flex items-center justify-center" aria-hidden>
              <Zap className="w-4 h-4 text-accent fill-accent" />
            </div>
            <div>
              <div className="font-bold text-base text-slate-100 tracking-tight">AgentoPM</div>
              <p className="text-xs text-slate-400">Feedback → reviewed tickets</p>
            </div>
          </div>
          {nav}
        </div>

        <div className="p-4 m-3 rounded-lg bg-slate-950/60 border border-border/80 text-xs text-slate-300 leading-snug">
          <div className="font-semibold text-slate-200 mb-1">AI model</div>
          <span className="font-mono">{model || '…'}</span>
          <p className="mt-2 text-slate-400">The AI drafts. You decide what gets published.</p>
        </div>
      </aside>
    </>
  );
}
