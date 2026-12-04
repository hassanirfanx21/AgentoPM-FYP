# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Calls the REAL AgentoPM code (PRD, tickets, rubric) for the evaluation and caches finished
#       items.
# WHY: The evaluation must test the product itself, not a copy; failed generations are never
#      cached or scored.
# WORKS WITH: Used by c3, c4, c5; uses itemcache.py and lock.product_hash().
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
adapter.py: evaluation-mode entry points into AgentoPM Stage 2/3 that take a plain group of reviews.
No database / run persistence is touched; precedent + vector stores are isolated by common.config env vars.
"""
from src.models.analysis import ClusterMember, ScoredCluster


def make_cluster(cid: int, theme: str, texts: list[str], row_ids: list[int]) -> ScoredCluster:
    members = [ClusterMember(feedback_item_id=int(r), text=t, sentiment_score=0.5) for r, t in zip(row_ids, texts)]
    return ScoredCluster(id=cid, theme_name=theme, description=f"Customer feedback about: {theme}",
                         mention_count=len(members), members=members, evidence_sample=texts[:5])


def agentopm_prd_and_stories(cid: int, theme: str, texts: list[str], row_ids: list[int], hld_text: str = "", rep: int = 0):
    """Run the real Stage 3 PRD + ticket agents on one group. Returns (prd, tickets). Cached per item (resume-safe)."""
    from src.models.synthesis import GeneratedPRD, GeneratedTickets
    from src.pipeline.stage3_synthesis.prd_agent import generate_prd
    from src.pipeline.stage3_synthesis.ticket_agent import generate_tickets
    from evaluation.common.itemcache import cached

    def compute():
        cluster = make_cluster(cid, theme, texts, row_ids)
        prd = generate_prd(cluster, project_id="eval", run_id=f"eval-{cid}", hld_text=hld_text)
        tickets = generate_tickets(prd, hld_text=hld_text or None, evidence=list(zip(row_ids, texts)))
        return prd, tickets

    return cached(
        "agentopm_gen", [theme, texts, row_ids, hld_text, rep], compute,
        dump=lambda pt: {"prd": pt[0].model_dump(), "tickets": pt[1].model_dump()},
        load=lambda d: (GeneratedPRD.model_validate(d["prd"]), GeneratedTickets.model_validate(d["tickets"])),
        scope="product",
        valid=lambda pt: "AI drafting failed" not in str(pt[0].problem_statement),
    )


def prd_claim_text(prd, tickets) -> dict[str, str]:
    """The evidence-bearing sections that C3 scores (config: Problem Statement, Goals, User Stories)."""
    stories = "\n".join(f"- {s.user_story or s.summary}" for s in (tickets.stories if tickets else []))
    return {"Problem Statement": str(prd.problem_statement), "Goals": str(prd.goals), "User Stories": stories}
