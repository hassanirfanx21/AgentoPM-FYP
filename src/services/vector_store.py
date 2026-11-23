# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Stores and searches embeddings in Pinecone (or local ChromaDB), with each workspace in its
#       own namespace/collection.
# WHY: Per-tenant separation means a similarity search can never return another customer's data
#      (OWASP LLM08).
# WORKS WITH: Used by Stage 2/3 retrieval and precedent search.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
vector_store.py — Module 8 & AI Infrastructure: Vector Storage & Multi-Tenant Namespace Isolation
========================================================================================
Lead Owner: Hassan Irfan (AI / LLM Lead)
Subsystem: Vector Embeddings & Multi-Tenant Retrieval Storage
Standards Alignment: OWASP Top 10 for LLM (LLM08: Vector & Embedding Weaknesses)

Purpose:
--------
Provides scalable vector embedding storage and k-NN semantic search capabilities.
- Primary: Pinecone Cloud Vector DB with strict per-tenant / per-project namespace
  isolation (guaranteeing cross-tenant data separation as mandated by OWASP LLM08).
- Local Fallback: ChromaDB PersistentClient for offline / testing scenarios.

How It Works:
-------------
- All Pinecone upsert, query, and delete operations accept a `namespace` parameter
  formatted as `proj_{project_id}` or user-specified workspace string.
- Cross-tenant data leakage is structurally impossible because Pinecone enforces
  hard partitioning at the namespace boundary during search and retrieval.
- Vectors are dimension-aligned (padding or truncation to index target dimension).

How to Debug:
-------------
- Test connection: python -c "from src.services.vector_store import get_pinecone_index; print(get_pinecone_index().describe_index_stats())"
- Check namespace contents via Pinecone Cloud console.
========================================================================================
"""

import logging
from typing import Optional
from src.config import settings

logger = logging.getLogger(__name__)

# Singletons (lazy initialized)
_pinecone_index = None
_chroma_client = None


# ── Pinecone Client Initialization ───────────────────────────────────────────
def get_pinecone_index():
    """Get or initialize the Pinecone index (lazy singleton)."""
    global _pinecone_index

    if _pinecone_index is None:
        from pinecone import Pinecone

        api_key = settings.PINECONE_API_KEY
        index_name = settings.PINECONE_INDEX_NAME

        logger.info(f"Initializing Pinecone Index '{index_name}'...")
        pc = Pinecone(api_key=api_key)
        _pinecone_index = pc.Index(index_name)
        logger.info("✅ Pinecone Vector DB connected")

    return _pinecone_index


def _pad_vector(vec: list[float], target_dim: int = 1024) -> list[float]:
    """Pad vector to target dimension if needed by Pinecone index."""
    if len(vec) < target_dim:
        return vec + [0.0] * (target_dim - len(vec))
    return vec[:target_dim]


# ── ChromaDB Client Initialization (Local Backup) ───────────────────────────
def get_chroma_client():
    """Get or create the ChromaDB client (lazy initialization)."""
    global _chroma_client

    if _chroma_client is None:
        import chromadb

        logger.info(f"Initializing Local ChromaDB at: {settings.CHROMA_PERSIST_DIR}")
        _chroma_client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
        logger.info("✅ ChromaDB initialized")

    return _chroma_client


def _tenant_collection_name(collection_name: str, namespace: Optional[str]) -> str:
    """
    One Chroma collection PER tenant namespace. Chroma has no namespaces, so without this every
    workspace would share a single collection and retrieval would leak across tenants (LLM08).
    """
    import hashlib
    import re

    ns = re.sub(r"[^A-Za-z0-9_-]", "_", namespace or "proj_default")
    name = f"{collection_name}__{ns}"
    if len(name) > 63:  # Chroma limit; keep a stable, collision-free suffix
        name = f"{collection_name[:20]}__{hashlib.sha1(name.encode()).hexdigest()[:30]}"
    return name


def get_chroma_collection(collection_name: str = "feedback_embeddings", namespace: Optional[str] = None):
    """Get or create a ChromaDB collection (tenant-scoped when a namespace is given)."""
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=_tenant_collection_name(collection_name, namespace) if namespace else collection_name,
        metadata={"description": "Feedback item embeddings for AgentoPM"}
    )


# ── Unified Public Interface (OWASP LLM08 Namespaced) ─────────────────────────
def store_embeddings(
    texts: list[str],
    embeddings: list[list[float]],
    ids: list[str],
    metadatas: Optional[list[dict]] = None,
    collection_name: str = "feedback_embeddings",
    namespace: str = "proj_default"
):
    """
    Store text + embedding pairs in Pinecone with tenant namespace isolation.
    """
    store_type = settings.VECTOR_STORE_TYPE.lower()

    if store_type == "pinecone":
        index = get_pinecone_index()
        # Fetch expected index dimension (e.g. 1024 or 384)
        stats = index.describe_index_stats()
        target_dim = getattr(stats, "dimension", 1024) or 1024

        vectors = []
        meta_list = metadatas or [{}] * len(texts)
        for text_str, emb, doc_id, meta in zip(texts, embeddings, ids, meta_list):
            padded_emb = _pad_vector(emb, target_dim=target_dim)
            combined_meta = dict(meta or {})
            combined_meta["text"] = text_str
            vectors.append({
                "id": str(doc_id),
                "values": padded_emb,
                "metadata": combined_meta
            })

        # OWASP LLM08: Strictly isolate embeddings into the tenant's namespace
        index.upsert(vectors=vectors, namespace=namespace)
        logger.info(
            f"✅ Stored {len(texts)} embeddings in Pinecone Index '{settings.PINECONE_INDEX_NAME}' "
            f"[namespace='{namespace}']"
        )

    else:
        # Local ChromaDB Backup (tenant-scoped collection)
        collection = get_chroma_collection(collection_name, namespace)
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas or [{}] * len(texts)
        )
        logger.info(f"✅ Stored {len(texts)} embeddings in ChromaDB collection '{collection_name}'")


def search_similar(
    query_embedding: list[float],
    n_results: int = 50,
    collection_name: str = "feedback_embeddings",
    namespace: str = "proj_default",
    where: Optional[dict] = None
) -> dict:
    """
    Find the most similar items to a query embedding within the designated namespace.
    `where` is an optional exact-match metadata filter (e.g. {"run_id": "run_x"}) so a PRD is
    only grounded in the feedback of the run that produced it.
    Returns standard dict with 'documents', 'ids', 'distances', 'metadatas'.
    """
    store_type = settings.VECTOR_STORE_TYPE.lower()

    if store_type == "pinecone":
        index = get_pinecone_index()
        stats = index.describe_index_stats()
        target_dim = getattr(stats, "dimension", 1024) or 1024

        padded_query = _pad_vector(query_embedding, target_dim=target_dim)
        query_kwargs = {"vector": padded_query, "top_k": n_results,
                        "include_metadata": True, "namespace": namespace}
        if where:
            query_kwargs["filter"] = {k: {"$eq": v} for k, v in where.items()}
        res = index.query(**query_kwargs)

        documents = []
        doc_ids = []
        metadatas = []
        distances = []

        for match in res.matches:
            doc_ids.append(match.id)
            documents.append(match.metadata.get("text", "") if match.metadata else "")
            metadatas.append(match.metadata or {})
            distances.append(1.0 - (match.score or 0.0))

        return {
            "documents": [documents],
            "ids": [doc_ids],
            "metadatas": [metadatas],
            "distances": [distances]
        }

    else:
        # Local ChromaDB Backup (tenant-scoped collection)
        collection = get_chroma_collection(collection_name, namespace)
        count = collection.count()
        if count == 0:
            return {"documents": [[]], "ids": [[]], "metadatas": [[]], "distances": [[]]}
        kwargs = {"query_embeddings": [query_embedding], "n_results": min(n_results, count)}
        if where:
            kwargs["where"] = where if len(where) == 1 else {"$and": [{k: v} for k, v in where.items()]}
        return collection.query(**kwargs)


def clear_collection(
    collection_name: str = "feedback_embeddings",
    namespace: Optional[str] = "proj_default"
):
    """Clear vector store items within a specific tenant namespace."""
    store_type = settings.VECTOR_STORE_TYPE.lower()

    if store_type == "pinecone":
        try:
            index = get_pinecone_index()
            if namespace:
                index.delete(delete_all=True, namespace=namespace)
                logger.info(f"✅ Cleared Pinecone namespace '{namespace}' in Index '{settings.PINECONE_INDEX_NAME}'")
            else:
                index.delete(delete_all=True)
                logger.info(f"✅ Cleared entire Pinecone Index '{settings.PINECONE_INDEX_NAME}'")
        except Exception as e:
            logger.warning(f"Failed to clear Pinecone namespace '{namespace}': {e}")
    else:
        # Local ChromaDB Backup: delete ONLY this tenant's collection
        client = get_chroma_client()
        target = _tenant_collection_name(collection_name, namespace) if namespace else collection_name
        try:
            client.delete_collection(target)
            logger.info(f"Cleared ChromaDB collection '{target}'")
        except Exception:
            logger.info(f"Collection '{target}' doesn't exist")

