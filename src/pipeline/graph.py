# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Wires the five stages into one LangGraph pipeline: Ingestion -> Analysis -> Synthesis ->
#       (pause) Review -> Output.
# WHY: This is where the human-review pause is enforced (interrupt_before stage 4) and where run
#      progress is saved to a database file, so a run waiting for approval survives a server
#      restart.
# WORKS WITH: Called by main.py; calls the run_* function of each stage; stores checkpoints in
#             data/checkpoints.db (or Postgres if CHECKPOINT_BACKEND=postgres).
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
graph.py — 5-Stage Multi-Agent Pipeline Graph Orchestrator
========================================================================================
Lead Owner: Hassan Irfan (AI/LLM Lead) & Abdul Hadi Saqib (Backend Lead)
Subsystem: LangGraph Multi-Agent Workflow Engine
Standards Alignment:
  - EU AI Act Article 14 (Mandatory Stage 4 Human-in-the-Loop Interrupt Gate)
  - OWASP LLM06 (Excessive Agency Prevention)
  - OWASP LLM10 (Unbounded Consumption Control via Deterministic Graph Boundaries)

Architecture & 5-Stage Flow:
----------------------------
  START
    │
    ▼
  [Stage 1: Multi-Format Ingestion Engine] (CSV, DOCX, TXT, PDF, HLD Context — No AI)
    │
    ▼
  [Stage 2: Intelligence & Feature Ranking] (all-MiniLM-L6-v2 + BERTopic + RICE + AHP)
    │
    ▼
  [Stage 3: Multi-Agent Synthesis Engine] (PRDs, Jira Stories, Why-Build, Conflicts)
    │
    ▼
  ⛔ [Stage 4: Human-in-the-Loop Review Gate] (interrupt_before: Zero AI, Human PM Agency)
    │
    ▼ (Only on explicit human APPROVE)
  [Stage 5: Live Integration Publishing] (Jira Cloud REST v3, Notion Blocks, Slack Webhook)
    │
    ▼
  END

How to Debug:
-------------
- Run graph compilation check: python -m src.pipeline.graph
- Verify node wiring: python -c "from src.pipeline.graph import build_pipeline; p = build_pipeline(); print(p.get_graph().nodes.keys())"
========================================================================================
"""


from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from src.pipeline.state import PipelineState

# Import ALL stage nodes
from src.pipeline.stage1_ingestion.node import run_ingestion
from src.pipeline.stage2_analysis.node import run_analysis
from src.pipeline.stage3_synthesis.node import run_synthesis
from src.pipeline.stage4_review.node import run_review
from src.pipeline.stage5_output.node import run_output


def _checkpoint_serializer():
    """
    Serializer that explicitly allow-lists OUR pydantic state models (and nothing else), so
    checkpoints stay readable and no arbitrary class can be instantiated from a checkpoint file.
    """
    import inspect

    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    from src.models import analysis, feedback, synthesis

    allowed = []
    for mod in (analysis, feedback, synthesis):
        for name, obj in inspect.getmembers(mod, inspect.isclass):
            if obj.__module__ == mod.__name__:
                allowed.append((mod.__name__, name))
    return JsonPlusSerializer(allowed_msgpack_modules=allowed)


def _default_checkpointer():
    """Durable SqliteSaver (data/checkpoints.db); falls back to in-memory with a loud warning."""
    import logging
    import os
    import sqlite3

    log = logging.getLogger(__name__)

    # Opt-in: keep paused runs in the same Postgres/Supabase database, so a run waiting at the review gate survives moving
    # to another machine. Needs `pip install langgraph-checkpoint-postgres`; any problem falls back to the local file.
    if os.getenv("CHECKPOINT_BACKEND", "sqlite").strip().lower() == "postgres":
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg import Connection
            from psycopg.rows import dict_row

            url = os.getenv("DATABASE_URL", "")
            conn = Connection.connect(url, autocommit=True, prepare_threshold=0, row_factory=dict_row)
            saver = PostgresSaver(conn, serde=_checkpoint_serializer())
            saver.setup()
            log.info("Pipeline checkpoints persisted in Postgres")
            return saver
        except Exception as e:  # noqa: BLE001
            log.warning(f"Postgres checkpointer unavailable ({type(e).__name__}: {str(e)[:120]}); using the local SQLite file")

    try:
        from langgraph.checkpoint.sqlite import SqliteSaver

        path = os.path.abspath(os.getenv("CHECKPOINT_DB_PATH", "data/checkpoints.db"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        conn = sqlite3.connect(path, check_same_thread=False)
        saver = SqliteSaver(conn, serde=_checkpoint_serializer())
        log.info(f"Pipeline checkpoints persisted at {path}")
        return saver
    except Exception as e:
        log.warning(
            f"Durable checkpointer unavailable ({e}). Falling back to in-memory MemorySaver: "
            "runs waiting at the review gate will be LOST on restart. "
            "Install it with: pip install langgraph-checkpoint-sqlite"
        )
        return MemorySaver()


def build_pipeline(checkpointer=None):
    """
    Build and compile the full AgentoPM pipeline.

    Returns a compiled LangGraph that can be invoked with:
        result = pipeline.invoke(initial_state, config={"configurable": {"thread_id": "run_123"}})

    The pipeline will pause at Stage 4 (human review) and can be
    resumed after the PM approves using:
        result = pipeline.invoke(Command(resume="approved"), config=same_config)
    """

    # ── Create the graph with our state schema ──────────────
    graph = StateGraph(PipelineState)

    # ── Add nodes (one per stage) ───────────────────────────
    # Each node is a function: (state: PipelineState) → dict
    graph.add_node("stage1_ingestion", run_ingestion)  # Parse files → FeedbackItems
    graph.add_node("stage2_analysis", run_analysis)  # Embed → Cluster → Score → Usage
    graph.add_node(
        "stage3_synthesis", run_synthesis
    )  # PRD → Tickets → WhyBuild → Conflicts
    graph.add_node("stage4_review", run_review)  # ⛔ Human approval gate
    graph.add_node("stage5_output", run_output)  # Jira + Notion + Slack

    # ── Wire the edges (the flow) ───────────────────────────
    # Linear pipeline: each stage feeds into the next
    graph.add_edge(START, "stage1_ingestion")
    graph.add_edge("stage1_ingestion", "stage2_analysis")
    graph.add_edge("stage2_analysis", "stage3_synthesis")
    graph.add_edge("stage3_synthesis", "stage4_review")
    graph.add_edge("stage4_review", "stage5_output")
    graph.add_edge("stage5_output", END)

    # ── Compile with checkpointer (needed for interrupt) ────
    # A durable SQLite checkpointer lets a run waiting at the Stage 4 review gate
    # survive a server restart. Tests pass checkpointer=MemorySaver() explicitly.
    if checkpointer is None:
        checkpointer = _default_checkpointer()

    compiled = graph.compile(
        checkpointer=checkpointer,
        interrupt_before=["stage4_review"],  # ⛔ Pause HERE for human review
    )

    return compiled


# ============================================================
# Quick test — run this file directly to check the graph structure
# ============================================================
if __name__ == "__main__":
    pipeline = build_pipeline()
    print("✅ Pipeline compiled successfully!")
    print(f"   Nodes: {list(pipeline.get_graph().nodes.keys())}")
    print("\n   Flow:")
    print("   START → Stage1 → Stage2 → Stage3 → ⛔Stage4 → Stage5 → END")
