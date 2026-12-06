// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: One shared poller per run instead of one per component.
// WHY: Cut about one request per second down to one per run.
// WORKS WITH: Header, dashboard, PRD and review pages.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/**
 * runStatusPoller.ts: ONE shared poller per run.
 *
 * Before, the Header and the dashboard each polled /pipeline/status on their own timers (and the PRD and review pages
 * added more), so a single open run produced about one request per second. Now every component subscribes here:
 *  - one in-flight request per run, whatever the number of subscribers,
 *  - 3 s while the run is processing, 10 s while the browser tab is hidden, and it stops once the run is no longer running,
 *  - the last result is replayed to a new subscriber immediately (no extra request for a fresh component).
 */
import { apiFetch } from './http';

export type RunStatusPayload = Record<string, any>;
type Listener = (data: RunStatusPayload | null, error: 'not_found' | 'network' | null) => void;

interface Channel {
  listeners: Set<Listener>;
  timer: ReturnType<typeof setTimeout> | null;
  last: RunStatusPayload | null;
  inFlight: boolean;
}

const channels = new Map<string, Channel>();
const ACTIVE = new Set(['running', 'resuming']);

function delayFor(): number {
  return typeof document !== 'undefined' && document.hidden ? 10000 : 3000;
}

async function tick(runId: string, ch: Channel) {
  if (ch.inFlight || ch.listeners.size === 0) return;
  ch.inFlight = true;
  let again = false;
  try {
    const res = await apiFetch(`/api/backend/pipeline/status/${encodeURIComponent(runId)}`);
    if (res.status === 404) {
      ch.listeners.forEach((l) => l(null, 'not_found'));
    } else if (res.ok) {
      const data = await res.json();
      ch.last = data;
      ch.listeners.forEach((l) => l(data, null));
      again = ACTIVE.has(data.status);
    } else {
      throw new Error('status');
    }
  } catch {
    ch.listeners.forEach((l) => l(ch.last, 'network'));
    again = true;                       // transient: keep trying, slowly
  } finally {
    ch.inFlight = false;
  }
  if (again && ch.listeners.size > 0) ch.timer = setTimeout(() => tick(runId, ch), delayFor());
}

/** Subscribe to a run's status. Returns an unsubscribe function. */
export function subscribeRunStatus(runId: string, listener: Listener): () => void {
  let ch = channels.get(runId);
  if (!ch) {
    ch = { listeners: new Set(), timer: null, last: null, inFlight: false };
    channels.set(runId, ch);
  }
  ch.listeners.add(listener);
  if (ch.last) listener(ch.last, null);          // replay: a new component needs no extra request
  if (!ch.timer && !ch.inFlight) void tick(runId, ch);
  const channel = ch;
  return () => {
    channel.listeners.delete(listener);
    if (channel.listeners.size === 0) {
      if (channel.timer) clearTimeout(channel.timer);
      channels.delete(runId);
    }
  };
}
