// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Shows one PRD with its evidence, user stories, why-build note and editing.
// WHY: The PM reads and edits the generated work here before publishing.
// WORKS WITH: /api/runs/{id}/deliverables and PATCH routes.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { apiFetch } from '@/lib/http';
import { useConfirm, useToast } from '@/components/ui';
import FeedbackExplorer, { Citations, useThemeFeedback } from '@/components/FeedbackExplorer';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { 
  ArrowLeft, 
  CheckCircle2, 
  ListTodo, 
  FileText, 
  Copy, 
  ExternalLink,
  Layers,
  Sparkles,
  Printer,
  Download,
  Send,
  Loader2,
  AlertTriangle,
  Settings,
  ShieldCheck
} from 'lucide-react';

export default function PRDDetailPage({ params }: { params: { id: string } }) {
  const clusterId = parseInt(params.id, 10);
  const toast = useToast();
  const confirm = useConfirm();

  const [prd, setPrd] = useState<any>(null);
  const [ticket, setTicket] = useState<any>(null);
  const [whybuild, setWhybuild] = useState<string>('');
  const [runId, setRunId] = useState<string | null>(null);
  const [runStatus, setRunStatus] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [activeTab, setActiveTab] = useState<'overview' | 'jira' | 'whybuild' | 'feedback' | 'raw'>('overview');
  const fb = useThemeFeedback(runId, Number.isNaN(clusterId) ? null : clusterId);
  const [copied, setCopied] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [publishResult, setPublishResult] = useState<any>(null);
  const [editingPrd, setEditingPrd] = useState(false);
  const [prdDraft, setPrdDraft] = useState('');
  const [storyDraft, setStoryDraft] = useState<{ index: number; summary: string; ac: string } | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [projectId, setProjectId] = useState<string | null>(null);

  useEffect(() => {
    let activeRunId: string | null = null;
    try {
      const proj = JSON.parse(localStorage.getItem('agentopm_active_project') || 'null');
      if (proj?.id) {
        setProjectId(proj.id);
        activeRunId = localStorage.getItem(`agentopm_run_${proj.id}`);
      }
    } catch { /* ignore */ }
    if (!activeRunId) activeRunId = localStorage.getItem('agentopm_active_run_id');

    if (!activeRunId) {
      setLoading(false);
      return;
    }
    setRunId(activeRunId);

    // The database is the single source of truth (no stale localStorage copies).
    Promise.all([
      apiFetch(`/api/backend/api/runs/${activeRunId}/deliverables`),
      apiFetch(`/api/backend/pipeline/status/${activeRunId}`),
    ])
      .then(async ([dRes, sRes]) => {
        if (!dRes.ok) throw new Error('deliverables');
        const data = await dRes.json();
        // Strict match by cluster id: never show a different cluster's PRD by position.
        setPrd((data.prds || []).find((p: any) => p.cluster_id === clusterId) || null);
        setTicket((data.tickets || []).find((t: any) => t.cluster_id === clusterId) || null);
        setWhybuild(((data.whybuild_docs || []).find((w: any) => w.cluster_id === clusterId) || {}).content || '');
        if (sRes.ok) setRunStatus((await sRes.json()).status || '');
      })
      .catch(() => setLoadError('Could not load this PRD. Check your connection and try again.'))
      .finally(() => setLoading(false));
  }, [clusterId]);

  const handleCopy = async () => {
    if (!prd?.full_text) return;
    try {
      await navigator.clipboard.writeText(prd.full_text);
      setCopied(true);
      toast('success', 'PRD markdown copied to clipboard.');
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast('error', 'Copy failed. Your browser blocked clipboard access.');
    }
  };

  const handlePrint = () => {
    window.print();
  };

  const handleExportMarkdown = () => {
    if (!prd?.full_text) return;
    const blob = new Blob([prd.full_text], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `PRD_${(prd.cluster_theme || 'feature').replace(/[^a-zA-Z0-9_-]/g, '_')}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast('success', 'Markdown file downloaded.');
  };

  const handlePublishToJira = async () => {
    if (!runId) {
      toast('error', 'No active run found for this workspace.');
      return;
    }
    const ok = await confirm({
      title: 'Publish this PRD now?',
      message: (
        <>
          This sends <strong>{prd?.cluster_theme}</strong> to the Jira and Notion accounts connected to this
          workspace. Anything created there can only be removed in those tools.
        </>
      ),
      confirmLabel: 'Publish',
    });
    if (!ok) return;

    setPublishing(true);
    setPublishResult(null);
    try {
      const res = await apiFetch(`/api/backend/pipeline/publish/${runId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approved_cluster_ids: [clusterId] }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Publishing failed');
      setPublishResult(data);
      const pubCount = (data.published_prds_count || 0) + (data.published_epics_count || 0);
      if (pubCount > 0) toast('success', 'Published. See the delivery status below.');
      else if (data.status === 'unconnected') toast('info', 'Nothing published: no Jira or Notion is connected. Everything is saved here.');
      else toast('error', 'Publishing did not complete. See details below.');
    } catch (e: any) {
      toast('error', e?.message || 'Cannot reach the server. Nothing was published.');
    } finally {
      setPublishing(false);
    }
  };

  // The "Modify" of Approve / Modify / Reject: possible only while the run waits for the PM's review.
  const canEdit = runStatus === 'awaiting_review';

  const savePrd = async () => {
    if (!runId) return;
    setSavingEdit(true);
    try {
      const res = await apiFetch(`/api/backend/api/runs/${runId}/prds/${clusterId}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full_text: prdDraft }),
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Could not save');
      setPrd((p: any) => ({ ...p, full_text: prdDraft }));
      setEditingPrd(false);
      toast('success', 'PRD saved. Your version is what gets published.');
    } catch (e: any) {
      toast('error', e?.message || 'Could not save the PRD.');
    } finally { setSavingEdit(false); }
  };

  const saveStory = async () => {
    if (!runId || !storyDraft) return;
    setSavingEdit(true);
    try {
      const ac = storyDraft.ac.split('\n').map((l) => l.trim()).filter(Boolean);
      const res = await apiFetch(`/api/backend/api/runs/${runId}/tickets/${clusterId}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ stories: [{ index: storyDraft.index, summary: storyDraft.summary, acceptance_criteria: ac }] }),
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Could not save');
      setTicket((t: any) => ({ ...t, stories: t.stories.map((st: any, i: number) => i === storyDraft.index ? { ...st, summary: storyDraft.summary, acceptance_criteria: ac } : st) }));
      setStoryDraft(null);
      toast('success', 'Story saved. Your version is what gets published.');
    } catch (e: any) {
      toast('error', e?.message || 'Could not save the story.');
    } finally { setSavingEdit(false); }
  };

  const isPlaceholder = typeof prd?.full_text === 'string' && prd.full_text.includes('AUTO-GENERATED PLACEHOLDER');

  if (loading) {
    return (
      <div className="card p-12 text-center text-slate-300" role="status">
        <Loader2 className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" aria-hidden />
        Loading PRD…
      </div>
    );
  }

  if (!prd) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between border-b border-border pb-4">
          <Link
            href="/"
            className="flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-slate-200 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back to Backlog</span>
          </Link>
        </div>

        <div className="bg-card border border-border p-12 rounded-xl text-center space-y-3">
          <Sparkles className="w-8 h-8 text-accent mx-auto" />
          <h2 className="text-base font-bold text-white">
            {loadError ? 'Could not load this PRD' : `No PRD found for theme #${Number.isNaN(clusterId) ? '?' : clusterId}`}
          </h2>
          <p className="text-sm text-slate-300 max-w-md mx-auto">
            {loadError ||
              'It may belong to another run or workspace. Open the Backlog Board and pick a theme from the current run, or start a new run.'}
          </p>
          <Link href="/" className="btn btn-primary mt-2">Go to Backlog Board</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 print:m-0 print:p-0">
      {/* Top Back Navigation & Action Bar */}
      <div className="no-print flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
        <Link
          href="/"
          className="flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-slate-200 transition"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Backlog</span>
        </Link>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={handlePrint}
            title="Print or Save as PDF"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-border text-xs text-slate-300 hover:text-white transition font-mono shadow-sm"
          >
            <Printer className="w-3.5 h-3.5 text-accent" />
            <span>Print PRD (PDF)</span>
          </button>

          <button
            onClick={handleExportMarkdown}
            title="Download PRD Markdown"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-border text-xs text-slate-300 hover:text-white transition font-mono shadow-sm"
          >
            <Download className="w-3.5 h-3.5 text-emerald-400" />
            <span>Export .MD</span>
          </button>

          <button
            onClick={handleCopy}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-border text-xs text-slate-300 hover:text-white transition font-mono shadow-sm"
          >
            <Copy className="w-3.5 h-3.5" />
            <span>{copied ? 'Copied Markdown!' : 'Copy Markdown'}</span>
          </button>

          <button
            onClick={handlePublishToJira}
            disabled={publishing}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-mono font-semibold hover:bg-blue-700 transition shadow-sm disabled:opacity-50"
          >
            {publishing ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Publishing...</span>
              </>
            ) : (
              <>
                <Send className="w-3.5 h-3.5" />
                <span>Publish this PRD…</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Publish Feedback Alert & Per-Integration Status */}
      {publishResult && (
        <div className="no-print p-5 rounded-xl border border-border bg-card space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-accent" />
              <h3 className="text-sm font-bold text-white">Publishing & Delivery Status</h3>
            </div>
            {publishResult.run_id && (
              <span className="text-xs font-mono text-slate-400">
                Run ID: <strong className="text-slate-200">{publishResult.run_id}</strong>
              </span>
            )}
          </div>

          {/* 3-Integration Status Grid */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {/* Jira Card */}
            <div className="bg-slate-950 border border-border rounded-lg p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-white">Atlassian Jira</span>
                {publishResult.integrations?.jira?.connected && publishResult.integrations?.jira?.count > 0 ? (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                    PUBLISHED ({publishResult.integrations.jira.count})
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    SAVED IN DB ONLY
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                {publishResult.integrations?.jira?.message || 
                  (publishResult.published_epics_count > 0 
                    ? `Published ${publishResult.published_epics_count} Jira Epic.` 
                    : 'Jira is not connected for this workspace. User stories remain safely saved in the database only.')}
              </p>
              {publishResult.integrations?.jira?.epic_keys?.length > 0 && (
                <div className="text-xs font-mono text-emerald-400">
                  Epics: {publishResult.integrations.jira.epic_keys.join(', ')}
                </div>
              )}
              {(!publishResult.integrations?.jira?.connected || publishResult.integrations?.jira?.count === 0) && projectId && (
                <Link
                  href={`/projects/${projectId}/settings`}
                  className="inline-flex items-center gap-1 text-xs font-mono text-indigo-400 hover:text-indigo-300 transition pt-1"
                >
                  <Settings className="w-3 h-3" />
                  <span>Connect Jira in Settings &rarr;</span>
                </Link>
              )}
            </div>

            {/* Notion Card */}
            <div className="bg-slate-950 border border-border rounded-lg p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-white">Notion Workspace</span>
                {publishResult.integrations?.notion?.connected && publishResult.integrations?.notion?.count > 0 ? (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                    PUBLISHED ({publishResult.integrations.notion.count})
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    SAVED IN DB ONLY
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                {publishResult.integrations?.notion?.message || 
                  (publishResult.published_prds_count > 0 
                    ? `Published ${publishResult.published_prds_count} PRD page to Notion.` 
                    : 'Notion is not connected for this workspace. PRDs remain safely saved in the database only.')}
              </p>
              {publishResult.integrations?.notion?.urls?.length > 0 && (
                <div className="text-xs font-mono text-emerald-400 truncate">
                  <a href={publishResult.integrations.notion.urls[0]} target="_blank" rel="noreferrer" className="underline flex items-center gap-1">
                    <span>View Notion Page</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              )}
              {(!publishResult.integrations?.notion?.connected || publishResult.integrations?.notion?.count === 0) && projectId && (
                <Link
                  href={`/projects/${projectId}/settings`}
                  className="inline-flex items-center gap-1 text-xs font-mono text-indigo-400 hover:text-indigo-300 transition pt-1"
                >
                  <Settings className="w-3 h-3" />
                  <span>Connect Notion in Settings &rarr;</span>
                </Link>
              )}
            </div>

            {/* Slack Card */}
            <div className="bg-slate-950 border border-border rounded-lg p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-white">Slack Broadcast</span>
                {publishResult.integrations?.slack?.connected && publishResult.integrations?.slack?.status === 'sent' ? (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                    BROADCAST SENT
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-slate-700/50 text-slate-400 border border-slate-600/30">
                    NOT CONFIGURED
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                {publishResult.integrations?.slack?.message || 'Slack webhook is not configured for this workspace. Completion alert skipped.'}
              </p>
              {!publishResult.integrations?.slack?.connected && projectId && (
                <Link
                  href={`/projects/${projectId}/settings`}
                  className="inline-flex items-center gap-1 text-xs font-mono text-indigo-400 hover:text-indigo-300 transition pt-1"
                >
                  <Settings className="w-3 h-3" />
                  <span>Configure Slack in Settings &rarr;</span>
                </Link>
              )}
            </div>
          </div>

          {/* Institutional Memory & Database Guarantee */}
          <div className="flex items-center gap-2 p-2.5 rounded-lg bg-emerald-950/20 border border-emerald-500/30 text-xs text-emerald-300">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>
              All PRD specifications, Jira user stories, and acceptance criteria are permanently saved in the AgentoPM database for this workspace.
            </span>
          </div>
        </div>
      )}

      {/* ============================================================
          INTERACTIVE SCREEN VIEW (Hidden on Print)
          ============================================================ */}
      <div className="no-print print:hidden space-y-6">
        {/* PRD Header Summary */}
        <div className="bg-card border border-border p-6 rounded-xl space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono px-2.5 py-0.5 rounded bg-accent/15 text-accent border border-accent/30 font-semibold">
              AI-drafted PRD
            </span>
            <span className="text-xs font-mono text-slate-400">
              Priority Score: <strong className="text-accent">{prd.priority_score?.toFixed(2) || '5.0'}</strong> / 10.0
            </span>
          </div>

          {isPlaceholder && (
            <div role="alert" className="flex items-start gap-3 rounded-lg border border-amber-500/50 bg-amber-950/40 p-4 text-sm text-amber-100">
              <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" aria-hidden />
              <div>
                <strong>This PRD was not written by the AI.</strong> The language model was unavailable for this theme, so
                only the real customer evidence is filled in. Reject it on the review page, or re-run the pipeline.
              </div>
            </div>
          )}
          <h1 className="text-2xl font-bold text-white tracking-tight uppercase">{prd.cluster_theme}</h1>
          <p className="text-xs text-slate-300 leading-relaxed max-w-3xl">
            {prd.problem_statement}
          </p>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap items-center gap-2 border-b border-border pb-2" role="tablist" aria-label="PRD sections">
          {[
            { id: 'overview', label: 'PRD Specifications', icon: FileText },
            { id: 'jira', label: 'Jira User Stories & Points', icon: ListTodo },
            { id: 'whybuild', label: 'Why Build This?', icon: Sparkles },
            { id: 'feedback', label: `Original feedback${fb.total ? ` (${fb.total})` : ''}`, icon: FileText },
            { id: 'raw', label: 'Raw Markdown', icon: Layers },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-mono font-medium transition ${
                  activeTab === tab.id
                    ? 'bg-accent/20 text-white font-bold border border-accent/40 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Tab 1: PRD Specifications */}
        {activeTab === 'overview' && (() => {
          const goalsList = Array.isArray(prd.goals) 
            ? prd.goals 
            : typeof prd.goals === 'string' 
            ? prd.goals.split('\n').filter((s: string) => s.trim().length > 0)
            : [];

          const quotesList = Array.isArray(prd.evidence_quotes) 
            ? prd.evidence_quotes 
            : typeof prd.evidence_quotes === 'string' 
            ? prd.evidence_quotes.split('\n').filter((s: string) => s.trim().length > 0)
            : [];

          return (
            <div className="space-y-6">
              {goalsList.length > 0 && (
                <div className="bg-card border border-border p-6 rounded-xl space-y-4">
                  <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-accent">1. Key Product Goals</h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {goalsList.map((g: string, i: number) => (
                      <div key={i} className="bg-slate-950 border border-border p-3.5 rounded-lg text-xs text-slate-200 flex items-start gap-2">
                        <span className="w-5 h-5 rounded bg-accent/20 text-accent font-mono text-xs font-bold flex items-center justify-center shrink-0">
                          {i + 1}
                        </span>
                        <span>{g}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {prd.proposed_solution && (
                <div className="bg-card border border-border p-6 rounded-xl space-y-4">
                  <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-emerald-400">2. Proposed Architecture & Solution</h3>
                  <p className="text-xs text-slate-300 leading-relaxed font-mono bg-slate-950 p-4 rounded-lg border border-border">
                    {prd.proposed_solution}
                  </p>
                </div>
              )}

              {quotesList.length > 0 && (
                <div className="bg-card border border-border p-6 rounded-xl space-y-4">
                  <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-amber-400">3. Direct Customer Evidence Quotes</h3>
                  <div className="space-y-2">
                    {quotesList.map((q: string, i: number) => (
                      <div key={i} className="bg-slate-950 border border-border p-3 rounded-lg text-sm text-slate-200 italic">
                        {Array.isArray(prd.evidence_ids) && prd.evidence_ids.length === quotesList.length && (
                          <span className="not-italic font-mono text-xs text-indigo-300 mr-2">F{prd.evidence_ids[i]}</span>
                        )}
                        “{q}”
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          );
        })()}

        {/* Tab 2: Jira User Stories */}
        {activeTab === 'jira' && (
          <div className="bg-card border border-border p-6 rounded-xl space-y-4">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div>
                <span className="text-xs font-mono text-emerald-400 uppercase font-bold">Jira Epic Specifications</span>
                <h3 className="text-base font-bold text-white">{prd.cluster_theme}</h3>
              </div>
            </div>

            {ticket?.source_feedback_ids?.length > 0 && (
              <div className="pt-1"><Citations ids={ticket.source_feedback_ids} byId={fb.byId} label="Epic evidence:" /></div>
            )}
            <div className="space-y-3 pt-2">
              {ticket?.stories && ticket.stories.length > 0 ? (
                ticket.stories.map((story: any, i: number) => (
                  <div key={i} className="bg-slate-950 border border-border p-4 rounded-lg flex items-center justify-between gap-4">
                    <div className="space-y-1">
                      <div className="text-xs font-mono text-slate-400">STORY-{i + 1}</div>
                      {storyDraft?.index === i ? (
                        <div className="space-y-2">
                          <label className="label" htmlFor={`st-${i}`}>Story title</label>
                          <input id={`st-${i}`} className="input" value={storyDraft.summary} onChange={(e) => setStoryDraft({ ...storyDraft, summary: e.target.value })} maxLength={250} />
                          <label className="label" htmlFor={`ac-${i}`}>Acceptance criteria (one per line)</label>
                          <textarea id={`ac-${i}`} className="input min-h-[120px]" value={storyDraft.ac} onChange={(e) => setStoryDraft({ ...storyDraft, ac: e.target.value })} />
                          <div className="flex gap-2">
                            <button type="button" className="btn btn-primary btn-sm" onClick={saveStory} disabled={savingEdit || storyDraft.summary.trim().length < 3}>Save story</button>
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setStoryDraft(null)}>Cancel</button>
                          </div>
                        </div>
                      ) : (
                        <>
                      <div className="text-sm text-slate-100 font-medium">{story.summary}</div>
                      {canEdit && (
                        <button type="button" className="text-sm text-indigo-300 hover:text-indigo-200 min-h-[28px]"
                          onClick={() => setStoryDraft({ index: i, summary: story.summary, ac: (story.acceptance_criteria || []).join('\n') })}>
                          ✎ Edit this story
                        </button>
                      )}
                      {story.acceptance_criteria && (
                        <ul className="text-sm text-slate-300 list-disc pl-5 space-y-0.5">
                          {story.acceptance_criteria.map((ac: string, k: number) => <li key={k}>{ac}</li>)}
                        </ul>
                      )}
                      <Citations ids={story.source_feedback_ids} byId={fb.byId} label="Why this story:" />
                        </>
                      )}
                    </div>
                    <div className="text-right shrink-0">
                      <div className="text-xs font-mono text-accent font-bold">
                        {story.time_estimate || (story.story_points ? `${story.story_points} Story Points` : 'Not estimated')}
                      </div>
                      {story.story_points ? (
                        <details className="text-xs text-slate-300 mt-1 text-left">
                          <summary className="cursor-pointer text-indigo-300">How was this estimated?</summary>
                          <div className="mt-1 space-y-0.5 max-w-xs">
                            <div>AI estimate against your architecture document (1 = easy, 3 = hard):</div>
                            <div>Acceptance criteria {story.ac_complexity}/3 · Unknowns {story.technical_unknowns}/3 · Systems touched {story.system_dependencies}/3 · New tech {story.unfamiliar_tech}/3</div>
                            {story.rubric_reasoning && <div className="italic">“{story.rubric_reasoning}”</div>}
                            <div className="text-slate-400">A starting point for planning, not a commitment. Adjust it in Jira with your team.</div>
                          </div>
                        </details>
                      ) : (
                        <div className="text-xs text-slate-400 mt-1 max-w-[12rem]">{story.rubric_reasoning || 'Upload an architecture document to get estimates.'}</div>
                      )}
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-sm text-slate-300">No user stories were generated for this PRD.</div>
              )}
            </div>
          </div>
        )}

        {/* Tab 3: Why-Build (engineering justification) */}
        {activeTab === 'whybuild' && (
          <div className="card p-6 space-y-3" id="tabpanel-whybuild">
            <h3 className="text-base font-bold text-white">Why build this? (for the engineering team)</h3>
            {whybuild ? (
              <div className="bg-slate-950 border border-border p-5 rounded-lg font-mono text-sm text-slate-200 whitespace-pre-wrap leading-relaxed">
                {whybuild}
              </div>
            ) : (
              <p className="text-sm text-slate-300">No justification document was generated for this theme.</p>
            )}
          </div>
        )}

        {activeTab === 'feedback' && (
          <div className="card p-6">
            <FeedbackExplorer rows={fb.rows} total={fb.total} loading={fb.loading} error={fb.error}
              highlight={[...(prd.evidence_ids || []), ...((ticket?.source_feedback_ids) || [])]} />
          </div>
        )}

        {/* Tab 5: Raw Markdown (editable while in review) */}
        {activeTab === 'raw' && (
          <div className="space-y-3">
            {canEdit && !editingPrd && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setPrdDraft(prd.full_text || ''); setEditingPrd(true); }}>
                ✎ Edit this PRD before approving
              </button>
            )}
            {editingPrd ? (
              <div className="space-y-2">
                <p className="text-sm text-slate-300">Edit the markdown. Whatever you save here is what is published to Notion; the change is recorded in the activity log.</p>
                <label className="sr-only" htmlFor="prd-edit">PRD markdown</label>
                <textarea id="prd-edit" className="input min-h-[28rem] font-mono text-sm" value={prdDraft} onChange={(e) => setPrdDraft(e.target.value)} />
                <div className="flex gap-2">
                  <button type="button" className="btn btn-primary" onClick={savePrd} disabled={savingEdit || prdDraft.trim().length < 20}>Save PRD</button>
                  <button type="button" className="btn btn-ghost" onClick={() => setEditingPrd(false)}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="bg-slate-950 border border-border p-6 rounded-xl font-mono text-xs text-slate-300 whitespace-pre-wrap leading-relaxed overflow-x-auto">
                {prd.full_text}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ============================================================
          PRINT ONLY VIEW (Clean, High-Contrast Document for PDF/Paper)
          ============================================================ */}
      <div id="prd-printable-document" className="hidden print:block font-sans text-black bg-white p-6 space-y-6">
        {/* Document Header */}
        <div className="border-b-2 border-black pb-4 space-y-2">
          <div className="flex justify-between items-center text-xs font-mono uppercase tracking-wider text-gray-600">
            <span>AgentoPM • Product Requirements Document</span>
            <span>Cluster ID: #{clusterId}</span>
          </div>
          <h1 className="text-2xl font-bold uppercase tracking-tight text-black">{prd.cluster_theme}</h1>
          <div className="grid grid-cols-4 gap-2 text-xs border border-gray-300 p-2.5 rounded bg-gray-50 text-gray-800">
            <div><strong>Priority Score:</strong> {prd.priority_score?.toFixed(2) || '5.0'} / 10</div>
            <div><strong>Status:</strong> {runStatus === 'completed' ? 'Review completed' : 'Draft — pending PM review'}</div>
            <div><strong>Total Stories:</strong> {ticket?.stories?.length || 0}</div>
            <div><strong>Date:</strong> {new Date().toLocaleDateString()}</div>
          </div>
        </div>

        {/* 1. Problem Statement */}
        <section className="space-y-2 print-avoid-break">
          <h2 className="text-base font-bold uppercase tracking-wide border-b border-gray-300 pb-1 text-black">
            1. Problem Statement & Customer Context
          </h2>
          <p className="text-sm leading-relaxed text-gray-900">
            {prd.problem_statement}
          </p>
        </section>

        {/* 2. Key Product Goals */}
        {(() => {
          const goalsList = Array.isArray(prd.goals)
            ? prd.goals
            : typeof prd.goals === 'string'
            ? prd.goals.split('\n').filter((s: string) => s.trim().length > 0)
            : [];
          if (goalsList.length === 0) return null;
          return (
            <section className="space-y-2 print-avoid-break">
              <h2 className="text-base font-bold uppercase tracking-wide border-b border-gray-300 pb-1 text-black">
                2. Key Product Goals & Objectives
              </h2>
              <ul className="list-disc list-inside space-y-1 text-sm text-gray-900">
                {goalsList.map((g: string, i: number) => (
                  <li key={i}>{g}</li>
                ))}
              </ul>
            </section>
          );
        })()}

        {/* 3. Proposed Architecture & Solution */}
        {prd.proposed_solution && (
          <section className="space-y-2 print-avoid-break">
            <h2 className="text-base font-bold uppercase tracking-wide border-b border-gray-300 pb-1 text-black">
              3. Proposed Solution & Architecture
            </h2>
            <p className="text-sm leading-relaxed text-gray-900 whitespace-pre-line">
              {prd.proposed_solution}
            </p>
          </section>
        )}

        {/* 4. Jira User Stories & Story Points */}
        {ticket?.stories && ticket.stories.length > 0 && (
          <section className="space-y-3 print-avoid-break">
            <h2 className="text-base font-bold uppercase tracking-wide border-b border-gray-300 pb-1 text-black">
              4. Jira User Stories & Acceptance Criteria
            </h2>
            <div className="space-y-3">
              {ticket.stories.map((story: any, i: number) => (
                <div key={i} className="border border-gray-300 p-3 rounded bg-gray-50 print-avoid-break">
                  <div className="flex justify-between items-baseline">
                    <span className="font-bold text-sm text-black">STORY-{i + 1}: {story.summary}</span>
                    <span className="text-xs font-mono font-bold text-gray-700">
                      {story.time_estimate || (story.story_points ? `${story.story_points} Story Points` : 'Not estimated')}
                    </span>
                  </div>
                  {story.acceptance_criteria && story.acceptance_criteria.length > 0 && (
                    <div className="mt-2 text-xs text-gray-800 space-y-0.5">
                      <div className="font-semibold text-gray-700">Acceptance Criteria:</div>
                      <ul className="list-disc list-inside space-y-0.5 pl-1">
                        {story.acceptance_criteria.map((ac: string, idx: number) => (
                          <li key={idx}>{ac}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}

        {/* 5. Customer Evidence Quotes */}
        {(() => {
          const quotesList = Array.isArray(prd.evidence_quotes)
            ? prd.evidence_quotes
            : typeof prd.evidence_quotes === 'string'
            ? prd.evidence_quotes.split('\n').filter((s: string) => s.trim().length > 0)
            : [];
          if (quotesList.length === 0) return null;
          return (
            <section className="space-y-2 print-avoid-break">
              <h2 className="text-base font-bold uppercase tracking-wide border-b border-gray-300 pb-1 text-black">
                5. Direct Customer Evidence Quotes
              </h2>
              <div className="space-y-1.5">
                {quotesList.map((q: string, i: number) => (
                  <blockquote key={i} className="border-l-4 border-gray-400 pl-3 italic text-xs text-gray-800">
                    "{q}"
                  </blockquote>
                ))}
              </div>
            </section>
          );
        })()}

        {/* Document Footer */}
        <div className="border-t border-gray-300 pt-3 text-xs text-gray-500 flex justify-between font-mono">
          <span>AgentoPM Verification Engine • NUST SEECS</span>
          <span>Confidential & Proprietary</span>
        </div>
      </div>
    </div>
  );
}
