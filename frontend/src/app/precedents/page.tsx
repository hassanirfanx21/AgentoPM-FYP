// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Browse (and clear) the saved history of past decisions.
// WHY: Institutional memory made visible.
// WORKS WITH: /api/projects/{id}/precedents.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Brain, FolderGit2, Loader2, Trash2 } from 'lucide-react';
import { apiFetch, apiJson, errorMessage } from '@/lib/http';
import { useConfirm, useToast } from '@/components/ui';

interface PrecedentItem {
  id: string;
  theme_name: string;
  summary: string;
  status: string;
  decision_reason: string;
  run_id: string;
  created_at: string;
  mention_count_at_decision: number;
  priority_score_at_decision: number;
  jira_epic_key?: string;
}

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  APPROVED: { label: 'Approved', cls: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40' },
  REJECTED: { label: 'Rejected', cls: 'bg-rose-500/15 text-rose-200 border-rose-500/40' },
  DEFERRED: { label: 'Decide later', cls: 'bg-amber-500/15 text-amber-200 border-amber-500/40' },
  SHIPPED: { label: 'Shipped', cls: 'bg-sky-500/15 text-sky-200 border-sky-500/40' },
};

export default function PrecedentsPage() {
  const toast = useToast();
  const confirm = useConfirm();
  const [precedents, setPrecedents] = useState<PrecedentItem[]>([]);
  const [workspace, setWorkspace] = useState<{ id: string; name: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (id: string) => {
    try {
      const data = await apiJson(`/api/backend/api/projects/${id}/precedents`);
      setPrecedents(Array.isArray(data.precedents) ? data.precedents : []);
      setError('');
    } catch (e) {
      setError(errorMessage(e, 'Could not load past decisions.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (proj?.id) {
        setWorkspace({ id: proj.id, name: proj.name || 'Workspace' });
        load(proj.id);
        return;
      }
    } catch { /* ignore */ }
    setLoading(false);
  }, [load]);

  const handleClear = async () => {
    if (!workspace) return;
    const ok = await confirm({
      title: 'Erase all past decisions?',
      tone: 'danger',
      confirmLabel: 'Erase history',
      message: (
        <>
          This permanently deletes the {precedents.length} decision(s) remembered for <strong>{workspace.name}</strong>. The AI will no longer warn
          you when similar feedback comes back. This cannot be undone.
        </>
      ),
    });
    if (!ok) return;
    setClearing(true);
    try {
      const res = await apiFetch(`/api/backend/api/projects/${workspace.id}/precedents`, { method: 'DELETE' });
      if (!res.ok) throw new Error();
      setPrecedents([]);
      toast('success', 'Past decisions erased for this workspace.');
    } catch {
      toast('error', 'Could not erase the history. Nothing was deleted.');
    } finally {
      setClearing(false);
    }
  };

  return (
    <div className="space-y-6">
      <header className="card p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-indigo-200 mb-1">
            <Brain className="w-4 h-4" aria-hidden /> Institutional memory
            {workspace && (
              <span className="inline-flex items-center gap-1 text-sm px-2 py-0.5 rounded bg-slate-900 border border-border text-slate-200 font-normal">
                <FolderGit2 className="w-3.5 h-3.5 text-accent-light" aria-hidden /> {workspace.name}
              </span>
            )}
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Past decisions</h1>
          <p className="text-sm text-slate-300 max-w-2xl">
            Every approve / later / reject you make is remembered for this workspace only. When similar feedback returns, the AI reminds you what you decided and why.
          </p>
        </div>
        <button type="button" onClick={handleClear} disabled={precedents.length === 0 || clearing} className="btn btn-danger shrink-0">
          {clearing ? <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Erasing…</> : <><Trash2 className="w-4 h-4" aria-hidden /> Erase history</>}
        </button>
      </header>

      {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100">{error}</div>}

      {loading ? (
        <div className="card p-12 text-center text-slate-300" role="status"><Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-accent" aria-hidden /> Loading…</div>
      ) : precedents.length === 0 && !error ? (
        <div className="card p-12 text-center space-y-3">
          <Brain className="w-10 h-10 text-slate-500 mx-auto" aria-hidden />
          <h2 className="text-lg font-bold text-white">No decisions recorded yet</h2>
          <p className="text-sm text-slate-300 max-w-md mx-auto">After you submit a review, your decisions for “{workspace?.name || 'this workspace'}” appear here.</p>
          <Link href="/review" className="btn btn-ghost">Go to review</Link>
        </div>
      ) : (
        <ul className="space-y-3">
          {precedents.map((item) => {
            const st = STATUS_STYLE[item.status] || { label: item.status, cls: 'bg-slate-800 text-slate-200 border-border' };
            return (
              <li key={item.id} className="card p-5 space-y-3">
                <div className="flex flex-col md:flex-row md:items-start justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-lg font-bold text-white">{item.theme_name}</h2>
                      <span className={`px-2.5 py-0.5 rounded border text-xs font-semibold ${st.cls}`}>{st.label}</span>
                    </div>
                    <p className="text-sm text-slate-300">{item.summary}</p>
                  </div>
                  {item.decision_reason && (
                    <div className="md:text-right shrink-0 text-sm">
                      <div className="text-slate-400">Reason</div>
                      <div className="text-slate-100">“{item.decision_reason}”</div>
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-slate-300 border-t border-border pt-3">
                  {item.created_at && <span>{new Date(item.created_at).toLocaleDateString()}</span>}
                  <span>{item.mention_count_at_decision} mention(s) at the time</span>
                  <span>Priority {Number(item.priority_score_at_decision || 0).toFixed(1)}</span>
                  {item.jira_epic_key && <span className="text-indigo-300 font-semibold">Jira {item.jira_epic_key}</span>}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
