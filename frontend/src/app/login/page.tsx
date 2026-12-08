// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Sign-in / sign-up screen.
// WHY: Every other screen needs a login token.
// WORKS WITH: POST /api/auth/login|signup.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { AlertCircle, ArrowRight, Eye, EyeOff, Loader2, Lock, Mail, User, Zap } from 'lucide-react';
import { apiFetch, clearSession, errorMessage } from '@/lib/http';

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [isSignup, setIsSignup] = useState(false);
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [checking, setChecking] = useState(true);

  const expired = params.get('reason') === 'expired';

  // Already signed in? Verify the token with the server (a stale token must not skip the login).
  useEffect(() => {
    const token = localStorage.getItem('agentopm_token');
    if (!token) {
      setChecking(false);
      return;
    }
    apiFetch('/api/backend/api/auth/me')
      .then((res) => {
        if (res.ok) router.replace('/projects');
        else {
          clearSession();
          setChecking(false);
        }
      })
      .catch(() => setChecking(false));
  }, [router]);

  const passwordProblem = isSignup
    ? password.length < 8
      ? 'Use at least 8 characters.'
      : password === password.toLowerCase() || !/\d/.test(password)
      ? 'Mix upper and lower case letters and include a number.'
      : ''
    : '';

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (isSignup && passwordProblem) {
      setError(passwordProblem);
      return;
    }
    setIsLoading(true);
    setError('');

    const endpoint = isSignup ? '/api/backend/api/auth/signup' : '/api/backend/api/auth/login';
    const payload = isSignup ? { email, username, password } : { email, password };

    try {
      const res = await apiFetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
        setError(detail || 'Sign-in failed. Check your details and try again.');
        return;
      }

      // Start from a clean slate so no data from a previous account lingers in this browser.
      clearSession();
      localStorage.setItem('agentopm_token', data.token);
      localStorage.setItem('agentopm_user', JSON.stringify(data.user));
      const projects = (data.projects || []).map((p: any) => ({
        ...p,
        runs_count: 0,
        precedents_count: 0,
        last_status: 'New Workspace',
        integrations: { notion: false, jira: false, slack: false },
      }));
      localStorage.setItem('agentopm_projects', JSON.stringify(projects));
      if (projects[0]) localStorage.setItem('agentopm_active_project', JSON.stringify(projects[0]));
      router.push('/projects');
    } catch (err) {
      setError(errorMessage(err, 'Could not sign in.'));
    } finally {
      setIsLoading(false);
    }
  };

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-300" role="status">
        <Loader2 className="w-5 h-5 animate-spin mr-2" aria-hidden /> Checking your session…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md card p-8 shadow-2xl space-y-6">
        <div className="flex flex-col items-center text-center space-y-2">
          <div className="w-12 h-12 rounded-xl bg-accent/20 border border-accent/40 flex items-center justify-center" aria-hidden>
            <Zap className="w-6 h-6 text-accent fill-accent" />
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">AgentoPM</h1>
          <p className="text-sm text-slate-300">Turn customer feedback into reviewed, ready-to-build tickets.</p>
        </div>

        {expired && !error && (
          <div role="status" className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-950/30 p-3 text-sm text-amber-100">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden />
            Your session ended. Please sign in again.
          </div>
        )}

        <div role="tablist" aria-label="Sign in or create an account" className="grid grid-cols-2 gap-1 bg-slate-950 p-1 rounded-xl border border-border">
          {[
            { signup: false, label: 'Sign in' },
            { signup: true, label: 'Create account' },
          ].map((t) => (
            <button
              key={t.label}
              type="button"
              role="tab"
              aria-selected={isSignup === t.signup}
              onClick={() => { setIsSignup(t.signup); setError(''); }}
              className={`min-h-[40px] rounded-lg text-sm font-semibold transition ${
                isSignup === t.signup ? 'bg-card text-white border border-border-strong' : 'text-slate-300 hover:text-white'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {error && (
          <div role="alert" id="form-error" className="flex items-start gap-2 rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-sm text-rose-100">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0 text-rose-400" aria-hidden />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" aria-describedby={error ? 'form-error' : undefined}>
          {isSignup && (
            <div>
              <label htmlFor="username" className="label">Your name</label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-3.5" aria-hidden />
                <input
                  id="username" name="username" type="text" autoComplete="username"
                  value={username} onChange={(e) => setUsername(e.target.value)}
                  className="input pl-9" required minLength={2} maxLength={60}
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="email" className="label">Work email</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3.5" aria-hidden />
              <input
                id="email" name="email" type="email" autoComplete="email"
                value={email} onChange={(e) => setEmail(e.target.value)}
                className="input pl-9" required placeholder="you@company.com"
              />
            </div>
          </div>

          <div>
            <label htmlFor="password" className="label">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3.5" aria-hidden />
              <input
                id="password" name="password" type={showPassword ? 'text' : 'password'}
                autoComplete={isSignup ? 'new-password' : 'current-password'}
                value={password} onChange={(e) => setPassword(e.target.value)}
                className="input pl-9 pr-11" required minLength={isSignup ? 8 : undefined}
                aria-describedby={isSignup ? 'password-hint' : undefined}
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-1 top-1 p-2 rounded-md text-slate-300 hover:text-white"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
              >
                {showPassword ? <EyeOff className="w-4 h-4" aria-hidden /> : <Eye className="w-4 h-4" aria-hidden />}
              </button>
            </div>
            {isSignup && (
              <p id="password-hint" className={`hint ${password && passwordProblem ? 'text-amber-300' : ''}`}>
                {password && passwordProblem ? passwordProblem : 'At least 8 characters, with upper and lower case letters and a number.'}
              </p>
            )}
          </div>

          <button type="submit" disabled={isLoading} className="btn btn-primary w-full">
            {isLoading ? (
              <><Loader2 className="w-4 h-4 animate-spin" aria-hidden /> {isSignup ? 'Creating account…' : 'Signing in…'}</>
            ) : (
              <>{isSignup ? 'Create account' : 'Sign in'} <ArrowRight className="w-4 h-4" aria-hidden /></>
            )}
          </button>
        </form>

        <p className="pt-2 border-t border-border text-center text-xs text-slate-400">
          Each workspace is private to your account. Nothing is published to Jira, Notion or Slack until you approve it.
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() {
  // useSearchParams requires a Suspense boundary in the Next.js App Router
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
