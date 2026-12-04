# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Quick check of clustering parameters on a sample.
# WHY: Used while tuning the clusterer.
# WORKS WITH: clusterer.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import sys
import logging
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(level=logging.INFO, format='%(message)s')

from src.pipeline.stage2_analysis.embedder import embed_texts
from src.pipeline.stage2_analysis.clusterer import cluster_feedback

df = pd.read_csv('tests/sample_data/large_realistic_feedback.csv')
texts = df['User Feedback'].tolist()

print(f'Embedding {len(texts)} feedback items...')
embs = embed_texts(texts)

res = cluster_feedback(texts, embs)

clusters = res['clusters']
print(f'\nTotal Clusters Found: {len(clusters)} (Noise items: {len(res["noise_indices"])})')
print('=' * 70)

for topic_id, items in clusters.items():
    kw = res['keywords'].get(topic_id, [])
    print(f"\nCLUSTER #{topic_id} ({len(items)} items) | Keywords: {', '.join(kw[:5])}")
    for idx, text in items[:3]:
        print(f"  [{idx}] {text[:90]}")
