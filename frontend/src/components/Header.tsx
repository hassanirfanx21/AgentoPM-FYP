// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Top bar: run status, workspace name and logout.
// WHY: Status is always visible.
// WORKS WITH: lib/runStatusPoller.ts.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { AlertCircle, CheckCircle2, Clock, FolderKanban, Loader2, LogOut, Play, UserCircle } from 'lucide-react';
import { apiFetch, clearSession } from '@/lib/http';
import { stageLabel } from '@/lib/stages';
import { subscribeRunStatus } from '@/lib/runStatusPoller';
import NewRunModal from './NewRunModal';

export default function Header() {
  const router = useRouter();
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [activeProject, setActiveProject] = useState<{ name?: string; id?: string } | null>(null);
  const [userProfile, setUserProfile] = useState<{ username?: string; email?: string } | null>(null);
  const [runInfo, setRunInfo] = useState<{ status: string; stage?: string; message?: string } | null>(null);
  const [tick, setTick] = useState(0);

  // Re-read local state whenever another component changes it (workspace switch, new run...)
  useEffect(() => {
    const load = () => {
      try { setActiveProject(JSON.parse(localStorage.getItem('agentopm_active_project') || 'null')); } catch { setActiveProject(null); }
      try { setUserProfile(JSON.parse(localStorage.getItem('agentopm_user') || 'null')); } catch { setUserProfile(null); }
      setTick((t) => t + 1);
    };
    load();
    window.addEventListener('agentopm:state', load);
    window.addEventListener('storage', load);
    return () => {
      window.removeEventListener('agentopm:state', load);
      window.removeEventListener('storage', load);
    };
  }, []);

  useEffect(() => {
    let unsubscribe: (() => void) | null = null;
    const activeRunId = localStorage.getItem('agentopm_active_run_id');
    if (!activeRunId) {
      setRunInfo(null);
      return;
    }
    // shared poller: one request per run no matter how many components watch it
    unsubscribe = subscribeRunStatus(activeRunId, (data, error) => {
      if (error === 'not_found') {
        localStorage.removeItem('agentopm_active_run_id');
        setRunInfo(null);
      } else if (data) {
        setRunInfo({ status: data.status, stage: data.stage, message: data.stage_message });
      }
    });
    return () => {
      if (unsubscribe) unsubscribe();
    };
  }, [tick]);

  // Other pages (e.g. the empty Backlog) can ask the header to open the upload dialog
  useEffect(() => {
    const open = () => setIsModalOpen(true);
    window.addEventListener('agentopm:new-run', open);
    return () => window.removeEventListener('agentopm:new-run', open);
  }, []);

  const signOut = useCallback(() => {
    clearSession();
    router.replace('/login');
  }, [router]);

  const badge = (() => {
    const base = 'text-xs px-2.5 py-1 rounded-md border font-semibold inline-flex items-center gap-1.5';
    if (!runInfo?.status) {
      return <span className={`${base} bg-slate-800/80 text-slate-300 border-border`}><Clock className="w-3.5 h-3.5" aria-hidden /> No run in progress</span>;
    }
    switch (runInfo.status) {
      case 'running':
      case 'resuming':
        return <span className={`${base} bg-accent/15 text-indigo-200 border-accent/40`}><Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden /> {stageLabel(runInfo.stage)}…</span>;
      case 'awaiting_review':
        return <Link href="/review" className={`${base} bg-amber-500/15 text-amber-200 border-amber-500/40 hover:bg-amber-500/25`}><CheckCircle2 className="w-3.5 h-3.5" aria-hidden /> Needs your review →</Link>;
      case 'completed':
        return <span className={`${base} bg-emerald-500/10 text-emerald-300 border-emerald-500/30`}><CheckCircle2 className="w-3.5 h-3.5" aria-hidden /> Run finished</span>;
      case 'error':
        return <span className={`${base} bg-rose-500/10 text-rose-200 border-rose-500/40`}><AlertCircle className="w-3.5 h-3.5" aria-hidden /> Run failed</span>;
      default:
        return <span className={`${base} bg-slate-800 text-slate-300 border-border`}>{runInfo.status}</span>;
    }
  })();

  return (
    <>
      <header className="min-h-16 bg-card border-b border-border px-4 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 sticky top-0 z-20 print:hidden">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 min-w-0">
          <div className="flex items-center gap-2" aria-live="polite">
            <span className="text-sm text-slate-300">Status:</span>
            {badge}
          </div>
          <div className="text-sm text-slate-300 truncate max-w-[18rem]" title={activeProject?.name}>
            Workspace: <span className="text-indigo-200 font-semibold">{activeProject?.name || 'none selected'}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link href="/projects" className="btn btn-ghost btn-sm">
            <FolderKanban className="w-4 h-4 text-accent-light" aria-hidden /> Workspaces
          </Link>

          <span className="hidden md:inline-flex items-center gap-1.5 text-sm text-slate-300 px-2" title={userProfile?.email}>
            <UserCircle className="w-4 h-4 text-emerald-400" aria-hidden />
            {userProfile?.username || 'Signed in'}
          </span>

          <button type="button" onClick={signOut} className="btn btn-ghost btn-sm" aria-label="Sign out">
            <LogOut className="w-4 h-4" aria-hidden /> <span className="hidden sm:inline">Sign out</span>
          </button>

          <button
            type="button"
            onClick={() => setIsModalOpen(true)}
            disabled={!activeProject?.id}
            title={activeProject?.id ? 'Upload customer feedback and start analysis' : 'Select a workspace first'}
            className="btn btn-primary btn-sm"
          >
            <Play className="w-4 h-4 fill-white" aria-hidden /> New feedback run
          </button>
        </div>
      </header>

      {isModalOpen && <NewRunModal onClose={() => setIsModalOpen(false)} />}
    </>
  );
}
