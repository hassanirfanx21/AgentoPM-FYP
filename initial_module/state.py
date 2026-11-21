# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The "shared notebook" that travels through the pipeline. LangGraph passes this one
#       dictionary from stage to stage; each stage reads what it needs and adds its own results.
# WHY:  Every stage's output is in one visible place, so after a run you can see exactly what
#       each stage produced (and LangGraph can save it while the graph is paused at Stage 4).
# ───────────────────────────────────────────────────────────────────────────────────────────────
from typing import TypedDict


class PipelineState(TypedDict, total=False):
    # ── set by main.py before the run starts ──
    run_id: str              # e.g. "run_20261122_1830"
    feedback_path: str       # CSV of customer feedback
    usage_path: str          # CSV of product usage ("" = no usage data)
    out_dir: str             # where this run's files are written
    focus: str               # AHP priority preset: balanced | impact | reach | quick_wins
    use_llm: bool            # True (default) = AI names themes, writes PRDs/stories, checks precedents

    # ── Stage 1: ingestion ──
    items: list              # clean feedback: {"id": "F1", "source": ..., "text": ...}
    quarantined: list        # rows blocked as prompt-injection attacks
    pii_masked: int          # how many personal details were hidden
    usage: list              # usage rows: {"feature", "keywords", "monthly_events"}

    # ── Stage 2: analysis ──
    themes: list             # ranked themes with scores, usage label and Confidence Ledger
    noise: list              # feedback that fitted no theme
    ahp: dict                # the priority weights and their consistency ratio

    # ── Stage 3: synthesis ──
    prds: list               # one PRD + epic + stories per selected theme

    # ── Stage 4: human review ──
    decisions: dict          # theme id -> {"decision": APPROVED|REJECTED|DEFERRED, "reason": ...}

    # ── Stage 5: output ──
    published: list          # files "sent" to the tracker (simulated)
    remembered: int          # decisions saved to the Precedent Engine's memory
