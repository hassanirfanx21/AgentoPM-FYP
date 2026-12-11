// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: The one place the UI talks to the backend; attaches the login token and handles expiry.
// WHY: Auth and error handling are not repeated in every page.
// WORKS WITH: Every page and component.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/**
 * http.ts — the single place the UI talks to the backend.
 *
 *  - Attaches the Bearer token to every request (the backend rejects anonymous calls).
 *  - On 401 the session is cleared and the user is sent to /login with a clear reason,
 *    instead of every page failing in its own confusing way.
 *  - Never fabricates data: failures surface as `ApiError` with a human-readable message.
 */

export const SESSION_KEYS = [
  'agentopm_token',
  'agentopm_user',
  'agentopm_projects',
  'agentopm_active_project',
  'agentopm_active_run_id',
] as const;

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem('agentopm_token');
  } catch {
    return null;
  }
}

export function clearSession() {
  try {
    // Remove EVERYTHING we cached (run ids, backlogs, PRD copies...) so the next person who
    // signs in on a shared browser can never see the previous user's data.
    SESSION_KEYS.forEach((k) => localStorage.removeItem(k));
    Object.keys(localStorage)
      .filter((k) => k.startsWith('agentopm_'))
      .forEach((k) => localStorage.removeItem(k));
  } catch {
    /* storage unavailable */
  }
}

const PUBLIC_PATHS = ['/api/auth/login', '/api/auth/signup'];

/** fetch() + auth header + session-expiry handling. Same signature as fetch. */
export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  const token = getToken();
  if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);

  const res = await fetch(input, { ...init, headers });

  const isPublic = PUBLIC_PATHS.some((p) => input.includes(p));
  if (res.status === 401 && !isPublic && typeof window !== 'undefined') {
    clearSession();
    if (window.location.pathname !== '/login') {
      window.location.assign('/login?reason=expired');
    }
  }
  return res;
}

/** Turn a failed Response into an ApiError carrying the backend's `detail` message. */
export async function toApiError(res: Response, fallback = 'Something went wrong'): Promise<ApiError> {
  let message = fallback;
  try {
    const body = await res.json();
    if (typeof body?.detail === 'string') message = body.detail;
    else if (Array.isArray(body?.detail) && body.detail[0]?.msg) message = String(body.detail[0].msg);
  } catch {
    /* non-JSON error body */
  }
  if (res.status === 429) message = message || 'Too many requests — please wait a moment.';
  return new ApiError(message, res.status);
}

/** apiFetch + JSON + throw on !ok. */
export async function apiJson<T = any>(input: string, init: RequestInit = {}): Promise<T> {
  const res = await apiFetch(input, init);
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

/** Friendly text for any thrown value (network errors included). */
export function errorMessage(e: unknown, fallback = 'Something went wrong'): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof TypeError) return 'Cannot reach the server. Check that the backend is running and try again.';
  return fallback;
}
