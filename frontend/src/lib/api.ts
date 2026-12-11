// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Typed helpers for the pipeline endpoints.
// WHY: Real data or a real error: never fake demo data.
// WORKS WITH: lib/http.ts.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/**
 * api.ts — typed helpers for the pipeline endpoints.
 *
 * Previously this file silently returned hard-coded DEMO data whenever the backend failed,
 * which made the UI display fake "successful" runs, reviews and AHP weights while the server
 * was down. Every function here now either returns real server data or throws an ApiError
 * that the caller shows to the user.
 */

import { PipelineRun } from './types';
import { apiJson } from './http';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || '/api/backend';

export async function fetchPipelineStatus(runId: string): Promise<PipelineRun> {
  return apiJson<PipelineRun>(`${API_BASE}/pipeline/status/${encodeURIComponent(runId)}`);
}

export async function submitReviewDecision(
  runId: string,
  decision: 'approved' | 'rejected',
  decisions?: Record<string, 'APPROVED' | 'REJECTED' | 'DEFERRED'>
) {
  return apiJson(`${API_BASE}/pipeline/review/${encodeURIComponent(runId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, decisions }),
  });
}

export async function calculateAHPWeights(
  matrix?: import('./types').AHPMatrixInput
): Promise<import('./types').AHPWeights> {
  return apiJson(`${API_BASE}/pipeline/ahp/calculate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(matrix || {}),
  });
}

export async function reprioritizeWithAHP(runId: string, matrix: import('./types').AHPMatrixInput) {
  return apiJson(`${API_BASE}/pipeline/ahp/prioritize/${encodeURIComponent(runId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(matrix),
  });
}
