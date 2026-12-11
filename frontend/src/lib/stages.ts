// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Plain names for the pipeline stages.
// WHY: Users see 'Finding themes', not 'stage2_analysis'.
// WORKS WITH: RunProgress, Header.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/** Plain-language names for pipeline stages (Nielsen #2: speak the user's language). */

export const STAGE_LABELS: Record<string, string> = {
  stage1_ingestion: 'Reading your files',
  stage1_complete: 'Reading your files',
  stage2_analysis: 'Finding themes in the feedback',
  stage2_complete: 'Finding themes in the feedback',
  stage3_synthesis: 'Writing PRDs and tickets',
  stage3_complete: 'Writing PRDs and tickets',
  stage4_awaiting_review: 'Waiting for your review',
  stage4_complete: 'Review received',
  stage5_publishing: 'Publishing approved items',
  stage5_complete: 'Finished',
  error: 'Stopped by an error',
};

export const PIPELINE_STEPS = [
  { key: 'stage1', label: 'Read files' },
  { key: 'stage2', label: 'Find themes' },
  { key: 'stage3', label: 'Write PRDs' },
  { key: 'stage4', label: 'Your review' },
  { key: 'stage5', label: 'Publish' },
] as const;

export function stageLabel(stage?: string): string {
  if (!stage) return 'Working';
  return STAGE_LABELS[stage] || 'Working';
}

/** 0-4 index of the active step, or 5 when everything is done. */
export function stageIndex(stage?: string, status?: string): number {
  if (status === 'completed') return 5;
  const m = /^stage(\d)/.exec(stage || '');
  return m ? Math.min(Number(m[1]) - 1, 4) : 0;
}

/** Notify layout components (header, sidebar) that localStorage-backed state changed in this tab. */
export function emitStateChange() {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('agentopm:state'));
}
