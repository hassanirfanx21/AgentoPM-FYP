# Module Ownership: Hassan Irfan (AI / LLM Lead)

**Subsystem:** Pipeline Stage 2 — Vector Embedding, BERTopic Clustering & RICE+AHP Prioritization  
**Team Member:** Hassan Irfan  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)  

---

### Contained Files:
- `node.py`: Stage 2 Orchestrator executing Steps 2A through 2E.
- `embedder.py`: Sentence-Transformers (`all-MiniLM-L6-v2`) generating 384-dimensional dense semantic vectors.
- `clusterer.py`: BERTopic clustering engine with UMAP dimensionality reduction and HDBSCAN density clustering.
- `scorer.py`: RoBERTa sentiment analysis (`cardiffnlp/twitter-roberta-base-sentiment-latest`), business impact scoring, and RICE parameter mapping.
- `rice_ahp.py`: Mathematical RICE engine, Saaty's 4x4 pairwise AHP matrix, Geometric Mean weights, and Consistency Ratio ($CR < 0.10$).
- `usage_matcher.py`: Telemetry alignment matching customer feature usage to feedback clusters.

### How to Run / Debug:
```bash
python -m unittest tests/test_stage2.py
python -c "from src.pipeline.stage2_analysis.rice_ahp import calculate_ahp_weights; print(calculate_ahp_weights({}))"
```
