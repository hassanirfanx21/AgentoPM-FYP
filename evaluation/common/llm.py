# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Wraps every evaluation LLM call with a disk cache and retries, and provides the generator,
#       judge and rater models.
# WHY: Same question -> same answer and no extra quota; empty answers are never cached.
# WORKS WITH: Used by all components.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
llm.py: one place for every evaluation LLM call.

* generator()  = the SAME model AgentoPM uses (settings.GROQ_MODEL), used by baselines too, so a baseline
                 differs from AgentoPM only in workflow, never in model.
* judge()      = a DIFFERENT model family (config models.judge_model) at temperature 0 (limits self-preference bias).
* Every answer is cached on disk by hash(model, temperature, json_mode, prompt): re-runs are free,
  reproducible, and an interrupted run resumes where it stopped.
"""

import hashlib
import json
import time
from pathlib import Path

from evaluation.common.config import RESULTS_DIR, load_config

_CFG = load_config()
CACHE_DIR = RESULTS_DIR.parent / _CFG["models"]["llm_cache_dir"]


class CachedLLM:
    def __init__(self, role: str, model: str | None, temperature: float, json_mode: bool = False):
        from src.services.llm import get_llm
        self.role = role
        self.client = get_llm(temperature=temperature, json_mode=json_mode, model=model)
        self.model = self.client.model
        self.temperature = temperature
        self.json_mode = json_mode
        self.calls = 0
        self.cache_hits = 0

    def _path(self, prompt: str) -> Path:
        key = hashlib.sha256(f"{self.model}|{self.temperature}|{self.json_mode}|{prompt}".encode()).hexdigest()
        return CACHE_DIR / self.role / f"{key}.json"

    def complete(self, prompt: str) -> str:
        p = self._path(prompt)
        if p.exists():
            cached_text = json.loads(p.read_text(encoding="utf-8"))["text"]
            if cached_text:                                   # an empty answer is a failure, never reuse it
                self.cache_hits += 1
                return cached_text
        resp = None
        for attempt in range(5):
            try:
                resp = self.client.invoke(prompt)
                if (resp.content or "").strip():
                    break
                if attempt < 4:
                    time.sleep(3)
                    continue
                break
            except Exception as e:  # noqa: BLE001  (rate limits / transient provider errors)
                if attempt == 4:
                    raise
                time.sleep(5 * (attempt + 1))
        text = (resp.content or "").strip()
        self.calls += 1
        if not text:
            return text
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"model": self.model, "text": text}), encoding="utf-8")
        return text

    def complete_json(self, prompt: str) -> dict | list | None:
        from src.services.guardrails import extract_json_object
        text = self.complete(prompt)
        obj = extract_json_object(text)
        if obj is not None:
            return obj
        try:
            return json.loads(text)
        except Exception:
            return None


def generator(json_mode: bool = False) -> CachedLLM:
    return CachedLLM("generator", None, _CFG["models"]["temperature_generation"], json_mode)


def judge(json_mode: bool = True) -> CachedLLM:
    return CachedLLM("judge", _CFG["models"]["judge_model"], _CFG["models"]["temperature_judge"], json_mode)
