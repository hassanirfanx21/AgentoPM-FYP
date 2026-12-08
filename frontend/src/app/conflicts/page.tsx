// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Shows conflicts between PRDs and past-decision alerts.
// WHY: Lets the PM see contradictions before approving.
// WORKS WITH: Deliverables API.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, Brain, CheckCircle2, Database, FolderGit2, Loader2, ShieldCheck } from 'lucide-react';
import { apiFetch } from '@/lib/http';

const PRECEDENT_MARKER = 'Institutional Memory Precedent';
const FAILED_PREFIX = '⚠️ Conflict analysis could not be completed';

export default function ConflictsPage() {
  const [report, setReport] = useState<any>(null);
  const [prdCount, setPrdCount] = useState(0);
  const [workspaceName, setWorkspaceName] = useState('');
  const [loading, setLoading] = useState(true);
  const [hasRun, setHasRun] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let runId: string | null = null;
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (proj?.name) setWorkspaceName(proj.name);
      if (proj?.id) runId = localStorage.getItem(`agentopm_run_${proj.id}`);
    } catch { /* ignore */ }
    runId = runId || localStorage.getItem('agentopm_active_run_id');
    if (!runId) {
      setHasRun(false);
      setLoading(false);
      return;
    }
    apiFetch(`/api/backend/api/runs/${runId}/deliverables`)
      .then(async (res) => {
        if (!res.ok) throw new Error();
        const data = await res.json();
        setReport(data.conflict_report || null);
        setPrdCount((data.prds || []).length);
      })
      .catch(() => setError('Could not load the conflict report. Check your connection and try again.'))
      .finally(() => setLoading(false));
  }, []);

  // "Conflicts" are clashes between features. Past-decision alerts are a different thing and are
  // shown separately, so they no longer inflate the conflict count.
  const all: any[] = report?.conflicts || [];
  const isPrecedent = (c: any) => (c.prd_b || c.prd_b_theme) === PRECEDENT_MARKER;
  const conflicts = all.filter((c) => !isPrecedent(c));
  const alerts = all.filter(isPrecedent);
  const analysisFailed = (report?.summary || '').startsWith(FAILED_PREFIX);

  const Header = (
    <header className="card p-6 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-indigo-200">
          <ShieldCheck className="w-4 h-4" aria-hidden /> Checked before you commit engineering time
        </div>
        {workspaceName && (
          <span className="inline-flex items-center gap-1.5 text-sm px-2.5 py-0.5 rounded bg-slate-900 border border-border text-slate-200">
            <FolderGit2 className="w-4 h-4 text-accent-light" aria-hidden /> {workspaceName}
          </span>
        )}
      </div>
      <h1 className="text-2xl font-bold text-white tracking-tight">Feature conflicts</h1>
      <p className="text-sm text-slate-300 max-w-3xl">
        The AI compares the drafted PRDs and flags features that would fight over the same system, data or screen.
      </p>
    </header>
  );

  if (loading) {
    return (
      <div className="card p-12 text-center text-slate-300" role="status">
        <Loader2 className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" aria-hidden /> Loading…
      </div>
    );
  }

  if (!hasRun || (!report && !error)) {
    return (
      <div className="space-y-6">
        {Header}
        <div className="card p-10 text-center space-y-3">
          <p className="text-slate-200 font-semibold">No conflict report yet</p>
          <p className="text-sm text-slate-300">Conflicts are checked after the AI has drafted at least two PRDs.</p>
          <Link href="/" className="btn btn-primary">Go to Backlog</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {Header}

      {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100">{error}</div>}

      {analysisFailed && (
        <div role="alert" className="rounded-lg border border-amber-500/50 bg-amber-950/40 p-5 flex gap-3 text-amber-100">
          <AlertTriangle className="w-6 h-6 text-amber-400 shrink-0" aria-hidden />
          <div className="space-y-1">
            <h2 className="font-bold">Conflicts were not checked</h2>
            <p className="text-sm">{report.summary.replace(FAILED_PREFIX, '').trim()}</p>
          </div>
        </div>
      )}

      {!analysisFailed && conflicts.length === 0 && (
        <div className="card p-10 text-center space-y-2">
          <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" aria-hidden />
          <h2 className="text-lg font-bold text-white">{prdCount < 2 ? 'Nothing to compare yet' : 'No conflicts found'}</h2>
          <p className="text-sm text-slate-300 max-w-md mx-auto">
            {prdCount < 2
              ? 'Only one PRD was drafted, so there is nothing to clash with.'
              : `The AI compared ${prdCount} PRDs and found no features that clash. This is an automated check — still skim the PRDs yourself.`}
          </p>
        </div>
      )}

      {conflicts.length > 0 && (
        <section aria-label="Conflicts" className="space-y-4">
          <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 flex items-center gap-3 text-amber-100">
            <AlertTriangle className="w-5 h-5 text-amber-400" aria-hidden />
            <span className="font-semibold">{conflicts.length} possible conflict{conflicts.length === 1 ? '' : 's'} to resolve</span>
          </div>
          <ul className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {conflicts.map((item: any, i: number) => {
              const a = item.prd_a || item.prd_a_theme || 'Feature A';
              const b = item.prd_b || item.prd_b_theme || 'Feature B';
              const desc = item.description || item.conflict_description || 'A conflict was detected.';
              const fix = item.resolution || item.recommended_resolution || '';
              return (
                <li key={i} className="card p-5 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-bold text-rose-300"><Database className="w-4 h-4" aria-hidden /> Conflict {i + 1}</div>
                  <h2 className="font-bold text-white">{a} <span className="text-slate-400 font-normal">vs</span> {b}</h2>
                  <p className="text-sm text-slate-200 leading-relaxed">{desc}</p>
                  {fix && (
                    <div className="bg-slate-950 p-3 rounded-lg border border-border space-y-1">
                      <div className="text-sm font-semibold text-emerald-300">Suggested resolution</div>
                      <p className="text-sm text-slate-200 leading-relaxed">{fix}</p>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {alerts.length > 0 && (
        <section aria-label="Past decisions" className="space-y-3">
          <h2 className="text-lg font-bold text-white flex items-center gap-2"><Brain className="w-5 h-5 text-sky-300" aria-hidden /> You decided on similar themes before</h2>
          <ul className="space-y-3">
            {alerts.map((a: any, i: number) => (
              <li key={i} className="card p-4 border-sky-500/30 text-sm text-slate-200">
                <strong className="text-white">{a.prd_a || a.prd_a_theme}</strong>: {a.description || a.conflict_description}
              </li>
            ))}
          </ul>
          <Link href="/precedents" className="btn btn-ghost btn-sm inline-flex">See past decisions</Link>
        </section>
      )}
    </div>
  );
}
