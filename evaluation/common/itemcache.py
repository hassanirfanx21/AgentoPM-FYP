# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A disk cache of finished items, keyed by the product's code fingerprint.
# WHY: A stopped run resumes without redoing work; a product change correctly invalidates it.
#      Invalid values (e.g. failed generations) are not stored.
# WORKS WITH: Used by adapter.py and C5.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
itemcache.py: per-item disk cache so a crashed or stopped run resumes instead of restarting.

The key always includes the hash of the frozen code/prompt set (lock.current_hash), so a cached AgentoPM output can never
be reused after the product code or prompts change.
"""
import hashlib
import json

from evaluation.common import config as _cfg

CACHE_DIR = _cfg.RESULTS_DIR / "runs" / "_item_cache"


def _key(namespace: str, parts, scope: str = "all") -> str:
    from evaluation.common import lock
    version = lock.product_hash() if scope == "product" else lock.current_hash()
    raw = json.dumps([namespace, parts, version], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cached(namespace: str, parts, compute, dump=lambda x: x, load=lambda x: x, scope: str = "all", valid=lambda v: True):
    """Return load(cache) if present, else dump(compute()) is stored and the fresh value returned."""
    path = CACHE_DIR / namespace / f"{_key(namespace, parts, scope)}.json"
    if path.exists():
        try:
            return load(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass                       # a damaged cache file is simply recomputed
    value = compute()
    if not valid(value):                 # e.g. an API failure fallback: use it once, never store it
        return value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dump(value)), encoding="utf-8")
    return value
