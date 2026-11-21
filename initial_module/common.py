# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Small helpers used by several stages:
#       1. embed()        turns sentences into 384-number vectors (MiniLM, same model as the
#                         full AgentoPM), so "similar meaning" becomes "nearby vectors".
#       2. cosine()       measures how close two vectors are (1.0 = same meaning, 0 = unrelated).
#       3. problem_type() a simple keyword rule that says what KIND of problem a text describes
#                         (crash, slow, login failure, ...). Used for naming themes, choosing
#                         templates and by the Precedent Engine to tell "crashes" from "is slow".
# WHY:  Keeps each stage file short and focused on its own job.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import os
import re

import numpy as np

_MODEL = None
MODEL_NAME = "all-MiniLM-L6-v2"


def embed(texts: list[str]) -> np.ndarray:
    """Return one normalised 384-number vector per text."""
    global _MODEL
    if _MODEL is None:
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        os.environ.setdefault("TQDM_DISABLE", "1")
        try:  # hide the "Loading weights" progress bar
            from transformers.utils import logging as hf_logging
            hf_logging.disable_progress_bar()
            hf_logging.set_verbosity_error()
        except Exception:
            pass
        from sentence_transformers import SentenceTransformer
        try:  # use the copy already on disk, so no internet is needed
            _MODEL = SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:  # first time on a new machine: download it once
            _MODEL = SentenceTransformer(MODEL_NAME)
    return np.asarray(_MODEL.encode(texts, normalize_embeddings=True, show_progress_bar=False))


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom else 0.0


# Order matters: the first matching rule wins for a single text.
PROBLEM_RULES = [
    ("crash",            ["crash", "crashes", "crashing", "blank file"]),
    ("login failure",    ["login", "log in", "sso", "sign-on", "logged out", "logging me out"]),
    ("slow performance", ["slow", "forever", "ages", "takes over", "performance"]),
    ("wrong data",       ["wrong", "incorrect", "do not match", "does not match"]),
    ("broken feature",   ["fail", "error", "does nothing", "cannot", "broken", "not work"]),
    ("feature request",  ["add ", "would love", "would be", "please", "setting", "option"]),
]


def problem_type(text: str) -> str:
    t = text.lower()
    for kind, words in PROBLEM_RULES:
        if any(w in t for w in words):
            return kind
    return "other"


def majority_problem_type(texts: list[str]) -> str:
    """The problem type most texts in a theme agree on."""
    counts: dict[str, int] = {}
    for t in texts:
        k = problem_type(t)
        counts[k] = counts.get(k, 0) + 1
    return max(counts, key=counts.get)


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z\-]+", text.lower()))
