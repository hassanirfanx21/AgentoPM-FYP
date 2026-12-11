// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Searchable list of the feedback rows behind a theme.
// WHY: Lets the PM read the real customer text.
// WORKS WITH: /api/runs/{id}/feedback.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useEffect, useMemo, useState } from 'react';
import { Loader2, Search } from 'lucide-react';
import { apiJson, errorMessage } from '@/lib/http';

export interface FeedbackRow {
  id: number;
  cluster_id: number | null;
  text: string;
  sentiment: number | null;
  source: string | null;
}

/** Loads the original feedback rows of one theme as an id -> row map (for citations). */
export function useThemeFeedback(runId: string | null, clusterId: number | null) {
  const [rows, setRows] = useState<FeedbackRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!runId || clusterId === null || Number.isNaN(clusterId)) return;
    let alive = true;
    setLoading(true);
    apiJson(`/api/backend/api/runs/${runId}/feedback?cluster_id=${clusterId}&limit=1000`)
      .then((d) => { if (alive) { setRows(d.items || []); setTotal(d.total || 0); setError(''); } })
      .catch((e) => alive && setError(errorMessage(e, 'Could not load the original feedback.')))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [runId, clusterId]);

  const byId = useMemo(() => {
    const m: Record<number, FeedbackRow> = {};
    rows.forEach((r) => (m[r.id] = r));
    return m;
  }, [rows]);

  return { rows, byId, total, loading, error };
}

/** Citation chips (F12, F31 ...) that expand to the exact customer words. */
export function Citations({ ids, byId, label = 'Based on' }: { ids?: number[]; byId: Record<number, FeedbackRow>; label?: string }) {
  if (!ids || ids.length === 0) return null;
  return (
    <details className="group text-sm">
      <summary className="cursor-pointer text-indigo-300 hover:text-indigo-200 select-none min-h-[28px] inline-flex items-center gap-1">
        {label} {ids.length} customer feedback item{ids.length === 1 ? '' : 's'}
        <span className="text-slate-400">({ids.slice(0, 4).map((i) => `F${i}`).join(', ')}{ids.length > 4 ? '…' : ''})</span>
      </summary>
      <ul className="mt-2 space-y-1.5">
        {ids.map((i) => (
          <li key={i} className="bg-slate-950 border border-border rounded-lg p-2.5 text-slate-300">
            <span className="font-mono text-xs text-indigo-300 mr-2">F{i}</span>
            {byId[i] ? <span className="italic">“{byId[i].text}”</span> : <span className="text-slate-500">(row not available)</span>}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Searchable list of every original feedback row behind a theme. */
export default function FeedbackExplorer({ rows, total, loading, error, highlight = [] }: {
  rows: FeedbackRow[]; total: number; loading: boolean; error: string; highlight?: number[];
}) {
  const [q, setQ] = useState('');
  const hl = new Set(highlight);
  const shown = rows.filter((r) => !q || r.text.toLowerCase().includes(q.toLowerCase()) || `f${r.id}` === q.toLowerCase());

  if (loading) return <div className="text-slate-300 flex items-center gap-2" role="status"><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Loading feedback…</div>;
  if (error) return <div role="alert" className="text-rose-200 text-sm">{error}</div>;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-300">
          All <strong>{total}</strong> feedback item{total === 1 ? '' : 's'} grouped into this theme (personal details masked). Items marked ★ are quoted in the PRD or cited by a story.
        </p>
        <label className="relative">
          <span className="sr-only">Search feedback</span>
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-3" aria-hidden />
          <input className="input pl-8 !min-h-[38px] w-56" placeholder="Search or type F12" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
      </div>
      <ul className="space-y-2 max-h-[28rem] overflow-y-auto pr-1">
        {shown.map((r) => (
          <li key={r.id} className={`rounded-lg border p-3 text-sm ${hl.has(r.id) ? 'border-indigo-400/60 bg-indigo-950/20' : 'border-border bg-slate-950'}`}>
            <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
              <span className="font-mono text-indigo-300">F{r.id}</span>
              {hl.has(r.id) && <span className="text-amber-300" title="Quoted or cited">★</span>}
              {r.source && <span>{r.source}</span>}
              {r.sentiment !== null && <span title="How negative the wording is (sentiment model)">frustration {Math.round(r.sentiment * 100)}%</span>}
            </div>
            <p className="text-slate-100">“{r.text}”</p>
          </li>
        ))}
        {shown.length === 0 && <li className="text-sm text-slate-400">No feedback matches “{q}”.</li>}
      </ul>
    </div>
  );
}
