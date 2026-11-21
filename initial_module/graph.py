# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# THE PIPELINE AS A LANGGRAPH GRAPH: this file is the map of the whole system.
#
#   START
#     -> stage1_ingestion    read files, block prompt injection, mask personal data
#     -> stage2_analysis     themes, usage matrix, RICE + AHP ranking, Confidence Ledger
#     -> (any theme above the noise gate?)  no -> END
#     -> stage3_synthesis    PRDs, epics, stories, story points, precedent alerts
#     -> stage4_review       PAUSE: the PM approves / rejects / defers (interrupt)
#     -> stage5_output       publish approved work, remember every decision
#   END
#
# WHY LANGGRAPH: each stage is a "node" (a plain function: state in -> updates out) and the arrows
#       are "edges". LangGraph runs them in order, merges each node's updates into the shared
#       state (state.py), and, with a checkpointer, can PAUSE in the middle and RESUME later.
#       The full AgentoPM (src/pipeline/graph.py) has the same five nodes.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

import stage1_ingestion
import stage2_analysis
import stage3_synthesis
import stage4_review
import stage5_output
from state import PipelineState


def any_theme_passes(state: dict) -> str:
    """Conditional edge: skip writing PRDs when every theme is below the noise gate."""
    return "stage3_synthesis" if any(t["passes_gate"] for t in state["themes"]) else END


def build_graph():
    g = StateGraph(PipelineState)

    g.add_node("stage1_ingestion", stage1_ingestion.run)
    g.add_node("stage2_analysis", stage2_analysis.run)
    g.add_node("stage3_synthesis", stage3_synthesis.run)
    g.add_node("stage4_review", stage4_review.run)
    g.add_node("stage5_output", stage5_output.run)

    g.add_edge(START, "stage1_ingestion")
    g.add_edge("stage1_ingestion", "stage2_analysis")
    g.add_conditional_edges("stage2_analysis", any_theme_passes, ["stage3_synthesis", END])
    g.add_edge("stage3_synthesis", "stage4_review")
    g.add_edge("stage4_review", "stage5_output")
    g.add_edge("stage5_output", END)

    # MemorySaver keeps the state in memory while the graph is paused at Stage 4.
    return g.compile(checkpointer=MemorySaver())
