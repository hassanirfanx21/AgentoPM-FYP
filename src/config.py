# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The one place that reads settings (.env) such as API keys, model names, database URL and
#       thresholds.
# WHY: So no other file calls os.getenv() directly: change a setting once and the whole system
#      follows, and secrets stay out of the code.
# WORKS WITH: Imported as `settings` by almost every module (llm.py, database.py, vector_store.py,
#             the pipeline stages).
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
config.py — Central configuration for AgentoPM.

Loads all settings from .env file and provides them as typed attributes.
Every module imports from here — no raw os.getenv() anywhere else.

Usage:
    from src.config import settings
    llm = ChatGroq(api_key=settings.GROQ_API_KEY, model=settings.GROQ_MODEL)
"""

import os
from dotenv import load_dotenv

# Load .env from project root (works whether you run from root or src/)
load_dotenv()


class Settings:
    """
    All configuration in one place.
    Values come from .env file → environment variables → defaults.
    """

    # --- LLM Provider (Groq) ---
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # --- Database (Supabase PostgreSQL / Local Postgres) ---
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql://agentopm:agentopm_pass@localhost:5432/agentopm_db"
    )
    SUPABASE_PROJECT_ID: str = os.getenv("SUPABASE_PROJECT_ID", "aacexhgsrfdemwgehwyw")
    SUPABASE_SECRET_KEY: str = os.getenv("SUPABASE_SECRET_KEY", "")

    # --- Vector Store (Pinecone Cloud / ChromaDB Local) ---
    VECTOR_STORE_TYPE: str = os.getenv("VECTOR_STORE_TYPE", "pinecone")  # 'pinecone' or 'chroma'
    PINECONE_API_KEY: str = os.getenv("PINECONE_API_KEY", "")
    PINECONE_INDEX_NAME: str = os.getenv("PINECONE_INDEX_NAME", "agentopm-index")
    CHROMA_PERSIST_DIR: str = os.getenv("CHROMA_PERSIST_DIR", "./data/chromadb")

    # --- Embedding Model ---
    # all-MiniLM-L6-v2: ~90MB, CPU-fast, trained on short sentences
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # --- Sentiment Model ---
    # cardiffnlp/twitter-roberta-base-sentiment-latest: CPU-fast, per-item
    SENTIMENT_MODEL: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"

    # --- Cross-Encoder Reranker ---
    # ms-marco-MiniLM-L-6-v2: ~22MB, 478 pairs/sec on CPU
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # --- Jira (Phase 4 / Stage 5) ---
    JIRA_URL: str = os.getenv("JIRA_URL") or os.getenv("JIRA_DOMAIN", "")
    JIRA_EMAIL: str = os.getenv("JIRA_EMAIL") or os.getenv("JIRA_USER_EMAIL", "")
    JIRA_API_TOKEN: str = os.getenv("JIRA_API_TOKEN", "")
    JIRA_PROJECT_KEY: str = os.getenv("JIRA_PROJECT_KEY", "")

    # --- Notion (Phase 4 / Stage 5) ---
    NOTION_TOKEN: str = os.getenv("NOTION_TOKEN") or os.getenv("NOTION_API_KEY", "")
    NOTION_DATABASE_ID: str = os.getenv("NOTION_DATABASE_ID", "")

    # --- Slack (Optional) ---
    SLACK_WEBHOOK_URL: str = os.getenv("SLACK_WEBHOOK_URL", "")

    # --- Multi-tenant safety ---
    # When false (default) credentials come ONLY from a workspace's own saved integrations.
    # Set true for single-developer local testing to let the "default_proj" workspace use the
    # global Jira/Notion/Slack values in .env. Never enable in a shared deployment.
    ALLOW_ENV_INTEGRATION_FALLBACK: bool = os.getenv("ALLOW_ENV_INTEGRATION_FALLBACK", "false").strip().lower() in ("1", "true", "yes")

    # --- Pipeline Settings ---
    TOP_N_CLUSTERS: int = int(os.getenv("TOP_N_CLUSTERS", "5"))
    MIN_SCORE_THRESHOLD: float = float(os.getenv("MIN_SCORE_THRESHOLD", "4.0"))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # --- Scoring Weights (from architecture doc) ---
    WEIGHT_FREQUENCY: float = 0.35
    WEIGHT_SENTIMENT: float = 0.35
    WEIGHT_BUSINESS_IMPACT: float = 0.30

    def validate(self) -> list[str]:
        """
        Check that critical settings are filled in.
        Returns a list of missing/invalid settings (empty = all good).
        """
        issues = []
        if not self.GROQ_API_KEY or self.GROQ_API_KEY == "your-groq-api-key-here":
            issues.append("GROQ_API_KEY is not set. Get it at https://console.groq.com")
        return issues


# Single global instance — import this everywhere
settings = Settings()
