// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: The human review screen: approve, reject or defer each theme (nothing is pre-selected)
//       and confirm.
// WHY: This is the Stage 4 gate from the user's side.
// WORKS WITH: POST /pipeline/review/{run_id}.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  FileCheck2,
  FolderKanban,
  Loader2,
  Send,
  Settings,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { apiFetch, apiJson, errorMessage } from '@/lib/http';
import { useConfirm, useToast } from '@/components/ui';
import RunProgress from '@/components/RunProgress';
import FeedbackExplorer, { useThemeFeedback } from '@/components/FeedbackExplorer';
import { usageLabel } from '@/lib/format';
import InfoTip from '@/components/InfoTip';
import { GLOSSARY } from '@/lib/glossary';

type Decision = 'APPROVED' | 'REJECTED' | 'DEFERRED';

interface Row {
  id: number; // cluster id (what the server knows the cluster by)
  rank: number;
  theme: string;
  priority_score: number;
  mention_count: number | null;
  distinct: number | null;
  confidence: number | null;
  coherence: number | null;
  usage_label: string;
  problem: string;
  quotes: string[];
  stories: number;
  whyBuild: boolean;
  placeholder: boolean;
  seenBefore: boolean;
}

const DECISION_META: Record<Decision, { label: string; icon: typeof CheckCircle2; on: string; card: string }> = {
  APPROVED: { label: 'Approve', icon: CheckCircle2, on: 'bg-emerald-600 text-white border-emerald-400', card: 'border-emerald-500/50' },
  DEFERRED: { label: 'Decide later', icon: Clock, on: 'bg-amber-600 text-white border-amber-400', card: 'border-amber-500/50' },
  REJECTED: { label: 'Reject', icon: XCircle, on: 'bg-rose-600 text-white border-rose-400', card: 'border-rose-500/50' },
};

export default function ReviewPage() {
  const toast = useToast();
  const confirm = useConfirm();

  const [runId, setRunId] = useState<string | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [run, setRun] = useState<any>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [decisions, setDecisions] = useState<Record<number, Decision>>({});
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [integrations, setIntegrations] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // ---- load -------------------------------------------------------------------------------
  const buildRows = useCallback((status: any): Row[] => {
    const backlog: any[] = status.ranked_backlog || [];
    const byId: Record<number, any> = {};
    backlog.forEach((b) => (byId[b.cluster_id ?? b.id] = b));
    const wb = new Set((status.whybuild_docs || []).map((w: any) => w.cluster_id));
    const storyCount: Record<number, number> = {};
    (status.tickets || []).forEach((t: any) => (storyCount[t.cluster_id] = (t.stories || []).length));

    const prds: any[] = status.prds || [];
    const ordered = [...prds].sort((a, b) => {
      const ra = byId[a.cluster_id]?.rank ?? 999;
      const rb = byId[b.cluster_id]?.rank ?? 999;
      return ra - rb;
    });
    return ordered.map((p, i) => {
      const b = byId[p.cluster_id] || {};
      const text: string = p.full_text || '';
      return {
        id: p.cluster_id,
        rank: b.rank ?? i + 1,
        theme: p.cluster_theme,
        priority_score: b.priority_score ?? p.priority_score ?? 0,
        mention_count: b.mention_count ?? null,
        distinct: b.distinct_count || null,
        confidence: b.confidence_score ?? null,
        coherence: b.coherence ?? null,
        usage_label: usageLabel(b.usage_label),
        problem: p.problem_statement || '',
        quotes: Array.isArray(p.evidence_quotes) ? p.evidence_quotes.slice(0, 3) : [],
        stories: storyCount[p.cluster_id] ?? 0,
        whyBuild: wb.has(p.cluster_id),
        placeholder: text.includes('AUTO-GENERATED PLACEHOLDER'),
        seenBefore: text.includes('INSTITUTIONAL PRECEDENT DETECTED'),
      };
    });
  }, []);

  const load = useCallback(async (id: string) => {
    try {
      const status = await apiJson(`/api/backend/pipeline/status/${id}`);
      setRun(status);
      setRows(buildRows(status));
      setError('');
      return status;
    } catch (e: any) {
      if (e?.status === 404) {
        setError('This run no longer exists. Start a new feedback run from the Backlog.');
        localStorage.removeItem('agentopm_active_run_id');
        setRunId(null);
      } else {
        setError(errorMessage(e, 'Could not load the run.'));
      }
      return null;
    }
  }, [buildRows]);

  useEffect(() => {
    let id: string | null = null;
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (proj?.id) {
        setProjectId(proj.id);
        id = localStorage.getItem(`agentopm_run_${proj.id}`);
      }
    } catch { /* ignore */ }
    id = id || localStorage.getItem('agentopm_active_run_id');
    if (!id) {
      setLoading(false);
      return;
    }
    setRunId(id);
    load(id).finally(() => setLoading(false));
    return () => { if (pollRef.current) clearTimeout(pollRef.current); };
  }, [load]);

  // keep polling while the server is working (processing before review, or publishing after)
  useEffect(() => {
    if (!runId || !run) return;
    if (run.status === 'running' || run.status === 'resuming') {
      pollRef.current = setTimeout(() => load(runId), 2500);
      return () => { if (pollRef.current) clearTimeout(pollRef.current); };
    }
  }, [run, runId, load]);

  // which integrations are connected (so the confirmation can say exactly where things will go)
  useEffect(() => {
    if (!projectId) return;
    apiJson(`/api/backend/api/projects/${projectId}/integrations`).then(setIntegrations).catch(() => setIntegrations(null));
  }, [projectId]);

  // ---- derived ----------------------------------------------------------------------------
  const counts = useMemo(() => {
    const c = { APPROVED: 0, REJECTED: 0, DEFERRED: 0, undecided: 0 };
    rows.forEach((r) => (decisions[r.id] ? c[decisions[r.id]]++ : c.undecided++));
    return c;
  }, [rows, decisions]);

  const connected = {
    jira: !!integrations?.jira,
    notion: !!integrations?.notion,
    slack: !!integrations?.slack,
  };
  const destinations = [connected.jira && 'Jira', connected.notion && 'Notion', connected.slack && 'Slack'].filter(Boolean) as string[];

  const conflictCount = (run?.conflict_report?.conflicts || []).filter(
    (c: any) => (c.prd_b || c.prd_b_theme) !== 'Institutional Memory Precedent'
  ).length;
  const conflictFailed = (run?.conflict_report?.summary || '').startsWith('⚠️ Conflict analysis could not be completed');

  const decide = (id: number, d: Decision) => setDecisions((prev) => ({ ...prev, [id]: d }));

  // ---- submit -----------------------------------------------------------------------------
  const submit = async () => {
    if (!runId) return;
    const noReason = rows.filter((r) => decisions[r.id] === 'REJECTED' && (reasons[r.id] || '').trim().length < 3);
    if (noReason.length > 0) {
      toast('warning', `Add a short reason for each rejected theme (${noReason.length} missing).`);
      return;
    }
    if (counts.undecided > 0) {
      toast('warning', `Make a decision for the ${counts.undecided} remaining theme(s) first.`);
      return;
    }
    const approvedRows = rows.filter((r) => decisions[r.id] === 'APPROVED');
    const placeholderApproved = approvedRows.filter((r) => r.placeholder);

    const ok = await confirm({
      title: counts.APPROVED > 0 ? `Publish ${counts.APPROVED} approved theme(s)?` : 'Close this review without publishing?',
      tone: counts.APPROVED > 0 ? 'primary' : 'danger',
      confirmLabel: counts.APPROVED > 0 ? 'Yes, publish approved items' : 'Close review',
      message: (
        <div className="space-y-3">
          <ul className="list-disc pl-5 space-y-1">
            <li><strong>{counts.APPROVED}</strong> approved</li>
            <li><strong>{counts.DEFERRED}</strong> decide later (not published)</li>
            <li><strong>{counts.REJECTED}</strong> rejected (not published)</li>
          </ul>
          {counts.APPROVED > 0 &&
            (destinations.length > 0 ? (
              <p>Approved items will be created in <strong>{destinations.join(', ')}</strong>. They can only be removed there.</p>
            ) : (
              <p>No Jira, Notion or Slack is connected, so approved items stay saved in AgentoPM only.</p>
            ))}
          {placeholderApproved.length > 0 && (
            <p className="text-amber-300">
              ⚠️ {placeholderApproved.length} approved PRD(s) were <strong>not written by the AI</strong> (placeholder). Consider rejecting them.
            </p>
          )}
          <p className="text-slate-400">Your decisions are saved to this workspace's memory so similar requests are flagged next time.</p>
        </div>
      ),
    });
    if (!ok) return;

    setSubmitting(true);
    try {
      const payload: Record<string, Decision> = {};
      rows.forEach((r) => (payload[String(r.id)] = decisions[r.id]));
      await apiJson(`/api/backend/pipeline/review/${runId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision: counts.APPROVED > 0 ? 'approved' : 'rejected',
          decisions: payload,
          reasons: Object.fromEntries(rows.filter((r) => decisions[r.id] && decisions[r.id] !== 'APPROVED' && (reasons[r.id] || '').trim()).map((r) => [String(r.id), reasons[r.id].trim()])),
        }),
      });
      toast('info', 'Review submitted. Publishing approved items…');
      await load(runId); // now 'resuming' -> the polling effect takes over
    } catch (e) {
      toast('error', errorMessage(e, 'Could not submit your review.'));
    } finally {
      setSubmitting(false);
    }
  };

  // ---- render states ----------------------------------------------------------------------
  if (loading) {
    return (
      <div className="card p-12 text-center text-slate-300" role="status">
        <Loader2 className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" aria-hidden /> Loading review…
      </div>
    );
  }

  if (!runId || (error && !run)) {
    return (
      <div className="card p-12 text-center space-y-4">
        <Clock className="w-10 h-10 text-amber-400 mx-auto" aria-hidden />
        <h1 className="text-xl font-bold text-white">Nothing to review yet</h1>
        <p className="text-sm text-slate-300 max-w-md mx-auto">
          {error || 'Start a feedback run from the Backlog. When the AI has finished drafting, the themes appear here for you to approve, defer or reject.'}
        </p>
        <Link href="/" className="btn btn-primary"><FolderKanban className="w-4 h-4" aria-hidden /> Go to Backlog</Link>
      </div>
    );
  }

  const status = run?.status;
  const out = run?.output_result;

  if (status === 'running' || status === 'resuming') {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-white">{status === 'resuming' ? 'Publishing your approved items' : 'The AI is working on your feedback'}</h1>
        <RunProgress stage={run.stage} status={status} message={run.stage_message} />
        <p className="text-sm text-slate-400">You can leave this page; the run continues on the server.</p>
      </div>
    );
  }

  if (status === 'error') {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-white">This run stopped with an error</h1>
        <RunProgress stage={run.stage} status="error" />
        <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-4 text-sm text-rose-100">
          {run.error || 'Something went wrong while processing.'} Your earlier data is not lost. You can start a new run.
        </div>
        <Link href="/" className="btn btn-primary">Back to Backlog</Link>
      </div>
    );
  }

  if (status === 'completed') {
    return <Outcome run={run} out={out} projectId={projectId} runId={runId} />;
  }

  // status === 'awaiting_review'
  return (
    <div className="space-y-6">
      <header className="card p-6 space-y-2">
        <div className="flex items-center gap-2 text-sm text-indigo-200 font-semibold">
          <Brain className="w-4 h-4" aria-hidden /> Human review · nothing is published until you approve
        </div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Review the AI's proposals</h1>
        <p className="text-sm text-slate-300 max-w-3xl">
          For each theme, read the evidence and choose <strong>Approve</strong>, <strong>Decide later</strong> or <strong>Reject</strong>.
          Only approved themes are sent to your tools, and your choices are remembered for next time.
        </p>
      </header>

      {run?.warnings?.length > 0 && (
        <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-sm text-amber-100">
          <strong>Notes about your data:</strong>
          <ul className="list-disc pl-5 mt-1 space-y-0.5">{run.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
        </div>
      )}

      {(conflictCount > 0 || conflictFailed) && (
        <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-sm text-amber-100 flex flex-wrap items-center gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" aria-hidden />
          <span className="flex-1">
            {conflictFailed
              ? 'The AI could not check these features for conflicts. Review them manually.'
              : `${conflictCount} possible conflict(s) between features. Check them before approving.`}
          </span>
          <Link href="/conflicts" className="btn btn-ghost btn-sm">View conflicts</Link>
        </div>
      )}

      {error && <div role="alert" className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-sm text-rose-100">{error}</div>}

      <ul className="space-y-4" aria-label="Themes to review">
        {rows.map((r) => {
          const d = decisions[r.id];
          const isOpen = !!expanded[r.id];
          return (
            <li key={r.id} className={`card p-5 border-2 transition-colors ${d ? DECISION_META[d].card : 'border-border'}`}>
              <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                <div className="space-y-2 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-slate-950 border border-border text-xs font-bold text-slate-200">#{r.rank}</span>
                    <h2 className="text-lg font-bold text-white">{r.theme}</h2>
                    <span className="px-2 py-0.5 rounded bg-accent/20 text-indigo-200 text-xs font-semibold">Priority {r.priority_score.toFixed(1)} / 10</span>
                    {r.seenBefore && <span className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-500/40 text-sky-200 text-xs font-semibold">Seen before</span>}
                    {r.placeholder && <span className="px-2 py-0.5 rounded bg-amber-500/20 border border-amber-500/50 text-amber-200 text-xs font-semibold">⚠️ Not written by the AI</span>}
                  </div>
                  <p className="text-sm text-slate-300">
                    {r.mention_count !== null && <>{r.mention_count} mention(s){r.distinct ? <> ({r.distinct} distinct)</> : null}<InfoTip title={GLOSSARY.mentions.title}>{GLOSSARY.mentions.body}<br /><br />{GLOSSARY.distinct.body}</InfoTip> · </>}{r.confidence !== null && <>confidence {Math.round(r.confidence * 100)}%<InfoTip title={GLOSSARY.confidence.title}>{GLOSSARY.confidence.body}</InfoTip> · </>}{r.coherence !== null && r.coherence < 0.55 && <span className="text-amber-300">broad theme<InfoTip title={GLOSSARY.coherence.title}>{GLOSSARY.coherence.body}</InfoTip> · </span>}
                    {r.stories} user stor{r.stories === 1 ? 'y' : 'ies'}{r.usage_label ? ` · ${r.usage_label}` : ''}
                  </p>
                  <button
                    type="button"
                    onClick={() => setExpanded((p) => ({ ...p, [r.id]: !p[r.id] }))}
                    aria-expanded={isOpen}
                    className="inline-flex items-center gap-1 text-sm text-indigo-300 hover:text-indigo-200 min-h-[32px]"
                  >
                    {isOpen ? <ChevronUp className="w-4 h-4" aria-hidden /> : <ChevronDown className="w-4 h-4" aria-hidden />}
                    {isOpen ? 'Hide evidence' : 'Show problem and customer quotes'}
                  </button>
                  {isOpen && (
                    <div className="space-y-3 pt-1">
                      <p className="text-sm text-slate-200 leading-relaxed">{r.problem}</p>
                      {r.quotes.length > 0 && (
                        <ul className="space-y-1.5">
                          {r.quotes.map((q, i) => (
                            <li key={i} className="bg-slate-950 border border-border rounded-lg p-3 text-sm italic text-slate-300">“{q}”</li>
                          ))}
                        </ul>
                      )}
                      <Link href={`/prd/${r.id}`} className="btn btn-ghost btn-sm inline-flex"><FileCheck2 className="w-4 h-4 text-accent-light" aria-hidden /> Open the full PRD and stories</Link>
                      {runId && <RowsToggle runId={runId} clusterId={r.id} />}
                    </div>
                  )}
                </div>

                <div role="radiogroup" aria-label={`Decision for ${r.theme}`} className="flex flex-wrap lg:flex-col xl:flex-row gap-2 shrink-0">
                  {(Object.keys(DECISION_META) as Decision[]).map((key) => {
                    const meta = DECISION_META[key];
                    const Icon = meta.icon;
                    const selected = d === key;
                    return (
                      <button
                        key={key}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        onClick={() => decide(r.id, key)}
                        className={`btn btn-sm border-2 ${selected ? meta.on : 'bg-slate-950 text-slate-200 border-border-strong hover:bg-slate-800'}`}
                      >
                        <Icon className="w-4 h-4" aria-hidden /> {meta.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              {(d === 'REJECTED' || d === 'DEFERRED') && (
                <div className="mt-3">
                  <label htmlFor={`reason-${r.id}`} className="label">
                    {d === 'REJECTED' ? 'Why are you rejecting this? (required)' : 'Why later? (optional)'}
                  </label>
                  <textarea
                    id={`reason-${r.id}`}
                    className="input min-h-[64px]"
                    maxLength={500}
                    value={reasons[r.id] || ''}
                    onChange={(e) => setReasons((p) => ({ ...p, [r.id]: e.target.value }))}
                    placeholder={d === 'REJECTED' ? 'e.g. Already planned for Q3 / not a priority for our customers' : 'e.g. Revisit after the checkout redesign'}
                  />
                  <p className="hint">Remembered for this workspace: if similar feedback returns, the PRD will show your reason.</p>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      <div className="card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 sticky bottom-3 shadow-2xl border-border-strong">
        <div aria-live="polite">
          <div className="font-semibold text-white">
            {counts.undecided > 0 ? `${rows.length - counts.undecided} of ${rows.length} decided` : 'All themes decided'}
          </div>
          <div className="text-sm text-slate-300">
            {counts.APPROVED} approve · {counts.DEFERRED} later · {counts.REJECTED} reject
            {destinations.length > 0 ? ` · publishes to ${destinations.join(', ')}` : ' · no tools connected (saved here only)'}
          </div>
          {destinations.length === 0 && projectId && (
            <Link href={`/projects/${projectId}/settings`} className="text-sm text-indigo-300 hover:text-indigo-200 inline-flex items-center gap-1">
              <Settings className="w-3.5 h-3.5" aria-hidden /> Connect Jira / Notion / Slack
            </Link>
          )}
        </div>
        <button type="button" onClick={submit} disabled={submitting || counts.undecided > 0 || rows.length === 0} className="btn btn-primary">
          {submitting ? <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Submitting…</> : <><Send className="w-4 h-4" aria-hidden /> Submit my review</>}
        </button>
      </div>
    </div>
  );
}

/** Final, honest result of Stage 5: success only when something was really published. */
function Outcome({ run, out, projectId, runId }: { run: any; out: any; projectId: string | null; runId: string }) {
  const ints = out?.integrations || {};
  const noThemes = out?.status === 'no_actionable_themes';
  const skipped = out?.status === 'skipped';
  const offline = out?.status === 'saved_offline';

  const card = (key: 'jira' | 'notion' | 'slack', title: string) => {
    const i = ints[key] || {};
    let tone = 'bg-slate-800 text-slate-300 border-border-strong';
    let label = 'Not connected';
    if (i.status === 'published' || i.status === 'sent') { tone = 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'; label = key === 'slack' ? 'Message sent' : `Published (${i.count ?? 0})`; }
    else if (i.connected && (i.status === 'error' || i.status === 'unconnected')) { tone = 'bg-rose-500/15 text-rose-200 border-rose-500/40'; label = 'Failed'; }
    else if (i.status === 'skipped') { label = 'Skipped'; }
    return (
      <div className="bg-slate-950 border border-border rounded-lg p-4 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <span className="font-semibold text-white">{title}</span>
          <span className={`px-2 py-0.5 rounded border text-xs font-semibold ${tone}`}>{label}</span>
        </div>
        <p className="text-sm text-slate-300">{i.message || 'Not used in this run.'}</p>
        {i.epic_keys?.length > 0 && <p className="text-sm font-mono text-emerald-300">{i.epic_keys.join(', ')}</p>}
        {i.urls?.[0] && <a href={i.urls[0]} target="_blank" rel="noreferrer noopener" className="text-sm text-indigo-300 underline inline-flex items-center gap-1">Open in Notion <ExternalLink className="w-3 h-3" aria-hidden /></a>}
        {!i.connected && projectId && (
          <Link href={`/projects/${projectId}/settings`} className="text-sm text-indigo-300 hover:text-indigo-200 inline-flex items-center gap-1"><Settings className="w-3.5 h-3.5" aria-hidden /> Connect {title}</Link>
        )}
      </div>
    );
  };

  const anyFailed = ['jira', 'notion'].some((k) => ints[k]?.connected && ints[k]?.status === 'error');

  return (
    <div className="space-y-5">
      <header className="card p-6 space-y-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-emerald-300"><ShieldCheck className="w-4 h-4" aria-hidden /> Review closed</div>
        <h1 className="text-2xl font-bold text-white">
          {noThemes ? 'No themes were strong enough to review' : skipped ? 'Nothing was published' : offline ? 'Saved in AgentoPM (not sent anywhere)' : anyFailed ? 'Finished, but some publishing failed' : 'Published'}
        </h1>
        <p className="text-sm text-slate-300">
          {noThemes ? out.reason : skipped ? 'You rejected or deferred every theme, so nothing was sent to Jira, Notion or Slack.' : offline ? 'No Jira or Notion is connected for this workspace. Your approved PRDs and stories are saved here.' : 'Here is exactly what happened to the items you approved.'}
        </p>
      </header>
      {!noThemes && !skipped && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">{card('jira', 'Jira')}{card('notion', 'Notion')}{card('slack', 'Slack')}</div>
      )}
      <div className="flex flex-wrap gap-2">
        <Link href="/precedents" className="btn btn-ghost">See saved decisions</Link>
        <Link href="/prd" className="btn btn-ghost">Browse PRDs</Link>
        <Link href="/" className="btn btn-primary">Back to Backlog</Link>
      </div>
      <p className="text-xs text-slate-400">Run {runId}</p>
    </div>
  );
}

/** Lazy list of every original feedback row behind a theme (loaded only when opened). */
function RowsToggle({ runId, clusterId }: { runId: string; clusterId: number }) {
  const [open, setOpen] = useState(false);
  const fb = useThemeFeedback(open ? runId : null, open ? clusterId : null);
  return (
    <div>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="text-sm text-indigo-300 hover:text-indigo-200 min-h-[32px] inline-flex items-center gap-1">
        {open ? <ChevronUp className="w-4 h-4" aria-hidden /> : <ChevronDown className="w-4 h-4" aria-hidden />}
        {open ? 'Hide the original feedback rows' : 'See every original feedback row behind this theme'}
      </button>
      {open && <div className="mt-2"><FeedbackExplorer rows={fb.rows} total={fb.total} loading={fb.loading} error={fb.error} /></div>}
    </div>
  );
}
