// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Turns internal labels (URGENT_FIX...) into plain language.
// WHY: People should not see code names.
// WORKS WITH: Used by pages.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/** Turns internal enum values into plain language for the UI. */

const USAGE_LABELS: Record<string, string> = {
  URGENT_FIX: 'Many complaints, above-average usage',
  REDESIGN_OR_CUT: 'Many complaints, below-average usage',
  KEEP: 'Few complaints, above-average usage',
  LOW_PRIORITY: 'Few complaints, below-average usage',
  URGENT_FIX_UNVERIFIED: 'Many complaints, no usage data',
  LOW_PRIORITY_UNVERIFIED: 'Few complaints, no usage data',
};

export function usageLabel(raw?: string): string {
  if (!raw || raw === 'Unknown') return '';
  return USAGE_LABELS[raw] || raw.replace(/_/g, ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}
