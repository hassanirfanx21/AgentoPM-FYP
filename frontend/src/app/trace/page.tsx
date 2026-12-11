// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Traceability table: which feedback rows support which theme, PRD and story; CSV export.
// WHY: Lets anyone audit where a story came from.
// WORKS WITH: /api/runs/{id}/traceability.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Download, FolderKanban, Loader2, ShieldCheck } from 'lucide-react';
import { apiFetch, apiJson, errorMessage } from '@/lib/http';
import { useToast } from '@/components/ui';
import InfoTip from '@/components/InfoTip';

interface Row {
  theme_id: number; theme: string; prd_priority: number | null; epic: string; story: string;
  story_points: number | null; estimate_basis: string; feedback_ids: string[]; feedback_quotes: string[]; prd_evidence_ids: string[];
}
interface AuditEvent { ts: string; user_id: string | null; run_id: string | null; action: string; detail: string }

const ACTION_LABEL: Record<string, string> = {
  review_submitted: 'Review submitted', manual_publish: 'Published manually', integration_connected: 'Tool connected',
  integration_disconnected: 'Tool disconnected', project_deleted: 'Workspace deleted', login: 'Signed in', login_failed: 'Failed sign-in',
};

export default function TracePage() {
  const toast = useToast();
  const [runId, setRunId] = useState<string | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let rid: string | null = null, pid: string | null = null;
    try {
      const p = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (p?.id) { pid = p.id; rid = localStorage.getItem(`agentopm_run_${p.id}`); }
    } catch { /* ignore */ }
    rid = rid || localStorage.getItem('agentopm_active_run_id');
    setRunId(rid); setProjectId(pid);
    if (!rid) { setLoading(false); return; }
    Promise.all([
      apiJson(`/api/backend/api/runs/${rid}/traceability`),
      pid ? apiJson(`/api/backend/api/projects/${pid}/audit`).catch(() => ({ events: [] })) : Promise.resolve({ events: [] }),
    ])
      .then(([t, a]) => { setRows(t.rows || []); setAudit(a.events || []); })
      .catch((e) => setError(errorMessage(e, 'Could not load the traceability matrix.')))
      .finally(() => setLoading(false));
  }, []);

  const byTheme = useMemo(() => {
    const groups: Record<number, Row[]> = {};
    rows.forEach((r) => { (groups[r.theme_id] = groups[r.theme_id] || []).push(r); });
    return Object.keys(groups).map((k) => [Number(k), groups[Number(k)]] as [number, Row[]]);
  }, [rows]);

  const download = async () => {
    if (!runId) return;
    try {
      const res = await apiFetch(`/api/backend/api/runs/${runId}/traceability?format=csv`);
      if (!res.ok) throw new Error();
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url; a.download = `traceability_${runId}.csv`; document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      toast('success', 'Traceability matrix downloaded.');
    } catch { toast('error', 'Could not download the file.'); }
  };

  if (loading) return <div className="card p-12 text-center text-slate-300" role="status"><Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-accent" aria-hidden /> Loading…</div>;

  return (
    <div className="space-y-6">
      <header className="card p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold text-indigo-200 mb-1"><ShieldCheck className="w-4 h-4" aria-hidden /> Proof, not promises</div>
          <h1 className="text-2xl font-bold text-white">Traceability matrix
            <InfoTip title="How to read this">Each row is one Jira story. The F-numbers are the customer feedback rows the story was written from; expand them to read the exact customer words. Download it as a spreadsheet for audits or your report.</InfoTip>
          </h1>
          <p className="text-sm text-slate-300 mt-1 max-w-2xl">Theme → PRD → epic → story → the customer feedback behind it.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={download} disabled={!rows.length}><Download className="w-4 h-4" aria-hidden /> Download CSV</button>
      </header>

      {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100">{error}</div>}

      {!runId || (!rows.length && !error) ? (
        <div className="card p-10 text-center space-y-3">
          <FolderKanban className="w-9 h-9 text-slate-500 mx-auto" aria-hidden />
          <p className="text-slate-200 font-semibold">Nothing to trace yet</p>
          <p className="text-sm text-slate-300">Run an analysis first; the matrix is built from its PRDs and stories.</p>
          <Link href="/" className="btn btn-primary">Go to Backlog</Link>
        </div>
      ) : (
        <div className="space-y-4">
          {byTheme.map(([tid, list]) => (
            <section key={tid} className="card p-5 space-y-3">
              <div>
                <h2 className="text-lg font-bold text-white">{list[0].theme || `Theme ${tid}`}</h2>
                <p className="text-sm text-slate-300">Epic: {list[0].epic}{list[0].prd_evidence_ids.length ? ` · PRD quotes: ${list[0].prd_evidence_ids.join(', ')}` : ''}</p>
              </div>
              <ul className="space-y-2">
                {list.map((r, i) => (
                  <li key={i} className="bg-slate-950 border border-border rounded-lg p-3 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 justify-between">
                      <span className="text-slate-100 font-medium">{r.story || '(epic only)'}</span>
                      <span className="text-xs text-slate-300">{r.story_points ? `${r.story_points} pts · ${r.estimate_basis}` : 'not estimated'}</span>
                    </div>
                    {r.feedback_ids.length > 0 ? (
                      <details className="text-sm">
                        <summary className="cursor-pointer text-indigo-300 min-h-[28px]">From {r.feedback_ids.length} customer feedback item(s): {r.feedback_ids.join(', ')}</summary>
                        <ul className="mt-1 space-y-1">{r.feedback_quotes.map((q, k) => <li key={k} className="italic text-slate-300">{r.feedback_ids[k]}: “{q}”</li>)}</ul>
                      </details>
                    ) : <p className="text-sm text-amber-200">No feedback cited for this story.</p>}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      <section className="card p-5 space-y-3" aria-label="Activity log">
        <h2 className="text-lg font-bold text-white">Decision and activity log
          <InfoTip title="Audit trail">An append-only record of who reviewed, published, connected tools or signed in on this workspace, and when. Nothing here can be edited.</InfoTip>
        </h2>
        {audit.length === 0 ? <p className="text-sm text-slate-300">No activity recorded yet.</p> : (
          <ul className="divide-y divide-border">
            {audit.map((e, i) => (
              <li key={i} className="py-2 text-sm flex flex-wrap gap-x-3 gap-y-1">
                <span className="text-slate-400 w-44 shrink-0">{new Date(e.ts.replace(' ', 'T') + 'Z').toLocaleString()}</span>
                <span className="text-white font-medium w-44 shrink-0">{ACTION_LABEL[e.action] || e.action}</span>
                <span className="text-slate-300 break-words min-w-0 flex-1">{e.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
