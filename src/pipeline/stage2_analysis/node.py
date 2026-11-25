# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Stage 2 orchestrator. Embeds feedback, clusters it into themes, names and scores each
#       theme, matches it to usage data, and ranks the backlog with RICE + AHP.
# WHY: This is the 'understanding' step: it decides WHAT customers are complaining about and HOW
#      important each theme is, with every number traceable to data.
# WORKS WITH: Calls embedder.py, clusterer.py (which calls cluster_refine.py/taxonomy.py),
#             scorer.py, impact_rebalance.py, usage_matcher.py, scoring.py/rice_ahp.py; output
#             goes to Stage 3.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
node.py — Modules 3 & 4: Intelligence & Prioritization (Stage 2 Orchestrator)
========================================================================================
Lead Owner: Hassan Irfan (AI/LLM Lead)
Subsystem: Pipeline Stage 2 Orchestrator (Intelligence & Prioritization)
Standards Alignment: NIST AI RMF (Measure/Manage), OWASP LLM08, LLM09, EU AI Act Art. 14

Purpose:
--------
Transforms raw feedback items into mathematically ranked, prioritized feature clusters:
- 2A: Dense Vector Embedding (all-MiniLM-L6-v2) & Pinecone namespaced vector indexing.
- 2B: Unsupervised Topic Discovery (BERTopic: UMAP + HDBSCAN + c-TF-IDF).
- 2C: Multi-Factor Scoring (RoBERTa sentiment + LLM business impact).
- 2D: Product Telemetry Cross-Referencing (2x2 Telemetry-Complaint Matrix).
- 2E: RICE + AHP Feature Ranking (Reach, Impact, Confidence, Effort + Analytic Hierarchy Process).

How to Debug:
-------------
- Run full test: python -m tests.test_full_pipeline
- Inspect output: Check logs for 'STAGE 2 — ANALYSIS COMPLETE' and ranked cluster scores.
========================================================================================
"""

import json
import logging
from src.pipeline.state import PipelineState
from src.pipeline.stage2_analysis.embedder import embed_texts
from src.pipeline.stage2_analysis.clusterer import cluster_feedback
from src.pipeline.stage2_analysis.scorer import (
    score_frequency,
    score_sentiment_batch,
    score_sentiment_cluster,
    score_business_impact,
    compute_priority,
    compute_cluster_rice_and_ahp,
    compute_ahp_weights
)
from src.pipeline.stage2_analysis.usage_matcher import (
    match_usage_for_cluster,
    compute_thresholds
)
from src.services.vector_store import store_embeddings
from src.services.llm import get_llm
from src.prompts.cluster_naming import CLUSTER_NAMING_PROMPT
from src.models.analysis import (
    ScoredCluster, ClusterMember, Stage2Report,
    BusinessImpact, Confidence
)
from src.services.progress import update_stage
from src.pipeline.stage2_analysis.evidence import coherence as _coherence, core_text, dedupe_groups
from src.pipeline.stage2_analysis.scoring import score_cluster

logger = logging.getLogger(__name__)



def run_analysis(state: PipelineState) -> dict:
    """
    Stage 2 orchestrator — runs the full analysis pipeline.
    
    Reads: state["ingestion_result"] (from Stage 1)
    Writes: state["stage2_report"] (for Stage 3)
    
    This is where raw feedback becomes ranked, scored intelligence.
    """
    run_id = state.get("run_id", "")
    update_stage(run_id, "stage2_analysis", "running", "Stage 2: Vector embedding & BERTopic clustering...")

    logger.info("=" * 60)
    logger.info("STAGE 2 — ANALYSIS: Starting...")
    logger.info("=" * 60)
    
    ingestion = state.get("ingestion_result")
    project_context = state.get("project_context", "")
    
    if not ingestion or not ingestion.feedback_items:
        logger.warning("No feedback items to analyze!")
        update_stage(run_id, "stage2_complete", "running", "Stage 2: Completed (no feedback items).")
        return {
            "stage2_report": Stage2Report(
                total_feedback_items=0,
                total_clusters=0
            ),
            "current_stage": "stage2_complete"
        }
    
    # Extract all feedback texts
    feedback_texts = [item.text for item in ingestion.feedback_items]
    total_items = len(feedback_texts)
    
    logger.info(f"Analyzing {total_items} feedback items...")
    
    # ════════════════════════════════════════════════════════
    # STEP 2A: EMBEDDING
    # Convert text → 384-dim vectors using all-MiniLM-L6-v2
    # ════════════════════════════════════════════════════════
    logger.info("─── 2A: Embedding feedback texts ───")
    # Embed the *core* text (leading labels like "Please fix this:" removed): measured to give
    # more balanced themes. The original text is what users see and what is cited.
    core_texts = [core_text(t) for t in feedback_texts]
    embeddings = embed_texts(core_texts)
    emb_matrix = __import__('numpy').asarray(embeddings, dtype='float32')
    dup_group = dedupe_groups(emb_matrix)
    
    # Store embeddings in ChromaDB/Pinecone for Stage 3 RAG retrieval with tenant namespace isolation
    project_id = state.get("project_id", "default_proj")
    namespace = f"proj_{project_id}"
    # Run-scoped ids: a later, smaller run must never overwrite (or inherit) another run's vectors
    feedback_ids = [f"{run_id or 'run'}_feedback_{i}" for i in range(total_items)]
    try:
        store_embeddings(
            texts=feedback_texts,
            embeddings=embeddings,
            ids=feedback_ids,
            metadatas=[{"index": i, "run_id": run_id or "run"} for i in range(total_items)],
            namespace=namespace
        )
    except Exception as e:
        # Vector storage only powers RAG for large clusters; analysis can continue without it.
        logger.warning(f"Vector store unavailable ({type(e).__name__}): continuing without RAG index. {e}")
    
    # ════════════════════════════════════════════════════════
    # STEP 2B: CLUSTERING via BERTopic
    # Groups similar feedback into topic clusters
    # ════════════════════════════════════════════════════════
    logger.info("─── 2B: Clustering via BERTopic ───")
    
    # Leaf resolution clustering: min_size = 4 to capture granular sub-topics for LLM Disambiguation
    min_size = max(4, min(5, total_items // 25))
    
    cluster_result = cluster_feedback(
        texts=core_texts,
        embeddings=embeddings,
        min_cluster_size=min_size
    )
    
    raw_clusters = cluster_result["clusters"]      # {topic_id: [(idx, text), ...]}
    raw_keywords = cluster_result["keywords"]      # {topic_id: [word, ...]}
    noise_count = len(cluster_result["noise_indices"])
    
    if not raw_clusters:
        logger.warning("BERTopic found 0 clusters — all items classified as noise")
        return {
            "stage2_report": Stage2Report(
                total_feedback_items=total_items,
                total_clusters=0,
                noise_items=noise_count,
                sources_used=ingestion.sources_used
            ),
            "current_stage": "stage2_complete"
        }
    
    # ════════════════════════════════════════════════════════
    # STEP 2C: SCORING (Sentiment + Frequency + Business Impact)
    # ════════════════════════════════════════════════════════
    logger.info("─── 2C: Scoring clusters ───")
    
    # First, score sentiment for ALL feedback items at once (batch is faster)
    logger.info("  Computing sentiment scores for all items...")
    all_sentiments = score_sentiment_batch(feedback_texts)

    # Traceability: keep every (PII-masked) feedback row with its id and theme, so each story,
    # PRD quote and epic can later point back to the exact customer feedback it came from.
    try:
        from src.services.database import save_run_feedback
        member_cluster = {m_idx: cid for cid, members in raw_clusters.items() for m_idx, _ in members}
        save_run_feedback(run_id, [
            {
                "feedback_id": i,
                "cluster_id": member_cluster.get(i),
                "text": item.text,
                "sentiment": float(all_sentiments[i]) if i < len(all_sentiments) else None,
                "source": getattr(getattr(item, "source", None), "value", None),
            }
            for i, item in enumerate(ingestion.feedback_items)
        ])
    except Exception as e:
        logger.warning(f"Could not persist feedback rows for traceability: {e}")

    scored_clusters: list[ScoredCluster] = []
    
    # Select top high-signal clusters (up to 8 themes for clean, actionable PRD synthesis)
    # Rank candidate themes by size x frustration so a small but angry theme is not ignored
    def _salience(item):
        members_ = item[1]
        mean_sent = sum(all_sentiments[i] for i, _ in members_) / max(1, len(members_))
        return len(members_) * (0.5 + mean_sent)

    sorted_cluster_tuples = sorted(raw_clusters.items(), key=_salience, reverse=True)
    target_clusters = sorted_cluster_tuples[:10]
    
    logger.info(f"  Scoring top {len(target_clusters)} high-signal clusters (from {len(raw_clusters)} total)...")

    for idx, (cluster_id, members_data) in enumerate(target_clusters):
        keywords = raw_keywords.get(cluster_id, [])
        kw_preview = ", ".join(keywords[:2]) if keywords else f"Cluster #{cluster_id}"
        
        # Real-time granular progress update for frontend
        update_stage(
            run_id,
            "stage2_analysis",
            "running",
            f"Stage 2: Analyzing cluster {idx + 1}/{len(target_clusters)} ({kw_preview})..."
        )

        member_indices = [m_idx for m_idx, text in members_data]
        member_texts = [feedback_texts[m_idx] for m_idx in member_indices]
        
        # Get sentiment scores for this cluster's members
        member_sentiments = [all_sentiments[m_idx] for m_idx in member_indices]
        
        # Build ClusterMember objects
        members = []
        for m_idx, _core in members_data:
            members.append(ClusterMember(
                feedback_item_id=m_idx,
                text=feedback_texts[m_idx],
                sentiment_score=all_sentiments[m_idx]
            ))
        
        # --- Frequency Score (pure math) ---
        freq_score = score_frequency(len(members), total_items)
        
        # --- Sentiment Score (from pre-computed sentiments) ---
        sent_score = score_sentiment_cluster(member_sentiments)
        
        # --- Unified LLM: Theme Name + Strategic Business Impact (1 call) ---
        quotes_for_naming = member_texts[:5]
        theme_name, description, biz_impact, biz_score = _name_and_score_cluster_with_llm(
            keywords=keywords,
            quotes=quotes_for_naming,
            project_context=project_context
        )
        
        # --- Combined Priority ---
        priority = compute_priority(freq_score, sent_score, biz_score)
        
        # --- Confidence level ---
        if len(members) >= 5:
            confidence = Confidence.HIGH
        elif len(members) >= 3:
            confidence = Confidence.MEDIUM
        else:
            confidence = Confidence.LOW
        
        # --- Evidence sample (top frustrated quotes for PM) ---
        sorted_members = sorted(members, key=lambda m: m.sentiment_score, reverse=True)
        evidence = [m.text for m in sorted_members[:5]]
        
        cluster = ScoredCluster(
            id=cluster_id,
            theme_name=theme_name,
            description=description,
            mention_count=len(members),
            frequency_score=round(freq_score, 2),
            sentiment_score=round(sent_score, 2),
            business_impact=biz_impact,
            priority_score=priority,
            confidence=confidence,
            evidence_sample=evidence,
            members=members,
            keywords=keywords[:10],
            distinct_count=len({dup_group[i] for i in member_indices}),
            coherence=round(_coherence(emb_matrix[member_indices]), 3),
        )
        
        scored_clusters.append(cluster)
    
    # Per-theme ratings tend to call everything "core"; if they are that uniform, rank the themes against each other once.
    from src.pipeline.stage2_analysis.impact_rebalance import rebalance_clusters
    rebalance_clusters(scored_clusters, project_context)

    # ════════════════════════════════════════════════════════
    # STEP 2D: USAGE MATCHING
    # Cross-reference clusters with product usage telemetry
    # ════════════════════════════════════════════════════════
    logger.info("─── 2D: Usage matching ───")
    
    usage_data = ingestion.usage_data
    cluster_sizes = [c.mention_count for c in scored_clusters]
    avg_mentions, avg_usage = compute_thresholds(cluster_sizes, usage_data)
    
    for cluster in scored_clusters:
        usage_result = match_usage_for_cluster(
            theme_name=cluster.theme_name,
            description=cluster.description,
            mention_count=cluster.mention_count,
            usage_data=usage_data,
            avg_mentions=avg_mentions,
            avg_usage=avg_usage
        )
        
        cluster.matched_feature = usage_result["matched_feature"]
        cluster.usage_count = usage_result["usage_count"]
        cluster.usage_label = usage_result["usage_label"]
        cluster.usage_users = usage_result.get("usage_users")
        cluster.usage_error_rate = usage_result.get("usage_error_rate")
        cluster.usage_match_sim = usage_result.get("usage_match_sim")
    
    # ════════════════════════════════════════════════════════
    # STEP 2E: RICE + AHP DYNAMIC PRIORITIZATION
    # ════════════════════════════════════════════════════════
    logger.info("─── 2E: RICE & AHP Dynamic Prioritization ───")
    from src.pipeline.stage2_analysis.rice_ahp import AHPMatrixInput
    matrix_dict = state.get("ahp_matrix") or {}
    active_ahp_weights = compute_ahp_weights(AHPMatrixInput(**matrix_dict) if matrix_dict else None)

    max_users = max((u.unique_users for u in usage_data if u.unique_users), default=None)
    sources_count = len(ingestion.sources_used) if ingestion else 1
    for cluster in scored_clusters:
        score_cluster(cluster, total_items, sources_count, max_users, active_ahp_weights)

    # ════════════════════════════════════════════════════════
    # Sort clusters by priority (highest first) & build report
    # ════════════════════════════════════════════════════════
    scored_clusters.sort(key=lambda c: c.priority_score, reverse=True)
    
    # Track which data sources were used vs. missing
    sources_used = ingestion.sources_used[:]
    sources_missing = []
    if not usage_data:
        sources_missing.append("usage_data")
    
    report = Stage2Report(
        sources_used=sources_used,
        sources_missing=sources_missing,
        total_feedback_items=total_items,
        total_clusters=len(scored_clusters),
        noise_items=noise_count,
        ahp_weights=active_ahp_weights.model_dump(),
        clusters=scored_clusters
    )
    
    # ── Summary log ─────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STAGE 2 — ANALYSIS COMPLETE!")
    logger.info(f"  Total items: {total_items}")
    logger.info(f"  Clusters found: {len(scored_clusters)}")
    logger.info(f"  Noise items: {noise_count}")
    logger.info(f"  Ranked backlog:")
    for i, c in enumerate(scored_clusters, 1):
        logger.info(f"    #{i} [{c.priority_score:.1f}] {c.theme_name} "
                     f"({c.mention_count} mentions, {c.usage_label.value})")
    logger.info("=" * 60)
    
    update_stage(
        run_id,
        "stage2_complete",
        "running",
        f"Stage 2 Analysis Complete: Ranked {len(scored_clusters)} clusters across {total_items} items."
    )

    return {
        "stage2_report": report,
        "current_stage": "stage2_complete"
    }


# ============================================================
# Helper: LLM Cluster Naming
# ============================================================

def _name_cluster_with_llm(
    keywords: list[str],
    quotes: list[str]
) -> tuple[str, str]:
    """
    Use LLM to generate a human-readable theme name and description.
    
    Returns:
        (theme_name, description) tuple
    
    Cost: 1 LLM call (~$0.01)
    """
    # how this works: LLM will generate a human-readable theme name and description from the feedback items and keywords like example 
    # example keywords: ["export", "pdf", "error", "failed"]
    # example quotes: ["Failed to export PDF", "PDF export failed", "Export failed"]
    # output: 
    # {
    #     "theme_name": "PDF Export Failed",
    #     "description": "Users are experiencing errors when exporting to PDF"
    # }
    # and if llm fails to generate the theme name and description then it will return the following
    # {
    #     "theme_name": "N/A",
    #     "description": "N/A"
    # }
    from src.services.guardrails import neutralize_untrusted_text as _nt

    llm = get_llm(json_mode=True, temperature=0.2)
    keywords_str = _nt(", ".join(keywords[:10]), 300)
    quotes_str = "\n".join([f'- "{_nt(q, 300)}"' for q in quotes[:5]])

    prompt = CLUSTER_NAMING_PROMPT.format(
        keywords=keywords_str,
        quotes=quotes_str
    )
    
    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        
        # Parse JSON (handle wrapping)
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        
        data = json.loads(content)
        theme = data.get("theme_name", f"Topic: {keywords_str[:30]}")
        desc = data.get("description", "No description available")
        
        return theme, desc
        
    except Exception as e:
        logger.warning(f"Cluster naming failed: {e}")
        # Fallback: use keywords as theme name
        return f"Topic: {keywords_str[:40]}", "Auto-generated from feedback clustering"


def _name_and_score_cluster_with_llm(
    keywords: list[str],
    quotes: list[str],
    project_context: str = ""
) -> tuple[str, str, BusinessImpact, float]:
    """
    Combined single-prompt cluster naming and business impact classification.
    Cuts LLM requests by 50% and eliminates rate-limit bottlenecks.
    """
    from src.prompts.cluster_naming import CLUSTER_NAMING_AND_IMPACT_PROMPT
    from src.services.guardrails import neutralize_untrusted_text as _nt

    llm = get_llm(json_mode=True, temperature=0.1)
    keywords_str = _nt(", ".join(keywords[:10]), 300)
    quotes_str = "\n".join([f'- "{_nt(q, 300)}"' for q in quotes[:5]])

    prompt = CLUSTER_NAMING_AND_IMPACT_PROMPT.format(
        keywords=keywords_str,
        quotes=quotes_str,
        project_context=_nt(project_context, 1500) or "A software product"
    )
    
    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
            
        data = json.loads(content)
        theme = data.get("theme_name", f"Topic: {keywords_str[:30]}")
        desc = data.get("description", "Customer feedback cluster.")
        impact_raw = str(data.get("business_impact", "GROWTH")).upper()
        
        if "CORE" in impact_raw or "WORKFLOW" in impact_raw:
            biz_impact = BusinessImpact.CORE_WORKFLOW
            biz_score = 10.0
        elif "NICE" in impact_raw or "HAVE" in impact_raw:
            biz_impact = BusinessImpact.NICE_TO_HAVE
            biz_score = 3.0
        else:
            biz_impact = BusinessImpact.GROWTH
            biz_score = 6.0
            
        logger.info(f"  ⚡ Synthesized '{theme}' -> {biz_impact.value} ({biz_score:.1f} pts)")
        return theme, desc, biz_impact, biz_score

    except Exception as e:
        logger.warning(f"Unified cluster naming & scoring fallback: {e}")
        theme_fallback, desc_fallback = _name_cluster_with_llm(keywords, quotes)
        return theme_fallback, desc_fallback, BusinessImpact.GROWTH, 6.0
