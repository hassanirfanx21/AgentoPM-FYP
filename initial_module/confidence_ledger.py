# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# CONFIDENCE LEDGER: "how sure are we that this theme is real?"
#
# WHAT: Gives every theme a confidence score from 0 to 1 built from four visible parts:
#         volume     40%  how many people complained (8 or more = full marks)
#         coherence  30%  how similar the complaints are to each other (average cosine to the centre)
#         usage      20%  1 if product usage data backs the theme up, else 0
#         diversity  10%  how many different channels it came from (app store, tickets, survey)
#       The score becomes a tier: HIGH (0.75+), MEDIUM (0.50+) or LOW.
# WHY:  A PM should see WHY the system trusts a theme before acting on it. The ledger is printed
#       at the top of every PRD, and its score is the "Confidence" in RICE (Stage 2).
#       The full AgentoPM does the same in compute_confidence_ledger() (prd_agent.py).
# NO AI: plain arithmetic, so the same input always gives the same ledger.
# ───────────────────────────────────────────────────────────────────────────────────────────────
WEIGHTS = {"volume": 0.4, "coherence": 0.3, "usage": 0.2, "diversity": 0.1}
FULL_VOLUME = 8          # mentions needed for full volume marks
ALL_SOURCES = 3          # app_store, support_ticket, survey


def compute(mentions: int, coherence: float, has_usage: bool, sources: set) -> dict:
    parts = {
        "volume": min(1.0, mentions / FULL_VOLUME),
        "coherence": max(0.0, min(1.0, coherence)),
        "usage": 1.0 if has_usage else 0.0,
        "diversity": min(1.0, len(sources) / ALL_SOURCES),
    }
    score = sum(WEIGHTS[k] * v for k, v in parts.items())
    tier = "HIGH" if score >= 0.75 else "MEDIUM" if score >= 0.50 else "LOW"
    return {"score": round(score, 2), "tier": tier, "parts": {k: round(v, 2) for k, v in parts.items()},
            "mentions": mentions, "sources": sorted(sources)}


def render(ledger: dict) -> str:
    """The block printed at the top of each PRD."""
    p = ledger["parts"]
    return (
        "## Confidence Ledger\n"
        f"- Confidence: **{ledger['tier']} ({ledger['score']:.2f})**\n"
        f"- Volume {p['volume']:.2f} x 0.4 (from {ledger['mentions']} mentions) | "
        f"Coherence {p['coherence']:.2f} x 0.3 | Usage {p['usage']:.0f} x 0.2 | "
        f"Diversity {p['diversity']:.2f} x 0.1 (sources: {', '.join(ledger['sources'])})\n"
    )
