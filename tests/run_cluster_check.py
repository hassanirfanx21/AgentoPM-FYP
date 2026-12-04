# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A small script to eyeball clustering on sample data.
# WHY: Handy while tuning the clusterer.
# WORKS WITH: stage2_analysis/clusterer.py.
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

embs = embed_texts(texts)
res = cluster_feedback(texts, embs)

clusters = res['clusters']
out_lines = []
out_lines.append(f"TOTAL CLUSTERS: {len(clusters)} | NOISE: {len(res['noise_indices'])}\n")
out_lines.append("=" * 80 + "\n")

for topic_id, items in clusters.items():
    kw = res['keywords'].get(topic_id, [])
    out_lines.append(f"CLUSTER #{topic_id} ({len(items)} items) | Keywords: {', '.join(kw[:6])}\n")
    for idx, text in items[:3]:
        out_lines.append(f"  [{idx}] {text[:100]}\n")
    out_lines.append("\n")

with open('tests/cluster_results.txt', 'w', encoding='utf-8') as f:
    f.writelines(out_lines)

print("Cluster analysis saved to tests/cluster_results.txt")
