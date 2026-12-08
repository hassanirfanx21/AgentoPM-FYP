// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Workspace list: create, open or delete a workspace.
// WHY: Each workspace is a separate tenant with its own data.
// WORKS WITH: GET/POST/DELETE /api/projects.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { ArrowRight, FolderKanban, Loader2, Plus, Settings, Trash2, X } from 'lucide-react';
import { apiFetch, apiJson, errorMessage } from '@/lib/http';
import { emitStateChange } from '@/lib/stages';
import { useToast } from '@/components/ui';

interface Project {
  id: string;
  name: string;
  context: string;
  created_at: string;
  runs_count: number;
  last_run_status: string;
  latest_run_id: string | null;
  integrations: { jira: boolean; notion: boolean; slack: boolean };
}

const RUN_STATUS_LABEL: Record<string, string> = {
  running: 'Processing',
  resuming: 'Publishing',
  awaiting_review: 'Needs your review',
  completed: 'Finished',
  error: 'Failed',
};

export default function ProjectsPage() {
  const router = useRouter();
  const toast = useToast();
  const [projects, setProjects] = useState<Project[]>([]);
  const [user, setUser] = useState<{ username?: string; email?: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);

  const load = useCallback(async () => {
    try {
      const list: any[] = await apiJson('/api/backend/api/projects');
      // Enrich each workspace with real server data (run history + which tools are connected)
      const enriched: Project[] = await Promise.all(
        list.map(async (p) => {
          const [runs, ints] = await Promise.all([
            apiJson(`/api/backend/api/projects/${p.id}/runs`).catch(() => ({ runs: [] })),
            apiJson(`/api/backend/api/projects/${p.id}/integrations`).catch(() => ({})),
          ]);
          const latest = runs.runs?.[0];
          return {
            id: p.id,
            name: p.name,
            context: p.context || '',
            created_at: String(p.created_at || '').split(/[T ]/)[0],
            runs_count: runs.runs?.length || 0,
            last_run_status: latest?.status || '',
            latest_run_id: latest?.run_id || null,
            integrations: { jira: !!ints.jira, notion: !!ints.notion, slack: !!ints.slack },
          };
        })
      );
      setProjects(enriched);
      setError('');
      localStorage.setItem('agentopm_projects', JSON.stringify(enriched));
    } catch (e) {
      setError(errorMessage(e, 'Could not load your workspaces.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    try { setUser(JSON.parse(localStorage.getItem('agentopm_user') || 'null')); } catch { /* ignore */ }
    load();
  }, [load]);

  const select = (proj: Project, destination = '/') => {
    localStorage.setItem('agentopm_active_project', JSON.stringify(proj));
    // Each workspace remembers its own latest run; switching never shows another workspace's run.
    const runId = localStorage.getItem(`agentopm_run_${proj.id}`) || proj.latest_run_id;
    if (runId) {
      localStorage.setItem(`agentopm_run_${proj.id}`, runId);
      localStorage.setItem('agentopm_active_run_id', runId);
    } else {
      localStorage.removeItem('agentopm_active_run_id');
    }
    emitStateChange();
    router.push(destination);
  };

  const activeId = (() => {
    try { return JSON.parse(localStorage.getItem('agentopm_active_project') || 'null')?.id; } catch { return null; }
  })();

  const handleDeleted = (id: string) => {
    setProjects((p) => p.filter((x) => x.id !== id));
    localStorage.removeItem(`agentopm_run_${id}`);
    if (activeId === id) {
      localStorage.removeItem('agentopm_active_project');
      localStorage.removeItem('agentopm_active_run_id');
      emitStateChange();
    }
    setDeleteTarget(null);
    toast('success', 'Workspace deleted.');
  };

  return (
    <div className="space-y-6">
      <header className="card p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <p className="text-sm text-slate-300">Signed in as <strong className="text-white">{user?.username || 'you'}</strong>{user?.email ? ` (${user.email})` : ''}</p>
          <h1 className="text-2xl font-bold text-white tracking-tight mt-1">Your workspaces</h1>
          <p className="text-sm text-slate-300 mt-1 max-w-2xl">
            One workspace per product. Each keeps its own feedback runs, past decisions and Jira / Notion / Slack connections, completely separate from the others.
          </p>
        </div>
        <button type="button" className="btn btn-primary shrink-0" onClick={() => setCreateOpen(true)}>
          <Plus className="w-4 h-4" aria-hidden /> New workspace
        </button>
      </header>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100 flex flex-wrap items-center gap-3">
          <span className="flex-1">{error}</span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setLoading(true); load(); }}>Try again</button>
        </div>
      )}

      {loading ? (
        <div className="card p-12 text-center text-slate-300" role="status"><Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-accent" aria-hidden /> Loading workspaces…</div>
      ) : (
        <ul className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {projects.map((p) => (
            <li key={p.id} className={`card p-5 flex flex-col justify-between gap-4 border-2 ${p.id === activeId ? 'border-accent/60' : 'border-border'}`}>
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-lg font-bold text-white break-words">{p.name}</h2>
                  {p.id === activeId && <span className="px-2 py-0.5 rounded bg-accent/20 text-indigo-200 text-xs font-semibold shrink-0">Active</span>}
                </div>
                {p.context && <p className="text-sm text-slate-300 line-clamp-2">{p.context}</p>}
                <dl className="grid grid-cols-2 gap-2 text-sm pt-1">
                  <div><dt className="text-slate-400">Runs</dt><dd className="text-white font-semibold">{p.runs_count}</dd></div>
                  <div><dt className="text-slate-400">Latest run</dt><dd className="text-white font-semibold">{RUN_STATUS_LABEL[p.last_run_status] || '—'}</dd></div>
                </dl>
                <div className="flex flex-wrap gap-1.5 pt-1" aria-label="Connected tools">
                  {(['jira', 'notion', 'slack'] as const).map((k) => (
                    <span key={k} className={`px-2 py-0.5 rounded border text-xs font-semibold ${p.integrations[k] ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200' : 'bg-slate-900 border-border text-slate-400'}`}>
                      {k[0].toUpperCase() + k.slice(1)}: {p.integrations[k] ? 'connected' : 'not connected'}
                    </span>
                  ))}
                </div>
              </div>
              <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
                <button type="button" onClick={() => select(p)} className="btn btn-primary btn-sm flex-1">Open <ArrowRight className="w-4 h-4" aria-hidden /></button>
                <button type="button" onClick={() => select(p, `/projects/${p.id}/settings`)} className="btn btn-ghost btn-sm" aria-label={`Connections for ${p.name}`}>
                  <Settings className="w-4 h-4" aria-hidden /> Connections
                </button>
                <button type="button" onClick={() => setDeleteTarget(p)} className="btn btn-ghost btn-sm text-rose-300" aria-label={`Delete ${p.name}`}>
                  <Trash2 className="w-4 h-4" aria-hidden />
                </button>
              </div>
            </li>
          ))}
          {projects.length === 0 && !error && (
            <li className="card p-10 text-center space-y-3 md:col-span-2 xl:col-span-3">
              <FolderKanban className="w-10 h-10 text-slate-500 mx-auto" aria-hidden />
              <h2 className="text-lg font-bold text-white">Create your first workspace</h2>
              <p className="text-sm text-slate-300">A workspace is one product whose customer feedback you want to analyse.</p>
              <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}><Plus className="w-4 h-4" aria-hidden /> New workspace</button>
            </li>
          )}
        </ul>
      )}

      {createOpen && (
        <CreateDialog
          onClose={() => setCreateOpen(false)}
          onCreated={(proj) => {
            setCreateOpen(false);
            toast('success', `“${proj.name}” created. Connect Jira / Notion / Slack when you're ready.`);
            load();
          }}
        />
      )}
      {deleteTarget && <DeleteDialog project={deleteTarget} onClose={() => setDeleteTarget(null)} onDeleted={handleDeleted} />}
    </div>
  );
}

/** Small accessible modal shell: focus in, Escape closes, Tab trapped, focus restored. */
function Modal({ title, onClose, busy, children }: { title: string; onClose: () => void; busy?: boolean; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const prev = useRef<HTMLElement | null>(null);
  useEffect(() => {
    prev.current = document.activeElement as HTMLElement | null;
    (ref.current?.querySelector<HTMLElement>('input, textarea') ?? ref.current?.querySelector<HTMLElement>('button'))?.focus();
    return () => prev.current?.focus?.();
  }, []);
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && !busy) onClose();
    if (e.key !== 'Tab') return;
    const f = Array.from(ref.current?.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), textarea:not([disabled])') || []);
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  };
  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onMouseDown={(e) => { if (e.target === e.currentTarget && !busy) onClose(); }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} onKeyDown={onKeyDown} className="card w-full max-w-md p-6 space-y-4 shadow-2xl max-h-[92vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-lg font-bold text-white">{title}</h2>
          <button type="button" onClick={onClose} disabled={busy} className="p-1.5 rounded text-slate-300 hover:bg-slate-800" aria-label="Close"><X className="w-5 h-5" aria-hidden /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

function CreateDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (p: any) => void }) {
  const [name, setName] = useState('');
  const [context, setContext] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      // No local fallback: a workspace that the server doesn't know about would break every later request.
      const proj = await apiJson('/api/backend/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim(), context: context.trim() }),
      });
      onCreated(proj);
    } catch (err) {
      setError(errorMessage(err, 'Could not create the workspace.'));
      setBusy(false);
    }
  };

  return (
    <Modal title="New workspace" onClose={onClose} busy={busy}>
      <form onSubmit={submit} className="space-y-4">
        {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-sm text-rose-100">{error}</div>}
        <div>
          <label htmlFor="ws-name" className="label">Product name</label>
          <input id="ws-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} placeholder="e.g. Acme Mobile App" />
        </div>
        <div>
          <label htmlFor="ws-ctx" className="label">What does the product do? <span className="text-slate-400 font-normal">(optional)</span></label>
          <textarea id="ws-ctx" className="input min-h-[96px]" value={context} onChange={(e) => setContext(e.target.value)} maxLength={4000} aria-describedby="ws-ctx-hint" />
          <p id="ws-ctx-hint" className="hint">A sentence or two. It helps the AI judge which problems matter for your business.</p>
        </div>
        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-1">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={busy || !name.trim()}>
            {busy ? <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Creating…</> : 'Create workspace'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function DeleteDialog({ project, onClose, onDeleted }: { project: Project; onClose: () => void; onDeleted: (id: string) => void }) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch(`/api/backend/api/projects/${project.id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error();
      onDeleted(project.id);
    } catch {
      setError('The workspace could not be deleted. Nothing was removed.');
      setBusy(false);
    }
  };

  return (
    <Modal title={`Delete “${project.name}”?`} onClose={onClose} busy={busy}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-slate-200 leading-relaxed">
          This permanently deletes <strong>all {project.runs_count} run(s)</strong>, PRDs, tickets, past decisions and saved Jira / Notion / Slack connections of this workspace.
          Items already published to those tools are <strong>not</strong> removed there. This cannot be undone.
        </p>
        {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-sm text-rose-100">{error}</div>}
        <div>
          <label htmlFor="del-confirm" className="label">Type <strong className="text-white">{project.name}</strong> to confirm</label>
          <input id="del-confirm" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
        </div>
        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>Keep workspace</button>
          <button type="submit" className="btn btn-danger" disabled={busy || typed !== project.name}>
            {busy ? <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Deleting…</> : 'Delete forever'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
