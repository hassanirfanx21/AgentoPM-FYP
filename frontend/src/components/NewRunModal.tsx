// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Pop-up to upload feedback, usage and architecture files and start a run.
// WHY: The starting point of every analysis.
// WORKS WITH: POST /pipeline/run.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import { CheckCircle2, FileText, Loader2, Plus, Trash2, Upload, X } from 'lucide-react';
import { apiFetch, errorMessage, toApiError } from '@/lib/http';
import { emitStateChange } from '@/lib/stages';

interface Props {
  onClose: () => void;
}

// Must match what the server accepts (it re-checks; this only gives instant feedback).
const ALLOWED_EXT = ['.csv', '.txt', '.md', '.docx', '.pdf', '.xlsx', '.xls'];
const MAX_FILES = 10;
const MAX_MB = 25;

export default function NewRunModal({ onClose }: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isDone, setIsDone] = useState(false);
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(false);
  const [focus, setFocus] = useState('balanced');
  const inputRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  const proj = (() => {
    try { return JSON.parse(localStorage.getItem('agentopm_active_project') || 'null'); } catch { return null; }
  })();

  // Accessible dialog behaviour: focus in, Escape closes, Tab stays inside, focus restored.
  useEffect(() => {
    returnFocus.current = document.activeElement as HTMLElement | null;
    dialogRef.current?.querySelector<HTMLElement>('button, input, [href]')?.focus();
    return () => returnFocus.current?.focus?.();
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && !isLoading) onClose();
    if (e.key !== 'Tab') return;
    const focusable = Array.from(
      dialogRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), a[href]') || []
    ).filter((el) => el.offsetParent !== null);
    if (focusable.length === 0) return;
    const first = focusable[0], last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };

  const addFiles = (incoming: FileList | File[] | null) => {
    if (!incoming) return;
    const problems: string[] = [];
    const accepted: File[] = [];
    Array.from(incoming).forEach((f) => {
      const ext = '.' + (f.name.split('.').pop() || '').toLowerCase();
      if (!ALLOWED_EXT.includes(ext)) problems.push(`“${f.name}” is not a supported type.`);
      else if (f.size > MAX_MB * 1024 * 1024) problems.push(`“${f.name}” is larger than ${MAX_MB} MB.`);
      else accepted.push(f);
    });
    setFiles((prev) => {
      const names = new Set(prev.map((f) => f.name));
      const merged = [...prev, ...accepted.filter((f) => !names.has(f.name))];
      if (merged.length > MAX_FILES) problems.push(`You can upload at most ${MAX_FILES} files.`);
      return merged.slice(0, MAX_FILES);
    });
    setError(problems.length ? problems.join(' ') + ` Supported: ${ALLOWED_EXT.join(', ')}.` : '');
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!proj?.id) {
      setError('Select a workspace first (Workspaces page).');
      return;
    }
    if (files.length === 0) {
      setError('Add at least one file.');
      return;
    }
    setIsLoading(true);
    setError('');

    const formData = new FormData();
    files.forEach((f) => formData.append('files', f));
    formData.append('project_name', proj.name || 'My Project');
    formData.append('project_context', proj.context || '');
    formData.append('project_id', proj.id);
    formData.append('priority_focus', focus);

    try {
      const res = await apiFetch('/api/backend/pipeline/run', { method: 'POST', body: formData });
      if (!res.ok) throw await toApiError(res, 'The run could not be started.');
      const data = await res.json();

      localStorage.setItem(`agentopm_run_${proj.id}`, data.run_id);
      localStorage.setItem('agentopm_active_run_id', data.run_id);
      emitStateChange(); // the Backlog + header pick up the new run without a page reload

      setIsDone(true);
      setTimeout(onClose, 900);
    } catch (err) {
      setError(errorMessage(err, 'The run could not be started.'));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4"
      onMouseDown={(e) => { if (e.target === e.currentTarget && !isLoading) onClose(); }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-run-title"
        onKeyDown={onKeyDown}
        className="card w-full max-w-lg shadow-2xl overflow-hidden max-h-[92vh] overflow-y-auto"
      >
        <div className="p-5 border-b border-border flex items-start justify-between gap-3">
          <div>
            <h2 id="new-run-title" className="text-lg font-bold text-white">New feedback run</h2>
            <p className="text-sm text-slate-300">
              {proj?.name ? <>Workspace: <strong className="text-indigo-200">{proj.name}</strong></> : 'No workspace selected'}
            </p>
          </div>
          <button type="button" onClick={onClose} disabled={isLoading} className="p-2 rounded-lg text-slate-300 hover:bg-slate-800" aria-label="Close">
            <X className="w-5 h-5" aria-hidden />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-sm text-rose-100">{error}</div>
          )}

          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="label !mb-0" id="upload-label">Customer feedback files</span>
              <button type="button" onClick={() => inputRef.current?.click()} className="text-sm text-indigo-300 hover:text-indigo-200 inline-flex items-center gap-1 min-h-[32px]">
                <Plus className="w-4 h-4" aria-hidden /> Add files
              </button>
            </div>

            <input
              ref={inputRef}
              type="file"
              multiple
              accept={ALLOWED_EXT.join(',')}
              onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }}
              className="sr-only"
              id="file-upload"
              aria-labelledby="upload-label"
              tabIndex={-1}
            />

            <div
              onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              className={`border-2 border-dashed rounded-xl p-5 transition-colors ${
                dragging ? 'border-accent bg-accent/10' : files.length ? 'border-accent/40 bg-accent/5' : 'border-border-strong bg-slate-950/40'
              }`}
            >
              {files.length === 0 ? (
                <button type="button" onClick={() => inputRef.current?.click()} className="w-full flex flex-col items-center gap-2 py-2">
                  <Upload className="w-7 h-7 text-accent-light" aria-hidden />
                  <span className="text-sm text-slate-100 font-semibold">Click to choose files, or drag them here</span>
                  <span className="text-xs text-slate-400">CSV, Excel, Word, PDF or text · up to {MAX_FILES} files · {MAX_MB} MB each</span>
                </button>
              ) : (
                <ul className="space-y-2">
                  {files.map((f, i) => (
                    <li key={f.name} className="flex items-center justify-between gap-2 bg-slate-950 border border-border rounded-lg px-3 py-2">
                      <span className="flex items-center gap-2 min-w-0">
                        <FileText className="w-4 h-4 text-accent-light shrink-0" aria-hidden />
                        <span className="text-sm text-slate-100 truncate">{f.name}</span>
                        <span className="text-xs text-slate-400 shrink-0">{(f.size / 1024).toFixed(1)} KB</span>
                      </span>
                      <button type="button" onClick={() => setFiles((p) => p.filter((_, idx) => idx !== i))} className="p-1.5 rounded text-slate-300 hover:text-rose-300 hover:bg-slate-800" aria-label={`Remove ${f.name}`}>
                        <Trash2 className="w-4 h-4" aria-hidden />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <dl className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
              {[
                { t: 'Feedback', d: 'CSV with a text/comment column — reviews, tickets, survey answers' },
                { t: 'Usage data', d: 'Optional CSV with feature name + event count' },
                { t: 'Architecture doc', d: 'Optional Word/PDF. Enables story-point estimates' },
              ].map((x) => (
                <div key={x.t} className="bg-slate-950 border border-border rounded-lg p-2.5">
                  <dt className="font-semibold text-indigo-200 mb-0.5">{x.t}</dt>
                  <dd className="text-slate-400 leading-snug">{x.d}</dd>
                </div>
              ))}
            </dl>
            <p className="hint">Personal details such as emails, phone numbers and card numbers are masked before anything is sent to the AI.</p>
          </div>

          <fieldset>
            <legend className="label">What matters most when ranking the themes?</legend>
            <div className="grid sm:grid-cols-2 gap-2">
              {[
                { v: 'balanced', t: 'Balanced', d: 'A sensible mix (recommended)' },
                { v: 'impact', t: 'Severity', d: 'Problems that hurt the most' },
                { v: 'reach', t: 'Volume', d: 'Problems many customers mention' },
                { v: 'quick_wins', t: 'Quick wins', d: 'Cheaper fixes rank higher' },
              ].map((o) => (
                <label key={o.v} className={`flex items-start gap-2 rounded-lg border p-2.5 cursor-pointer ${focus === o.v ? 'border-accent bg-accent/10' : 'border-border bg-slate-950'}`}>
                  <input type="radio" name="focus" value={o.v} checked={focus === o.v} onChange={() => setFocus(o.v)} className="mt-1" />
                  <span><span className="block text-sm font-semibold text-white">{o.t}</span><span className="block text-xs text-slate-400">{o.d}</span></span>
                </label>
              ))}
            </div>
            <p className="hint">You can fine-tune this later with “Adjust what matters most” on the Backlog.</p>
          </fieldset>

          <div className="pt-3 flex flex-col-reverse sm:flex-row sm:justify-end gap-2 border-t border-border">
            <button type="button" onClick={onClose} disabled={isLoading} className="btn btn-ghost">Cancel</button>
            <button type="submit" disabled={isLoading || isDone || files.length === 0} className="btn btn-primary">
              {isLoading ? (
                <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Uploading…</>
              ) : isDone ? (
                <><CheckCircle2 className="w-4 h-4 text-emerald-300" aria-hidden /> Started</>
              ) : (
                <>Start analysis ({files.length} file{files.length !== 1 ? 's' : ''})</>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
