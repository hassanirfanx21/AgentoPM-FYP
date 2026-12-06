// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: TypeScript types mirroring the backend data shapes.
// WHY: Catches mismatches at compile time.
// WORKS WITH: All pages.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/**
 * types.ts — Frontend Data Types & FYDP-I Pipeline Contracts
 * ==============================================================================
 * Lead Owner: Muneeb Rifaq (Frontend/HCI Lead)
 * Subsystem: Web Client Type System
 * Alignment: AgentoPM FYDP-I Proposal (Oct 2026)
 * ==============================================================================
 */

export type MatrixAction = 'URGENT_FIX' | 'ADOPTION_BLOCKER' | 'KEEP' | 'LOW_PRIORITY' | 'GROWTH';
export type BusinessImpact = 'CORE_WORKFLOW' | 'GROWTH' | 'NICE_TO_HAVE' | 'INTERNAL_DEV';
export type ConfidenceLevel = 'HIGH' | 'MODERATE' | 'LOW';

export interface AHPWeights {
  reach_weight: number;
  impact_weight: number;
  confidence_weight: number;
  effort_weight: number;
  lambda_max: number;
  consistency_index: number;
  consistency_ratio: number;
  is_consistent: boolean;
  consistency_warning?: string;
}

export interface AHPMatrixInput {
  reach_vs_impact: number;
  reach_vs_confidence: number;
  reach_vs_effort: number;
  impact_vs_confidence: number;
  impact_vs_effort: number;
  confidence_vs_effort: number;
}

export interface ClusterItem {
  id: number;
  cluster_id?: number;
  theme?: string;
  theme_name?: string;
  priority_score: number;
  mention_count: number;
  matrix_action?: MatrixAction;
  business_impact: BusinessImpact;
  usage_label: string;
  keywords: string[];
  description?: string;
  // RICE & AHP Prioritization
  reach_score?: number;
  impact_score?: number;
  confidence_score?: number;
  effort_score?: number;
  base_rice_score?: number;
  ahp_priority_score?: number;
}

export interface StoryItem {
  summary: string;
  acceptance_criteria?: string[];
  time_estimate?: string;
  story_points?: number;
}

export interface TicketItem {
  epic_summary: string;
  epic_priority: 'High' | 'Medium' | 'Low';
  stories: StoryItem[];
}

export interface PRDItem {
  cluster_id: number;
  cluster_theme: string;
  priority_score: number;
  problem_statement: string;
  goals: string[];
  proposed_solution: string;
  evidence_quotes: string[];
  precedent_alert?: string;
  full_text: string;
}

export interface ConflictItem {
  prd_a: string;
  prd_b: string;
  description: string;
  resolution: string;
}

export interface ConflictReport {
  has_conflicts: boolean;
  summary: string;
  conflicts: ConflictItem[];
}

export interface PrecedentItem {
  id: string;
  theme_name: string;
  summary: string;
  status: 'APPROVED' | 'REJECTED' | 'DEFERRED' | 'SHIPPED';
  decision_reason: string;
  run_id: string;
  created_at: string;
  mention_count_at_decision: number;
  priority_score_at_decision: number;
}

export interface PipelineRun {
  run_id: string;
  status: 'running' | 'awaiting_review' | 'resuming' | 'completed' | 'error';
  stage: string;
  prds?: PRDItem[];
  tickets?: TicketItem[];
  ranked_backlog?: ClusterItem[];
  conflict_report?: ConflictReport;
  ahp_weights?: AHPWeights;
  whybuild_docs?: { cluster_id: number; content: string }[];
  warnings?: string[];
  stage_message?: string;
  output_result?: any;
  total_feedback_items?: number;
  error?: string;
}
