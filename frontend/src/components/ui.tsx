// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Shared UI pieces: toast messages, confirm dialog, empty states.
// WHY: Consistent, non-blocking feedback.
// WORKS WITH: Used across pages.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

/**
 * ui.tsx — shared interaction primitives (HCI).
 *
 *  - useToast():   non-blocking status feedback (Nielsen #1 visibility of system status).
 *                  Errors use role="alert"; everything else is announced politely.
 *  - useConfirm(): accessible confirmation for destructive / outward-facing actions
 *                  (Nielsen #3 user control, #5 error prevention). The *safe* button has
 *                  initial focus, Escape cancels, Tab is trapped, focus is restored.
 */

import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';

type ToastKind = 'success' | 'error' | 'info' | 'warning';
interface ToastItem { id: number; kind: ToastKind; message: string }

interface ConfirmOptions {
  title: string;
  message: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  /** "danger" gives the destructive styling and focuses Cancel first. */
  tone?: 'danger' | 'primary';
}

interface UIContextValue {
  toast: (kind: ToastKind, message: string) => void;
  confirm: (options: ConfirmOptions) => Promise<boolean>;
}

const UIContext = createContext<UIContextValue | null>(null);

export function useUI(): UIContextValue {
  const ctx = useContext(UIContext);
  if (!ctx) throw new Error('useUI must be used inside <UIProvider>');
  return ctx;
}
export const useToast = () => useUI().toast;
export const useConfirm = () => useUI().confirm;

const TOAST_STYLE: Record<ToastKind, { box: string; icon: ReactNode }> = {
  success: { box: 'border-emerald-500/50 bg-emerald-950/90 text-emerald-100', icon: <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" aria-hidden /> },
  error: { box: 'border-rose-500/50 bg-rose-950/90 text-rose-100', icon: <XCircle className="w-5 h-5 text-rose-400 shrink-0" aria-hidden /> },
  warning: { box: 'border-amber-500/50 bg-amber-950/90 text-amber-100', icon: <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" aria-hidden /> },
  info: { box: 'border-indigo-500/50 bg-slate-900/95 text-slate-100', icon: <Info className="w-5 h-5 text-indigo-400 shrink-0" aria-hidden /> },
};

export function UIProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const idRef = useRef(0);

  const toast = useCallback((kind: ToastKind, message: string) => {
    const id = ++idRef.current;
    setToasts((t) => [...t.slice(-3), { id, kind, message }]);
    // Errors stay longer so they can be read; success disappears quickly.
    const ms = kind === 'error' ? 9000 : kind === 'warning' ? 7000 : 4500;
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), ms);
  }, []);

  const [dialog, setDialog] = useState<(ConfirmOptions & { resolve: (v: boolean) => void }) | null>(null);
  const confirm = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setDialog({ ...options, resolve })),
    []
  );
  const close = (result: boolean) => {
    dialog?.resolve(result);
    setDialog(null);
  };

  return (
    <UIContext.Provider value={{ toast, confirm }}>
      {children}

      <div className="fixed bottom-4 right-4 z-[70] flex flex-col gap-2 w-[min(92vw,26rem)] print:hidden" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            role={t.kind === 'error' ? 'alert' : 'status'}
            className={`flex items-start gap-3 rounded-lg border px-4 py-3 text-sm shadow-xl backdrop-blur ${TOAST_STYLE[t.kind].box}`}
          >
            {TOAST_STYLE[t.kind].icon}
            <p className="flex-1 leading-snug">{t.message}</p>
            <button
              type="button"
              onClick={() => setToasts((x) => x.filter((i) => i.id !== t.id))}
              className="p-1 -m-1 rounded text-slate-300 hover:text-white"
              aria-label="Dismiss notification"
            >
              <X className="w-4 h-4" aria-hidden />
            </button>
          </div>
        ))}
      </div>

      {dialog && <ConfirmDialog {...dialog} onClose={close} />}
    </UIContext.Provider>
  );
}

function ConfirmDialog({
  title, message, confirmLabel = 'Confirm', cancelLabel = 'Cancel', tone = 'primary', onClose,
}: ConfirmOptions & { onClose: (result: boolean) => void }) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    returnFocus.current = document.activeElement as HTMLElement | null;
    // Safe default: destructive dialogs start on Cancel so Enter can't delete by accident.
    (tone === 'danger' ? cancelRef : confirmRef).current?.focus();
    return () => returnFocus.current?.focus?.();
  }, [tone]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { e.stopPropagation(); onClose(false); }
    if (e.key === 'Tab') {
      const first = cancelRef.current, last = confirmRef.current;
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    }
  };

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4 bg-black/70" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(false); }}>
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        aria-describedby="confirm-desc"
        onKeyDown={onKeyDown}
        className="w-full max-w-md rounded-xl border border-border-strong bg-card p-6 shadow-2xl space-y-4"
      >
        <h2 id="confirm-title" className="text-lg font-bold text-white">{title}</h2>
        <div id="confirm-desc" className="text-sm text-slate-300 leading-relaxed">{message}</div>
        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2">
          <button ref={cancelRef} type="button" className="btn btn-ghost" onClick={() => onClose(false)}>
            {cancelLabel}
          </button>
          <button ref={confirmRef} type="button" className={tone === 'danger' ? 'btn btn-danger' : 'btn btn-primary'} onClick={() => onClose(true)}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
