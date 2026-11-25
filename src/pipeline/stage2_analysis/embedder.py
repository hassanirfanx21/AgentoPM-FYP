# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Turns each review into a 384-number vector with the all-MiniLM-L6-v2 model (runs on CPU).
# WHY: Computers cannot compare sentences directly but can compare vectors: 'export broken' and
#      'cannot download PDF' end up close together.
# WORKS WITH: Called by node.py; its vectors feed clusterer.py, evidence.py, usage_matcher.py and
#             the vector store.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
embedder.py — Stage 2A: Embedding Service

Takes raw feedback text and converts it into numerical vectors (embeddings)
using the all-MiniLM-L6-v2 model from sentence-transformers.

Why embeddings?
- Computers can't compare text directly, but they CAN compare numbers
- Similar feedback like "export broken" and "can't download PDF" will have
  vectors close together in 384-dimensional space
- This closeness is what allows BERTopic to cluster them

Model: all-MiniLM-L6-v2
- Size: ~90MB (small enough for CPU)
- Speed: ~14,000 sentences/min on CPU
- Output: 384-dimensional vectors
- Trained on: 1 billion sentence pairs
"""

import logging
from typing import Optional
from sentence_transformers import SentenceTransformer
from src.config import settings

logger = logging.getLogger(__name__)

# ============================================================
# Singleton pattern — load the model ONCE, reuse everywhere
# Loading takes ~2 seconds, so we don't want to do it per-request
# ============================================================
_model: Optional[SentenceTransformer] = None


def get_embedding_model() -> SentenceTransformer:
    """
    Get or load the embedding model (lazy singleton).
    
    First call: downloads & loads model (~2 sec)
    Later calls: returns cached model (instant)
    """
    global _model
    
    if _model is None:
        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}...")
        try:        # cached copy first: no HuggingFace network round trips (and no hang when offline)
            _model = SentenceTransformer(settings.EMBEDDING_MODEL, local_files_only=True)
        except Exception:
            _model = SentenceTransformer(settings.EMBEDDING_MODEL)       # first run: download it
        logger.info(f"✅ Embedding model loaded (dim={_model.get_sentence_embedding_dimension()})")
    
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Convert a list of text strings into embedding vectors.
    
    Args:
        texts: List of feedback strings to embed
               e.g., ["export is broken", "can't download PDF"]
    
    Returns:
        List of 384-dim float vectors, one per input text
    
    Example:
        embeddings = embed_texts(["export broken", "love the search"])
        # embeddings[0] and embeddings[1] are 384-dim vectors
        # cosine_similarity(embeddings[0], embeddings[1]) tells you how similar they are
    """
    model = get_embedding_model()
    
    logger.info(f"Embedding {len(texts)} texts...")
    
    # show_progress_bar=True gives a nice progress bar for large datasets
    # convert_to_numpy=True is default, gives us numpy arrays
    embeddings = model.encode(
        texts,
        show_progress_bar=True,
        batch_size=64,           # Process 64 texts at a time
        normalize_embeddings=True # L2 normalize so cosine sim = dot product
    )
    
    # Convert numpy arrays to plain Python lists (for JSON/ChromaDB compatibility)
    result = [emb.tolist() for emb in embeddings]
    
    logger.info(f"✅ Embedded {len(result)} texts (dim={len(result[0])})")
    return result


def embed_single(text: str) -> list[float]:
    """Embed a single text string. Convenience wrapper."""
    return embed_texts([text])[0]
