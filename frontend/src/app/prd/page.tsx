// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Lists the PRDs of the current run.
// WHY: Entry point to read each PRD.
// WORKS WITH: GET /api/runs/{id}/deliverables.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { FileText, FolderKanban, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/http';

interface PRDSummary {
  cluster_id: number;
  cluster_theme: string;
  priority_score: number;
  problem_statement: string;
  full_text?: string;
}

/** Index of the PRDs of the active run (the sidebar used to link to a hard-coded /prd/1). */
export default function PRDIndexPage() {
  const [prds, setPrds] = useState<PRDSummary[]>([]);
  const [tickets, setTickets] = useState<Record<number, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let runId: string | null = null;
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (proj?.id) runId = localStorage.getItem(`agentopm_run_${proj.id}`);
    } catch { /* ignore */ }
    runId = runId || localStorage.getItem('agentopm_active_run_id');
    if (!runId) {
      setLoading(false);
      return;
    }
    apiFetch(`/api/backend/api/runs/${runId}/deliverables`)
      .then(async (res) => {
        if (!res.ok) throw new Error();
        const data = await res.json();
        setPrds(data.prds || []);
        const counts: Record<number, number> = {};
        (data.tickets || []).forEach((t: any) => (counts[t.cluster_id] = (t.stories || []).length));
        setTickets(counts);
      })
      .catch(() => setError('Could not load the PRDs. Check your connection and try again.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <header className="card p-6">
        <h1 className="text-2xl font-bold text-white">PRDs & Jira stories</h1>
        <p className="text-sm text-slate-300 mt-1">One requirements document and a set of user stories for each theme found in the feedback.</p>
      </header>

      {loading && (
        <div className="card p-10 text-center text-slate-300" role="status">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-accent" aria-hidden /> Loading…
        </div>
      )}

      {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100">{error}</div>}

      {!loading && !error && prds.length === 0 && (
        <div className="card p-10 text-center space-y-3">
          <FileText className="w-8 h-8 text-slate-400 mx-auto" aria-hidden />
          <h2 className="text-lg font-bold text-white">No PRDs yet</h2>
          <p className="text-sm text-slate-300 max-w-md mx-auto">Start a feedback run from the Backlog. PRDs appear here once the AI has finished writing them.</p>
          <Link href="/" className="btn btn-primary"><FolderKanban className="w-4 h-4" aria-hidden /> Go to Backlog</Link>
        </div>
      )}

      <ul className="space-y-3">
        {prds.map((p) => {
          const placeholder = (p.full_text || '').includes('AUTO-GENERATED PLACEHOLDER');
          return (
            <li key={p.cluster_id}>
              <Link href={`/prd/${p.cluster_id}`} className="card p-5 flex flex-col sm:flex-row sm:items-center gap-3 hover:border-accent/50 transition-colors">
                <div className="flex-1 min-w-0">
                  <h2 className="font-semibold text-white">{p.cluster_theme}</h2>
                  <p className="text-sm text-slate-300 line-clamp-2 mt-1">{p.problem_statement}</p>
                </div>
                <div className="flex items-center gap-2 text-xs shrink-0">
                  {placeholder && <span className="px-2 py-1 rounded bg-amber-500/15 border border-amber-500/40 text-amber-200 font-semibold">Not AI-written</span>}
                  <span className="px-2 py-1 rounded bg-slate-800 border border-border text-slate-200">{tickets[p.cluster_id] ?? 0} stories</span>
                  <span className="px-2 py-1 rounded bg-accent/15 border border-accent/30 text-indigo-200 font-semibold">Priority {p.priority_score.toFixed(1)}/10</span>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
