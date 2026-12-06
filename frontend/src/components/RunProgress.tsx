// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Step-by-step progress display for a running pipeline.
// WHY: Shows where the run is in plain language.
// WORKS WITH: lib/stages.ts.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import { CheckCircle2, Circle, Loader2, XCircle } from 'lucide-react';
import { PIPELINE_STEPS, stageIndex, stageLabel } from '@/lib/stages';

interface Props {
  stage?: string;
  status?: string;
  message?: string;
}

/** Shows where a run is in the 5-step pipeline (visibility of system status). */
export default function RunProgress({ stage, status, message }: Props) {
  const active = stageIndex(stage, status);
  const failed = status === 'error';

  return (
    <div className="card p-5 space-y-4" role="status" aria-live="polite">
      <ol className="flex flex-wrap gap-x-6 gap-y-3" aria-label="Pipeline progress">
        {PIPELINE_STEPS.map((step, i) => {
          const done = i < active;
          const current = i === active && !failed && status !== 'completed';
          const broken = i === active && failed;
          return (
            <li key={step.key} className="flex items-center gap-2 text-sm" aria-current={current ? 'step' : undefined}>
              {done ? (
                <CheckCircle2 className="w-5 h-5 text-emerald-400" aria-hidden />
              ) : broken ? (
                <XCircle className="w-5 h-5 text-rose-400" aria-hidden />
              ) : current ? (
                status === 'awaiting_review' ? (
                  <Circle className="w-5 h-5 text-amber-400 fill-amber-400/30" aria-hidden />
                ) : (
                  <Loader2 className="w-5 h-5 text-accent-light animate-spin" aria-hidden />
                )
              ) : (
                <Circle className="w-5 h-5 text-slate-600" aria-hidden />
              )}
              <span className={done || current || broken ? 'text-slate-100 font-semibold' : 'text-slate-400'}>
                {step.label}
                <span className="sr-only">{done ? ' (done)' : current ? ' (in progress)' : broken ? ' (failed)' : ' (waiting)'}</span>
              </span>
            </li>
          );
        })}
      </ol>
      <p className="text-sm text-slate-300">
        {failed ? 'The run stopped because of an error.' : message || stageLabel(stage) + '…'}
      </p>
    </div>
  );
}
