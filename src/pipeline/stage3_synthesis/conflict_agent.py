# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Looks at all PRDs together (one batched AI call) to find contradictions, shared-resource
#       clashes and overlapping scope, and adds precedent alerts.
# WHY: Two PRDs can look fine alone but contradict each other; a PM needs to see that before
#      approving.
# WORKS WITH: Called by stage3 node.py; shown on the frontend Conflicts page. A failed check is
#             shown as 'not checked', never as 'no conflicts'.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
conflict_agent.py — Stage 3D: Cross-PRD Conflict Detection

Analyzes ALL generated PRDs together to find:
1. Feature contradictions (e.g., simplify UI vs. add more options)
2. Resource competition (same team needed for multiple features)
3. Scope overlap (two PRDs addressing the same underlying problem)
4. Priority disagreements

Uses 1 batched LLM call across ALL PRDs (efficient).
Only generates a ConflictReport if actual conflicts are found.
"""

import json
import logging
from src.services.llm import get_llm
from src.prompts.conflict_detection import CONFLICT_DETECTION_PROMPT
from src.models.synthesis import ConflictReport, ConflictItem, GeneratedPRD

logger = logging.getLogger(__name__)


CONFLICT_ANALYSIS_FAILED = "⚠️ Conflict analysis could not be completed."


def detect_conflicts(prds: list[GeneratedPRD]) -> ConflictReport:
    """
    Analyze all PRDs for cross-feature conflicts.
    
    Args:
        prds: List of all generated PRDs
    
    Returns:
        ConflictReport (may have has_conflicts=False if none found)
    
    Cost: 1 LLM call total (~$0.02)
    """
    logger.info(f"  Checking {len(prds)} PRDs for conflicts...")
    
    # Check for historical precedents across PRDs
    precedent_prds = [p for p in prds if getattr(p, "precedent_alert", None)]
    
    if len(prds) < 2:
        logger.info("  Only 1 PRD — checking precedent alerts")
        if precedent_prds:
            conflicts = []
            precedent_notes = "🏛️ **HISTORICAL PRECEDENT ALERTS DETECTED**:\n"
            for p in precedent_prds:
                precedent_notes += f"• **{p.cluster_theme}**: Matches past historical decision record.\n"
                conflicts.append(ConflictItem(
                    prd_a_theme=p.cluster_theme,
                    prd_b_theme="Institutional Memory Precedent",
                    conflict_description=f"Feature '{p.cluster_theme}' matches past historical decision records. Rationale and user volume shifts must be audited.",
                    recommended_resolution="Re-evaluate prior decision rationale against current feedback volume before committing sprint engineering resources."
                ))
            return ConflictReport(
                has_conflicts=True,
                conflicts=conflicts,
                summary=precedent_notes
            )
        return ConflictReport(
            has_conflicts=False,
            summary="Only one PRD generated — no cross-feature conflicts possible."
        )
    
    # Create rich summaries of each PRD for deep conflict analysis
    from src.services.guardrails import neutralize_untrusted_text as _nt

    prd_summaries = []
    for i, prd in enumerate(prds, 1):
        stories = prd.user_stories if isinstance(prd.user_stories, str) else "\n".join(prd.user_stories)
        # PRD text is LLM output derived from untrusted feedback: neutralize before re-prompting
        summary = (
            f"PRD #{i}: {_nt(prd.cluster_theme, 200)}\n"
            f"  Priority: {prd.priority_score}/10\n"
            f"  Problem Statement: {_nt(prd.problem_statement, 500)}\n"
            f"  Goals & Objectives: {_nt(prd.goals, 300)}\n"
            f"  Proposed Solution: {_nt(prd.proposed_solution, 500)}\n"
            f"  User Stories & Workflow: {_nt(stories, 400)}\n"
            f"  Success Metrics: {_nt(prd.success_metrics, 250)}\n"
        )
        prd_summaries.append(summary)
    
    summaries_text = "\n".join(prd_summaries)
    
    llm = get_llm(json_mode=True, temperature=0.2)
    
    prompt = CONFLICT_DETECTION_PROMPT.format(
        num_prds=len(prds),
        prd_summaries=summaries_text
    )
    
    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        
        # Parse JSON
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        
        data = json.loads(content)
        
        conflicts = []
        for conflict_data in data.get("conflicts", []):
            conflict = ConflictItem(
                prd_a_theme=conflict_data.get("prd_a_theme", "Unknown"),
                prd_b_theme=conflict_data.get("prd_b_theme", "Unknown"),
                conflict_description=conflict_data.get("conflict_description", ""),
                recommended_resolution=conflict_data.get("recommended_resolution", "")
            )
            conflicts.append(conflict)
        
        report = ConflictReport(
            has_conflicts=data.get("has_conflicts", len(conflicts) > 0),
            conflicts=conflicts,
            summary=data.get("summary", "")
        )
        
        # Check for historical precedents across PRDs
        precedent_prds = [p for p in prds if getattr(p, "precedent_alert", None)]
        if precedent_prds:
            precedent_notes = "\n\n🏛️ **HISTORICAL PRECEDENT ALERTS DETECTED**:\n"
            for p in precedent_prds:
                precedent_notes += f"• **{p.cluster_theme}**: Matches past historical decision record.\n"
                conflicts.append(ConflictItem(
                    prd_a_theme=p.cluster_theme,
                    prd_b_theme="Institutional Memory Precedent",
                    conflict_description=f"Feature '{p.cluster_theme}' matches past historical decision records. Rationale and user volume shifts must be audited.",
                    recommended_resolution="Re-evaluate prior decision rationale against current feedback volume before committing sprint engineering resources."
                ))
            report.conflicts = conflicts
            report.has_conflicts = len(conflicts) > 0
            report.summary = (report.summary or "Conflict report completed.") + precedent_notes
        else:
            report.has_conflicts = len(conflicts) > 0

        if report.has_conflicts:
            logger.warning(f"  ⚠️  Found {len(conflicts)} conflicts / precedent alerts!")
        else:
            logger.info("  ✅ No conflicts detected")
        
        return report
        
    except Exception as e:
        logger.error(f"  Conflict detection failed: {e}")
        # A failed analysis must NOT read as "no conflicts". The UI keys off this exact prefix.
        return ConflictReport(
            has_conflicts=False,
            summary=f"{CONFLICT_ANALYSIS_FAILED} The AI service was unavailable, so cross-PRD conflicts "
                    f"were NOT checked. Review the PRDs manually or re-run the pipeline."
        )
