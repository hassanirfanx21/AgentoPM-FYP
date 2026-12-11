// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Workspace settings: connect Jira, Notion and Slack and test the connection.
// WHY: Tokens are sent once and come back masked.
// WORKS WITH: /api/projects/{id}/integrations.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  Plug,
  XCircle,
} from 'lucide-react';
import { apiFetch, apiJson, errorMessage } from '@/lib/http';
import { useConfirm, useToast } from '@/components/ui';

type Provider = 'jira' | 'notion' | 'slack';
const MASK = '********';

interface TestResult { loading?: boolean; success?: boolean; warning?: boolean; message?: string }

// ---- smart parsing: let people paste whatever they have --------------------------------------
function parseJiraLink(raw: string): { url?: string; key?: string } {
  const out: { url?: string; key?: string } = {};
  const host = /https?:\/\/([a-z0-9-]+\.atlassian\.net)/i.exec(raw) || /^([a-z0-9-]+\.atlassian\.net)/i.exec(raw.trim());
  if (host) out.url = `https://${host[1].toLowerCase()}`;
  const key = /\/projects\/([A-Z][A-Z0-9_]+)/.exec(raw) || /\/browse\/([A-Z][A-Z0-9_]+)-\d+/.exec(raw) || /\b([A-Z][A-Z0-9_]{1,9})-\d+\b/.exec(raw);
  if (key) out.key = key[1];
  return out;
}
function parseNotionId(raw: string): string {
  const t = raw.trim();
  const m = /(?<![0-9a-fA-F])([0-9a-fA-F]{32})(?![0-9a-fA-F])/.exec(t);
  if (m) return m[1].toLowerCase();
  const u = /([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/.exec(t);
  return u ? u[1].replace(/-/g, '').toLowerCase() : t;
}

const PROVIDERS: Record<Provider, { name: string; gives: string; time: string }> = {
  jira: { name: 'Jira', gives: 'Creates one Epic per approved theme with its user stories, acceptance criteria and the customer feedback behind each story.', time: '≈ 3 min' },
  notion: { name: 'Notion', gives: 'Creates a page for each approved PRD (plus its Why-Build doc and the conflict report) in your Notion database.', time: '≈ 3 min' },
  slack: { name: 'Slack', gives: 'Posts a short summary message to a channel after items are published.', time: '≈ 1 min' },
};

export default function ConnectionsPage({ params }: { params: { id: string } }) {
  const router = useRouter();
  const toast = useToast();
  const confirm = useConfirm();
  const projectId = params.id;

  const [name, setName] = useState('');
  const [saved, setSaved] = useState<Record<Provider, any>>({ jira: null, notion: null, slack: null });
  const [open, setOpen] = useState<Provider | null>(null);
  const [loading, setLoading] = useState(true);

  const [f, setF] = useState({
    jiraLink: '', jiraUrl: '', jiraEmail: '', jiraToken: '', jiraKey: '',
    notionToken: '', notionDb: '', slackHook: '',
  });
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));
  const [show, setShow] = useState(false);
  const [tests, setTests] = useState<Record<string, TestResult>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await apiJson(`/api/backend/api/projects/${projectId}/integrations`);
      setSaved({ jira: d.jira || null, notion: d.notion || null, slack: d.slack || null });
      setF((p) => ({
        ...p,
        jiraUrl: d.jira?.url || p.jiraUrl, jiraEmail: d.jira?.email || p.jiraEmail, jiraToken: d.jira?.token || '',
        jiraKey: d.jira?.project_key || p.jiraKey, notionToken: d.notion?.token || '', notionDb: d.notion?.database_id || p.notionDb,
        slackHook: d.slack?.webhook_url || '',
      }));
    } catch (e: any) {
      if (e?.status === 404) router.replace('/projects');
      else toast('error', errorMessage(e, 'Could not load your connections.'));
    } finally {
      setLoading(false);
    }
  }, [projectId, router, toast]);

  useEffect(() => {
    try {
      const p = JSON.parse(localStorage.getItem('agentopm_projects') || '[]').find((x: any) => x.id === projectId);
      if (p) setName(p.name);
    } catch { /* ignore */ }
    load();
  }, [load, projectId]);

  const payload = (p: Provider) =>
    p === 'jira' ? { url: f.jiraUrl, email: f.jiraEmail, token: f.jiraToken, project_key: f.jiraKey.toUpperCase() }
    : p === 'notion' ? { token: f.notionToken, database_id: parseNotionId(f.notionDb) }
    : { webhook_url: f.slackHook };

  const ready = (p: Provider) =>
    p === 'jira' ? !!(f.jiraUrl && f.jiraEmail && f.jiraToken && f.jiraKey)
    : p === 'notion' ? !!(f.notionToken && f.notionDb)
    : !!f.slackHook;

  const runTest = async (p: Provider): Promise<TestResult> => {
    setTests((t) => ({ ...t, [p]: { loading: true } }));
    try {
      const d = await apiJson(`/api/backend/api/projects/${projectId}/integrations/test`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ provider: p, config: payload(p) }),
      });
      const r = { success: d.success, warning: d.warning, message: d.message };
      setTests((t) => ({ ...t, [p]: r }));
      return r;
    } catch (e) {
      const r = { success: false, message: errorMessage(e, 'The test could not be run.') };
      setTests((t) => ({ ...t, [p]: r }));
      return r;
    }
  };

  const save = async (p: Provider) => {
    setBusy(true);
    try {
      await apiJson(`/api/backend/api/projects/${projectId}/integrations`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ provider: p, config: payload(p) }),
      });
      toast('success', `${PROVIDERS[p].name} connected. Your secret is stored encrypted.`);
      setOpen(null);
      await load();
      try {
        const projects = JSON.parse(localStorage.getItem('agentopm_projects') || '[]');
        const i = projects.findIndex((x: any) => x.id === projectId);
        if (i >= 0) { projects[i].integrations = { ...(projects[i].integrations || {}), [p]: true }; localStorage.setItem('agentopm_projects', JSON.stringify(projects)); }
      } catch { /* ignore */ }
    } catch (e) {
      toast('error', errorMessage(e, 'Could not save. Nothing was changed.'));
    } finally {
      setBusy(false);
    }
  };

  /** Primary action: test first, save only if the test passed (warnings still allow saving). */
  const testAndSave = async (p: Provider) => {
    setBusy(true);
    const r = await runTest(p);
    setBusy(false);
    if (r.success) await save(p);
  };

  const disconnect = async (p: Provider) => {
    const ok = await confirm({
      title: `Disconnect ${PROVIDERS[p].name}?`, tone: 'danger', confirmLabel: 'Disconnect',
      message: <>AgentoPM will forget the saved credentials and stop publishing to {PROVIDERS[p].name}. Things already published stay there.</>,
    });
    if (!ok) return;
    const res = await apiFetch(`/api/backend/api/projects/${projectId}/integrations/${p}`, { method: 'DELETE' });
    if (!res.ok) { toast('error', 'Could not disconnect. Nothing was changed.'); return; }
    setF((x) => p === 'jira' ? { ...x, jiraUrl: '', jiraEmail: '', jiraToken: '', jiraKey: '', jiraLink: '' }
      : p === 'notion' ? { ...x, notionToken: '', notionDb: '' } : { ...x, slackHook: '' });
    setTests((t) => ({ ...t, [p]: {} }));
    toast('success', `${PROVIDERS[p].name} disconnected.`);
    load();
  };

  const secretType = show ? 'text' : 'password';
  const keepHint = (has: boolean) => has ? 'Saved and hidden. Leave as is to keep it, or paste a new one.' : '';

  const Step = ({ n, children }: { n: number; children: React.ReactNode }) => (
    <li className="flex gap-3">
      <span className="w-6 h-6 shrink-0 rounded-full bg-accent/25 text-indigo-200 text-xs font-bold flex items-center justify-center mt-0.5" aria-hidden>{n}</span>
      <span className="text-sm text-slate-200 leading-relaxed">{children}</span>
    </li>
  );
  const Ext = ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-indigo-300 underline hover:text-indigo-200 inline-flex items-center gap-1">{children}<ExternalLink className="w-3 h-3" aria-hidden /></a>
  );

  const TestBox = ({ p }: { p: Provider }) => {
    const t = tests[p];
    if (!t || (!t.loading && !t.message)) return null;
    if (t.loading) return <div role="status" className="text-sm text-slate-300 flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Checking with {PROVIDERS[p].name}…</div>;
    const tone = !t.success ? 'border-rose-500/50 bg-rose-950/40 text-rose-100' : t.warning ? 'border-amber-500/50 bg-amber-950/40 text-amber-100' : 'border-emerald-500/50 bg-emerald-950/30 text-emerald-100';
    const Icon = !t.success ? XCircle : t.warning ? AlertTriangle : CheckCircle2;
    return (
      <div role={t.success ? 'status' : 'alert'} className={`rounded-lg border p-3 text-sm flex gap-2 ${tone}`}>
        <Icon className="w-5 h-5 shrink-0" aria-hidden /> <span>{t.message}</span>
      </div>
    );
  };

  const Actions = ({ p }: { p: Provider }) => (
    <div className="flex flex-wrap items-center gap-2 pt-2">
      <button type="button" className="btn btn-primary" disabled={!ready(p) || busy} onClick={() => testAndSave(p)}>
        {busy ? <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Working…</> : <><Plug className="w-4 h-4" aria-hidden /> Test and connect</>}
      </button>
      <button type="button" className="btn btn-ghost" disabled={!ready(p) || busy} onClick={() => runTest(p)}>Only test</button>
      {saved[p] && <button type="button" className="btn btn-ghost text-rose-300" onClick={() => disconnect(p)}>Disconnect</button>}
    </div>
  );

  const card = (p: Provider, children: React.ReactNode) => {
    const isOpen = open === p;
    const connected = !!saved[p];
    return (
      <section className="card overflow-hidden">
        <button type="button" onClick={() => setOpen(isOpen ? null : p)} aria-expanded={isOpen} className="w-full text-left p-5 flex items-start gap-4 hover:bg-slate-900/40">
          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-white">{PROVIDERS[p].name}</h2>
              <span className={`px-2 py-0.5 rounded border text-xs font-semibold ${connected ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200' : 'bg-slate-800 border-border text-slate-300'}`}>
                {connected ? '✓ Connected' : 'Not connected'}
              </span>
              <span className="text-xs text-slate-400">{PROVIDERS[p].time}</span>
            </div>
            <p className="text-sm text-slate-300 mt-1">{PROVIDERS[p].gives}</p>
          </div>
          <span className="btn btn-ghost btn-sm shrink-0" aria-hidden>{connected ? 'Edit' : 'Set up'} {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}</span>
        </button>
        {isOpen && <div className="p-5 pt-0 space-y-5 border-t border-border">{children}</div>}
      </section>
    );
  };

  if (loading) return <div className="card p-12 text-center text-slate-300" role="status"><Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-accent" aria-hidden /> Loading…</div>;

  const anyConnected = Object.values(saved).some(Boolean);

  return (
    <div className="space-y-6 max-w-3xl">
      <Link href="/projects" className="inline-flex items-center gap-2 text-sm text-slate-300 hover:text-white"><ArrowLeft className="w-4 h-4" aria-hidden /> Back to workspaces</Link>

      <header className="card p-6 space-y-2">
        <h1 className="text-2xl font-bold text-white">Connect your tools{name ? ` · ${name}` : ''}</h1>
        <p className="text-sm text-slate-300">
          This is <strong>optional</strong>. Without it, every PRD and ticket stays saved here in AgentoPM. Connect a tool and the items you <strong>approve</strong> on the review page are sent there. Nothing is ever sent without your approval.
        </p>
        <div className="flex flex-wrap gap-2 pt-1" aria-label="Connection status">
          {(['jira', 'notion', 'slack'] as Provider[]).map((p) => (
            <span key={p} className={`px-2.5 py-1 rounded-md border text-sm ${saved[p] ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200' : 'bg-slate-900 border-border text-slate-400'}`}>
              {PROVIDERS[p].name}: {saved[p] ? 'connected' : 'not connected'}
            </span>
          ))}
        </div>
        {!anyConnected && <p className="text-sm text-amber-200">Nothing is connected yet, so approved items will only be saved in AgentoPM. Start with Jira or Notion below.</p>}
        <label className="inline-flex items-center gap-2 text-sm text-slate-300 pt-1 cursor-pointer">
          <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} /> {show ? <Eye className="w-4 h-4" aria-hidden /> : <EyeOff className="w-4 h-4" aria-hidden />} Show what I type (hide secrets by default)
        </label>
      </header>

      {/* ------------------------------------------------------------------ Jira */}
      {card('jira', <>
        <ol className="space-y-3 pt-4">
          <Step n={1}>Open your Jira and make sure you have a project (a Scrum or Kanban project works; it needs the <em>Epic</em> and <em>Story</em> issue types).</Step>
          <Step n={2}>Create an API token: <Ext href="https://id.atlassian.com/manage-profile/security/api-tokens">id.atlassian.com → Security → API tokens</Ext> → <em>Create API token</em> → copy it.</Step>
          <Step n={3}>Paste <strong>any link from your Jira board</strong> below and we'll fill in the site and project key for you.</Step>
        </ol>
        <div className="space-y-4">
          <div>
            <label htmlFor="jl" className="label">Paste a link from your Jira <span className="text-slate-400 font-normal">(optional shortcut)</span></label>
            <input id="jl" className="input" placeholder="https://yourteam.atlassian.net/jira/software/projects/KAN/boards/1"
              value={f.jiraLink} onChange={(e) => { set('jiraLink', e.target.value); const r = parseJiraLink(e.target.value); if (r.url) set('jiraUrl', r.url); if (r.key) set('jiraKey', r.key); }} />
          </div>
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="ju" className="label">Jira site address</label>
              <input id="ju" className="input" placeholder="https://yourteam.atlassian.net" value={f.jiraUrl} onChange={(e) => set('jiraUrl', e.target.value)} autoComplete="off" />
            </div>
            <div>
              <label htmlFor="jk" className="label">Project key</label>
              <input id="jk" className="input uppercase" placeholder="KAN" value={f.jiraKey} onChange={(e) => set('jiraKey', e.target.value)} autoComplete="off" aria-describedby="jk-h" />
              <p id="jk-h" className="hint">The short code before the number in a ticket, e.g. <strong>KAN</strong> in KAN-12.</p>
            </div>
            <div>
              <label htmlFor="je" className="label">Your Atlassian email</label>
              <input id="je" type="email" className="input" placeholder="you@company.com" value={f.jiraEmail} onChange={(e) => set('jiraEmail', e.target.value)} autoComplete="off" />
            </div>
            <div>
              <label htmlFor="jt" className="label">API token</label>
              <input id="jt" type={secretType} className="input" value={f.jiraToken} onChange={(e) => set('jiraToken', e.target.value)} autoComplete="new-password" aria-describedby="jt-h" />
              <p id="jt-h" className="hint">{keepHint(!!saved.jira) || 'Stored encrypted. You will not be able to read it again.'}</p>
            </div>
          </div>
          <TestBox p="jira" />
          <Actions p="jira" />
        </div>
      </>)}

      {/* ---------------------------------------------------------------- Notion */}
      {card('notion', <>
        <ol className="space-y-3 pt-4">
          <Step n={1}>Create an integration: <Ext href="https://www.notion.so/my-integrations">notion.so/my-integrations</Ext> → <em>New integration</em> → copy the <strong>Internal Integration Secret</strong>.</Step>
          <Step n={2}>In Notion create a <strong>database</strong> (a table page) for your PRDs. Keep its title column named <strong>Name</strong>.</Step>
          <Step n={3}><strong>Important:</strong> open that database → <em>⋯ menu → Connections → add your integration</em>. Without this Notion says the database doesn't exist.</Step>
          <Step n={4}>Copy the database link (browser address bar) and paste it below. We'll find the ID.</Step>
        </ol>
        <div className="space-y-4">
          <div>
            <label htmlFor="nt" className="label">Integration secret</label>
            <input id="nt" type={secretType} className="input" placeholder="ntn_… or secret_…" value={f.notionToken} onChange={(e) => set('notionToken', e.target.value)} autoComplete="new-password" aria-describedby="nt-h" />
            <p id="nt-h" className="hint">{keepHint(!!saved.notion) || 'Stored encrypted. You will not be able to read it again.'}</p>
          </div>
          <div>
            <label htmlFor="nd" className="label">Database link or ID</label>
            <input id="nd" className="input" placeholder="https://www.notion.so/…/1a2b3c…?v=…" value={f.notionDb} onChange={(e) => set('notionDb', e.target.value)} autoComplete="off" aria-describedby="nd-h" />
            <p id="nd-h" className="hint">{f.notionDb && /^[0-9a-f]{32}$/.test(parseNotionId(f.notionDb)) ? `Found database ID: ${parseNotionId(f.notionDb)}` : 'Paste the full link; the 32-character ID is picked out automatically.'}</p>
          </div>
          <TestBox p="notion" />
          <Actions p="notion" />
        </div>
      </>)}

      {/* ----------------------------------------------------------------- Slack */}
      {card('slack', <>
        <ol className="space-y-3 pt-4">
          <Step n={1}>Create an <strong>Incoming Webhook</strong>: <Ext href="https://api.slack.com/messaging/webhooks">api.slack.com/messaging/webhooks</Ext> → create an app → <em>Incoming Webhooks</em> → <em>Add New Webhook to Workspace</em> → pick the channel.</Step>
          <Step n={2}>Copy the webhook URL (it starts with <code className="text-amber-300">https://hooks.slack.com/</code>) and paste it below.</Step>
        </ol>
        <div className="space-y-4">
          <div>
            <label htmlFor="sh" className="label">Webhook URL</label>
            <input id="sh" type={secretType} className="input" placeholder="https://hooks.slack.com/services/…" value={f.slackHook} onChange={(e) => set('slackHook', e.target.value)} autoComplete="new-password" aria-describedby="sh-h" />
            <p id="sh-h" className="hint">{keepHint(!!saved.slack) || 'Slack cannot be checked without posting a message, so we only check the format. The first real broadcast confirms delivery.'}</p>
          </div>
          <TestBox p="slack" />
          <Actions p="slack" />
        </div>
      </>)}

      <aside className="card p-5 text-sm text-slate-300 space-y-1">
        <h2 className="font-semibold text-white">Good to know</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>Your secrets are encrypted in the database and are never sent back to your browser.</li>
          <li>Tip: try Jira in a <strong>test project</strong> first; published tickets can only be deleted in Jira.</li>
          <li>Connected tools only receive themes you <strong>Approve</strong>. Rejected and “decide later” themes are never sent.</li>
        </ul>
      </aside>
    </div>
  );
}
