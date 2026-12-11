// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: The main dashboard: the ranked backlog of themes with RICE scores, usage labels and the
//       AHP tuner.
// WHY: This is what the PM looks at first.
// WORKS WITH: Calls /pipeline/status and /pipeline/ahp via lib/http.ts; uses AHPPreferenceModal
//             and RunProgress.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { subscribeRunStatus } from '@/lib/runStatusPoller';
import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowRight,
  FileCheck2,
  Filter,
  FolderKanban,
  Layers,
  Loader2,
  Play,
  Scale,
  ShieldAlert,
  TrendingUp,
  Upload,
  Users,
} from 'lucide-react';
import { apiFetch } from '@/lib/http';
import AHPPreferenceModal from '@/components/AHPPreferenceModal';
import RunProgress from '@/components/RunProgress';
import InfoTip from '@/components/InfoTip';
import { GLOSSARY } from '@/lib/glossary';
import FeedbackExplorer, { FeedbackRow } from '@/components/FeedbackExplorer';
import { usageLabel } from '@/lib/format';

interface ClusterData {
  rank: number;
  id?: number;
  cluster_id?: number;
  theme: string;
  priority_score: number;
  mention_count: number | null;
  usage_label: string;
  business_impact: string;
  keywords: string[];
  reach_score?: number;
  impact_score?: number;
  confidence_score?: number;
  effort_score?: number;
  base_rice_score?: number;
  ahp_priority_score?: number;
  estimated?: boolean;
  distinct_count?: number;
  coherence?: number;
  effort_source?: string;
  confidence_parts?: Record<string, number>;
  matched_feature?: string | null;
  usage_error_rate?: number | null;
}

type FilterKey = 'ALL' | 'NOW' | 'GROWTH' | 'LATER';

const FILTERS: { key: FilterKey; label: string }[] = [
  { key: 'ALL', label: 'All themes' },
  { key: 'NOW', label: 'Fix now' },
  { key: 'GROWTH', label: 'Growth' },
  { key: 'LATER', label: 'Lower priority' },
];

const IMPACT_LABEL: Record<string, string> = {
  CORE_WORKFLOW: 'Blocks core workflow',
  GROWTH: 'Affects growth',
  NICE_TO_HAVE: 'Nice to have',
};

const bucket = (c: ClusterData): FilterKey =>
  c.priority_score >= 6 || c.business_impact === 'CORE_WORKFLOW' ? 'NOW' : c.business_impact === 'GROWTH' || c.priority_score >= 4 ? 'GROWTH' : 'LATER';

/** A score chip that shows "—" instead of an invented number when the value is unknown. */
function Chip({ label, value, tone, tip, note }: { label: string; value?: number | string | null; tone: string; tip: string; note?: string }) {
  const g = GLOSSARY[tip];
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded bg-slate-950 border text-xs ${tone}`}>
      <span className="text-slate-400 mr-1">{label}</span> {value === undefined || value === null ? '—' : value}
      {note && <span className="ml-1 text-slate-400">({note})</span>}
      <InfoTip title={g.title}>{g.body}</InfoTip>
    </span>
  );
}

export default function BacklogPage() {
  const router = useRouter();
  const [filter, setFilter] = useState<FilterKey>('ALL');
  const [activeProject, setActiveProject] = useState<{ name?: string; id?: string } | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [run, setRun] = useState<any>(null);
  const [loadError, setLoadError] = useState('');
  const [isAHPModalOpen, setIsAHPModalOpen] = useState(false);
  const [showOther, setShowOther] = useState(false);
  const [other, setOther] = useState<{ rows: FeedbackRow[]; total: number; loading: boolean; error: string }>({ rows: [], total: 0, loading: false, error: '' });

  const toggleOther = async () => {
    const next = !showOther;
    setShowOther(next);
    if (next && runId && other.rows.length === 0) {
      setOther((o) => ({ ...o, loading: true }));
      try {
        const r = await apiFetch(`/api/backend/api/runs/${runId}/feedback?unassigned=true&limit=500`);
        const d = await r.json();
        setOther({ rows: d.items || [], total: d.total || 0, loading: false, error: '' });
      } catch {
        setOther((o) => ({ ...o, loading: false, error: 'Could not load these feedback items.' }));
      }
    }
  };

  // (Re)read which workspace/run is active — also when another component starts a run.
  const syncActive = useCallback(() => {
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (!proj?.id) {
        router.push('/projects');
        return;
      }
      setActiveProject(proj);
      setRunId(localStorage.getItem(`agentopm_run_${proj.id}`));
    } catch {
      router.push('/projects');
    }
  }, [router]);

  useEffect(() => {
    syncActive();
    window.addEventListener('agentopm:state', syncActive);
    return () => window.removeEventListener('agentopm:state', syncActive);
  }, [syncActive]);

  // Poll the server while the run is being processed. Everything shown comes from the server.
  useEffect(() => {
    if (!runId) {
      setRun(null);
      return;
    }
    let alive = true;
    // shared poller (lib/runStatusPoller): the Header and this page no longer poll separately
    const unsubscribe = subscribeRunStatus(runId, (data, error) => {
      if (!alive) return;
      if (error === 'not_found') {
        if (activeProject?.id) localStorage.removeItem(`agentopm_run_${activeProject.id}`);
        localStorage.removeItem('agentopm_active_run_id');
        setRunId(null);
        setRun(null);
        return;
      }
      if (error === 'network') {
        setLoadError('Lost contact with the server. Retrying…');
        return;
      }
      setRun(data as any);
      setLoadError('');
    });
    return () => { alive = false; unsubscribe(); };
  }, [runId, activeProject?.id]);

  const openNewRun = () => window.dispatchEvent(new Event('agentopm:new-run'));

  // ---- states ------------------------------------------------------------------------------
  if (!runId) {
    return (
      <div className="space-y-6">
        <PageHeader name={activeProject?.name} />
        <div className="card p-10 text-center space-y-4">
          <div className="w-16 h-16 rounded-2xl bg-accent/10 border border-accent/30 text-accent flex items-center justify-center mx-auto" aria-hidden>
            <Upload className="w-8 h-8" />
          </div>
          <h2 className="text-xl font-bold text-white">Start with some customer feedback</h2>
          <p className="text-sm text-slate-300 max-w-md mx-auto leading-relaxed">
            Upload a CSV of reviews or support tickets (optionally usage data and an architecture document). The AI groups the feedback into themes,
            ranks them, and drafts PRDs and Jira stories for you to review.
          </p>
          <p className="text-sm text-slate-400">Tip: 15 or more feedback items give the clearest themes.</p>
          <button type="button" onClick={openNewRun} className="btn btn-primary"><Play className="w-4 h-4 fill-white" aria-hidden /> New feedback run</button>
        </div>
      </div>
    );
  }

  if (!run) {
    return (
      <div className="card p-12 text-center text-slate-300" role="status">
        <Loader2 className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" aria-hidden /> {loadError || 'Loading your run…'}
      </div>
    );
  }

  if (run.status === 'running' || run.status === 'resuming') {
    return (
      <div className="space-y-6">
        <PageHeader name={activeProject?.name} title="Working on your feedback…" />
        <RunProgress stage={run.stage} status={run.status} message={run.stage_message} />
        <p className="text-sm text-slate-400">This usually takes a few minutes. You can leave this page — the run continues on the server.</p>
      </div>
    );
  }

  if (run.status === 'error') {
    return (
      <div className="space-y-6">
        <PageHeader name={activeProject?.name} title="This run stopped" />
        <RunProgress stage={run.stage} status="error" />
        <div role="alert" className="card border-rose-500/40 p-6 space-y-3">
          <div className="flex items-center gap-2 text-rose-200 font-semibold"><AlertCircle className="w-5 h-5" aria-hidden /> What happened</div>
          <p className="text-sm text-slate-200">{run.error || 'The pipeline failed. Nothing was published.'}</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              if (activeProject?.id) localStorage.removeItem(`agentopm_run_${activeProject.id}`);
              localStorage.removeItem('agentopm_active_run_id');
              setRunId(null);
              setRun(null);
            }}
          >
            Dismiss and start a new run
          </button>
        </div>
      </div>
    );
  }

  const output = run.output_result;
  if (run.status === 'completed' && output?.status === 'no_actionable_themes') {
    return (
      <div className="space-y-6">
        <PageHeader name={activeProject?.name} />
        <div className="card p-10 text-center space-y-3">
          <AlertCircle className="w-9 h-9 text-amber-400 mx-auto" aria-hidden />
          <h2 className="text-xl font-bold text-white">No themes were strong enough to draft</h2>
          <p className="text-sm text-slate-300 max-w-lg mx-auto">{output.reason}</p>
          {run.total_feedback_items > 0 && <p className="text-sm text-slate-400">The run analysed {run.total_feedback_items} feedback item(s).</p>}
          <button type="button" onClick={openNewRun} className="btn btn-primary">Try again with more feedback</button>
        </div>
      </div>
    );
  }

  const clusters: ClusterData[] = run.ranked_backlog || [];
  const prdIds = new Set<number>((run.prds || []).map((p: any) => p.cluster_id));
  const visible = clusters.filter((c) => filter === 'ALL' || bucket(c) === filter);
  const totalFeedback = run.total_feedback_items || 0;
  const awaiting = run.status === 'awaiting_review';

  return (
    <div className="space-y-6">
      <PageHeader name={activeProject?.name} title="Ranked backlog">
        <button type="button" onClick={() => setIsAHPModalOpen(true)} className="btn btn-ghost">
          <Scale className="w-4 h-4 text-indigo-300" aria-hidden /> Adjust what matters most
        </button>
        <Link href="/review" className="btn btn-primary">
          {awaiting ? 'Review & approve' : 'View review'} <ArrowRight className="w-4 h-4" aria-hidden />
        </Link>
      </PageHeader>

      {awaiting && (
        <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-sm text-amber-100 flex flex-wrap items-center gap-3">
          <ShieldAlert className="w-5 h-5 text-amber-400" aria-hidden />
          <span className="flex-1"><strong>Waiting for you.</strong> The AI has drafted its proposals; nothing is published until you approve them.</span>
          <Link href="/review" className="btn btn-sm btn-primary">Start review</Link>
        </div>
      )}

      {run.warnings?.length > 0 && (
        <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-950/20 p-4 text-sm text-amber-100">
          <strong>Notes about your data:</strong>
          <ul className="list-disc pl-5 mt-1">{run.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
        </div>
      )}

      <section aria-label="Summary" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat icon={<Layers className="w-4 h-4 text-accent-light" aria-hidden />} label="Feedback items analysed" value={String(totalFeedback)} note={run.noise_items ? `${run.noise_items} didn't fit any theme` : 'Your uploaded data'} />
        <Stat icon={<TrendingUp className="w-4 h-4 text-emerald-400" aria-hidden />} label="Themes found" value={String(clusters.length)} note="Groups of similar complaints" />
        <Stat icon={<Users className="w-4 h-4 text-rose-400" aria-hidden />} label="Biggest theme" value={clusters[0]?.mention_count != null ? `${clusters[0].mention_count} mentions` : '—'} note={clusters[0]?.theme || ''} />
        <Stat icon={<FileCheck2 className="w-4 h-4 text-amber-400" aria-hidden />} label="PRDs drafted" value={String(prdIds.size)} note={awaiting ? 'Ready for your review' : 'Saved in this workspace'} />
      </section>

      {run.noise_items > 0 && (
        <div className="card p-4 text-sm text-slate-200">
          <p>
            <strong>{run.noise_items}</strong> feedback item(s) did not fit any theme (too few similar complaints to form a group). They are not lost.
            <button type="button" onClick={toggleOther} aria-expanded={showOther} className="ml-2 text-indigo-300 underline hover:text-indigo-200">
              {showOther ? 'Hide them' : 'Read them'}
            </button>
          </p>
          {showOther && <div className="mt-3"><FeedbackExplorer rows={other.rows} total={other.total} loading={other.loading} error={other.error} /></div>}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter themes">
          <Filter className="w-4 h-4 text-slate-400" aria-hidden />
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              aria-pressed={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={`btn btn-sm ${filter === f.key ? 'btn-primary' : 'btn-ghost'}`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <span className="text-sm text-slate-300" aria-live="polite">Showing {visible.length} of {clusters.length}</span>
      </div>

      <ul className="space-y-3" aria-label="Themes ranked by priority">
        {visible.map((c, idx) => {
          const cid = c.cluster_id ?? c.id ?? idx;
          const b = bucket(c);
          return (
            <li key={cid} className="card p-5 hover:border-border-strong transition-colors">
              <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
                <div className="space-y-2 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-slate-950 border border-border text-xs font-bold text-slate-200">#{c.rank}</span>
                    <h2 className="text-lg font-bold text-white">{c.theme}</h2>
                    <span
                      className={`px-2 py-0.5 rounded border text-xs font-semibold ${
                        b === 'NOW' ? 'bg-rose-500/15 border-rose-500/40 text-rose-200' : b === 'GROWTH' ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200' : 'bg-slate-800 border-border text-slate-300'
                      }`}
                    >
                      {b === 'NOW' ? 'Fix now' : b === 'GROWTH' ? 'Growth' : 'Lower priority'}
                    </span>
                  </div>
                  <p className="text-sm text-slate-300">
                    {c.mention_count != null ? <><strong>{c.mention_count}</strong> mentions{c.distinct_count ? <> (<strong>{c.distinct_count}</strong> distinct)</> : null}<InfoTip title={GLOSSARY.mentions.title}>{GLOSSARY.mentions.body}<br /><br />{GLOSSARY.distinct.body}</InfoTip> · </> : null}
                    {IMPACT_LABEL[c.business_impact] || c.business_impact}
                    {usageLabel(c.usage_label) ? ` · ${usageLabel(c.usage_label)}` : ''}
                  </p>
                  {c.keywords?.length > 0 && (
                    <p className="text-sm text-slate-400 flex flex-wrap gap-1.5 items-center">
                      Keywords: {c.keywords.slice(0, 4).map((k) => <span key={k} className="px-1.5 py-0.5 rounded bg-slate-950 border border-border text-slate-300 text-xs">{k}</span>)}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2 pt-1" aria-label="Score breakdown">
                    <Chip label="Reach" value={c.reach_score != null ? +c.reach_score.toFixed(1) : null} tip="reach" tone="border-indigo-500/40 text-indigo-200" />
                    <Chip label="Impact" value={c.impact_score != null ? +c.impact_score.toFixed(1) : null} tip="impact" tone="border-emerald-500/40 text-emerald-200" />
                    <Chip label="Confidence" value={c.confidence_score != null ? `${Math.round(c.confidence_score * 100)}%` : null} tip="confidence" tone="border-sky-500/40 text-sky-200" />
                    <Chip label="Effort" value={c.effort_score != null ? +c.effort_score.toFixed(1) : null} tip="effort" tone="border-amber-500/40 text-amber-200" note={c.effort_source === 'story_points' ? 'from stories' : 'rough guess'} />
                  </div>
                </div>

                <div className="flex md:flex-col items-center md:items-end justify-between gap-3 shrink-0">
                  <div className="md:text-right">
                    <div className="text-xs text-slate-400">Priority<InfoTip title={GLOSSARY.priority.title}>{GLOSSARY.priority.body}</InfoTip></div>
                    <div className="text-2xl font-bold text-indigo-200">{c.priority_score.toFixed(1)}<span className="text-sm text-slate-400"> / 10</span></div>
                  </div>
                  {prdIds.has(cid) ? (
                    <Link href={`/prd/${cid}`} className="btn btn-ghost btn-sm"><FileCheck2 className="w-4 h-4 text-accent-light" aria-hidden /> View PRD</Link>
                  ) : (
                    <span className="text-xs text-slate-400 max-w-[11rem] md:text-right">No PRD drafted (below the cut-off or outside the top themes)</span>
                  )}
                </div>
              </div>
            </li>
          );
        })}
        {visible.length === 0 && <li className="card p-8 text-center text-sm text-slate-300">No themes match this filter.</li>}
      </ul>

      {isAHPModalOpen && (
        <AHPPreferenceModal
          isOpen={isAHPModalOpen}
          onClose={() => setIsAHPModalOpen(false)}
          runId={runId}
          onWeightsApplied={() => {
            apiFetch(`/api/backend/pipeline/status/${runId}`)
              .then((r) => (r.ok ? r.json() : null))
              .then((data) => data && setRun(data))
              .catch(() => {});
          }}
        />
      )}
    </div>
  );
}

function PageHeader({ name, title = 'Backlog', children }: { name?: string; title?: string; children?: React.ReactNode }) {
  return (
    <header className="card p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div>
        <div className="flex items-center gap-2 text-sm text-indigo-200 font-semibold mb-1">
          <FolderKanban className="w-4 h-4" aria-hidden /> {name || 'Workspace'}
        </div>
        <h1 className="text-2xl font-bold text-white tracking-tight">{title}</h1>
        <p className="text-sm text-slate-300 mt-1 max-w-2xl">Customer feedback grouped into themes and ranked by how much they matter.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

function Stat({ icon, label, value, note }: { icon: React.ReactNode; label: string; value: string; note: string }) {
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between text-sm text-slate-300">{label}{icon}</div>
      <div className="text-2xl font-bold text-white mt-2">{value}</div>
      <p className="text-xs text-slate-400 mt-1 truncate" title={note}>{note}</p>
    </div>
  );
}
