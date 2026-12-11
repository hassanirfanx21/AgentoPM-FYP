// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: A small '?' tooltip.
// WHY: Explains jargon in plain words.
// WORKS WITH: lib/glossary.tsx.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { ReactNode, useEffect, useId, useRef, useState } from 'react';
import { Info } from 'lucide-react';

/**
 * InfoTip: a small "?" button that opens a plain-language explanation (Nielsen #10: help and
 * documentation, in context). Keyboard accessible: Enter/Space opens, Escape or an outside click
 * closes, and the explanation is exposed to screen readers via aria-describedby.
 */
export default function InfoTip({ title, children, label }: { title: string; children: ReactNode; label?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  return (
    <span ref={root} className="relative inline-flex align-middle">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        aria-label={label || `What does “${title}” mean?`}
        className="ml-1 w-5 h-5 inline-flex items-center justify-center rounded-full text-indigo-300 hover:text-white hover:bg-slate-700"
      >
        <Info className="w-4 h-4" aria-hidden />
      </button>
      {open && (
        <span
          id={id}
          role="note"
          className="absolute z-50 left-0 top-7 w-72 max-w-[80vw] rounded-lg border border-border-strong bg-slate-900 p-3 text-left text-sm font-normal leading-snug text-slate-200 shadow-2xl"
        >
          <strong className="block text-white mb-1">{title}</strong>
          {children}
        </span>
      )}
    </span>
  );
}
