// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Plain-language definitions of terms.
// WHY: One place for consistent wording.
// WORKS WITH: InfoTip.tsx.
// ───────────────────────────────────────────────────────────────────────────────────────────────
import { ReactNode } from 'react';

/** Plain-language definitions shown in InfoTips. One place so wording stays consistent. */
export const GLOSSARY: Record<string, { title: string; body: ReactNode }> = {
  mentions: {
    title: 'Mentions',
    body: <>How many feedback items were grouped into this theme. It is a plain count of your rows. The same complaint repeated many times counts many times.</>,
  },
  distinct: {
    title: 'Distinct complaints',
    body: <>Near-identical feedback merged into one. “163 mentions, 48 distinct” means 163 rows but only about 48 different complaints. A theme made of one repeated complaint is weaker evidence than one with many different ones.</>,
  },
  priority: {
    title: 'Priority (0–10)',
    body: <>The final ranking score. It combines Reach, Impact, Confidence and Effort using the weights you chose (“What matters most”). Higher means build sooner.</>,
  },
  reach: {
    title: 'Reach (0–10)',
    body: <>How many customers are affected. 70% from this theme’s share of all feedback and 30% from the real number of users of the matching product feature (if your usage file has a <code>unique_users</code> column). It is a score, not a count, so it differs from “mentions”.</>,
  },
  impact: {
    title: 'Impact (0–10)',
    body: <>How badly it hurts. Mostly how critical the area is (the AI classifies it), plus how angry the wording is, plus the matching feature’s real <code>error_rate</code> from your usage file when available.</>,
  },
  confidence: {
    title: 'Confidence (%)',
    body: <>How much to trust the theme. Higher when there are many <em>distinct</em> complaints, when the theme is tightly about one thing, when usage data backs it up, and when several data sources agree. A theme of one repeated complaint scores low.</>,
  },
  effort: {
    title: 'Effort (1–10)',
    body: <>Estimated cost to fix (1 easy, 10 hard). At first a rough guess from the type and breadth of the theme. Once the AI has written stories with story points, it is replaced by <strong>1 + ½ × total story points</strong> and the backlog is re-ranked (“estimated from stories”).</>,
  },
  usage: {
    title: 'Usage compared with your other features',
    body: <>Compares the matching feature’s usage with the <em>typical (median)</em> feature in your usage file. “Below average” does not mean unimportant; it only means that feature has fewer events than a typical one.</>,
  },
  coherence: {
    title: 'Theme coherence',
    body: <>How tightly the feedback in a theme is about one thing (0–100%). Low coherence means the theme mixes several problems; treat its PRD as broad.</>,
  },
  storypoints: {
    title: 'Story points',
    body: <>Only estimated when you upload an architecture document. The AI rates each story 1–3 on four factors against that document; code converts the total to points. A planning starting point, not a commitment.</>,
  },
  weights: {
    title: 'What the weights mean',
    body: <>Each criterion gets a percentage showing how much it counts in the ranking. They always add up to 100%. They come from your answers: the more often you say a criterion matters more, the higher its share.</>,
  },
  consistency: {
    title: 'Consistency',
    body: <>Checks your answers don’t contradict each other (for example A &gt; B, B &gt; C but C &gt; A). Under 10% is fine. Above that, revisit the sliders.</>,
  },
  ahp: {
    title: 'Why six comparisons?',
    body: <>Four criteria have 6 pairs (Reach–Impact, Reach–Confidence, Reach–Effort, Impact–Confidence, Impact–Effort, Confidence–Effort). Comparing each pair once is how the method (AHP) turns opinions into weights. Slide toward the side that matters more; the middle means equal.</>,
  },
};
