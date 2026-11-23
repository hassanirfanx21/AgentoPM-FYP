# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The single gateway to the Groq language models: key pool with failover and cool-downs,
#       retries with back-off, JSON repair, optional round-robin across keys.
# WHY: Free-tier keys hit rate limits; this keeps the pipeline running and keeps keys out of logs
#      and prompts.
# WORKS WITH: Every agent and the evaluation call it; reads keys from config.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
llm.py — Module 8 & AI Core: Centralized LLM Client Factory
========================================================================================
Lead Owner: Hassan Irfan (AI / LLM Lead)
Subsystem: LLM Inference & Provider Integration Layer
Standards Alignment:
  - OWASP LLM07: Zero credentials in prompts, centralized token loading
  - OWASP LLM10: Default model parameters and temperature constraints
========================================================================================
Purpose:
--------
Provides a unified factory function to obtain configured LangChain Groq LLM instances.
Every pipeline agent and node imports from here, guaranteeing consistent temperature,
JSON mode, and model selection without duplicated initialization code.

Usage:
------
    from src.services.llm import get_llm
    llm = get_llm()
    response = llm.invoke("What is the capital of France?")
    
    # Or with structured JSON mode:
    llm_json = get_llm(json_mode=True)
    response = llm_json.invoke("Return a JSON with name and age fields")
========================================================================================
"""

import os
import re
import json
import logging
from functools import lru_cache
from langchain_groq import ChatGroq
from src.config import settings

logger = logging.getLogger(__name__)

# Key rotation pool
_key_pool: list[str] = []
_current_key_idx: int = 0


def _init_key_pool():
    global _key_pool
    candidates = []
    
    # Check comma-separated GROQ_API_KEYS
    multi = os.getenv("GROQ_API_KEYS", "")
    if multi:
        for k in multi.split(","):
            if k.strip():
                candidates.append(k.strip())
                
    # Primary from settings/env
    if settings.GROQ_API_KEY:
        candidates.append(settings.GROQ_API_KEY.strip())

    # SECURITY: API keys must only come from the environment (.env / GROQ_API_KEYS).
    # Keys that used to be hard-coded here were published in git history and must be revoked.
    _key_pool = [k for k in dict.fromkeys(candidates) if k and k != "your-groq-api-key-here"]


_init_key_pool()


def get_current_key() -> str:
    global _current_key_idx, _key_pool
    if not _key_pool:
        _init_key_pool()
    return _key_pool[_current_key_idx] if _key_pool else settings.GROQ_API_KEY


_cooldown_until: dict[str, float] = {}   # key -> monotonic time when it may be used again


def _retry_after_seconds(err_str: str) -> float:
    """Parse Groq's 'Please try again in 1m2.5s' / '31.4s' / '850ms' hint (default 20 s)."""
    import re
    m = re.search(r"try again in\s+(?:(\d+)m)?\s*(\d+(?:\.\d+)?)(ms|s)", err_str)
    if not m:
        return 20.0
    mins = float(m.group(1) or 0)
    val = float(m.group(2)) / (1000.0 if m.group(3) == "ms" else 1.0)
    return min(120.0, mins * 60 + val)


def mark_key_cooldown(key: str, err_str: str) -> None:
    import time
    _cooldown_until[key] = time.monotonic() + _retry_after_seconds(err_str)


def rotate_groq_key() -> str:
    """Rotates to the next available API key in the pool on rate limit / 429."""
    global _current_key_idx, _key_pool
    if not _key_pool:
        _init_key_pool()
    if len(_key_pool) > 1:
        import time
        now = time.monotonic()
        # prefer the next key that is not cooling down; otherwise the one that frees up first
        order = [(_current_key_idx + i) % len(_key_pool) for i in range(1, len(_key_pool) + 1)]
        ready = [i for i in order if _cooldown_until.get(_key_pool[i], 0) <= now]
        _current_key_idx = ready[0] if ready else min(order, key=lambda i: _cooldown_until.get(_key_pool[i], 0))
        new_key = _key_pool[_current_key_idx]
        # never log any part of a key (even a prefix helps an attacker and ends up in shared logs)
        logger.warning(f"🔄 Switched Groq API key to pool slot {_current_key_idx + 1}/{len(_key_pool)}")
        return new_key
    return _key_pool[0] if _key_pool else ""


def _repair_json_string(s: str):
    """
    Repairs malformed JSON produced by LLMs (e.g. extra closing braces, trailing commas).
    """
    if not s or not isinstance(s, str):
        return None
    s = s.strip()
    
    # 1. Direct parse test
    try:
        json.loads(s)
        return s
    except Exception:
        pass
    
    # 2. Extract substring between first { and last }
    start = s.find('{')
    end = s.rfind('}')
    if start != -1 and end != -1 and end > start:
        candidate = s[start:end+1]
        try:
            json.loads(candidate)
            return candidate
        except Exception:
            pass
        
        # Test trimming extra trailing braces: e.g. ...}} -> ...}
        candidate_trimmed = candidate
        while candidate_trimmed.endswith("}}"):
            candidate_trimmed = candidate_trimmed[:-1]
            try:
                json.loads(candidate_trimmed)
                return candidate_trimmed
            except Exception:
                pass
                
        # Also handle trailing commas before } or ]
        candidate_clean = re.sub(r",\s*([\]\}])", r"\1", candidate_trimmed)
        try:
            json.loads(candidate_clean)
            return candidate_clean
        except Exception:
            pass

    return None


import threading as _threading

_rr_lock = _threading.Lock()
_rr_next = 0


def next_ready_key() -> str:
    """Round-robin over the pool, skipping keys that are cooling down (thread-safe). Used when LLM_ROUND_ROBIN=1 so that
    parallel workers really use different keys at the same moment instead of all sharing one 'current' key."""
    global _rr_next
    import time
    if not _key_pool:
        _init_key_pool()
    with _rr_lock:
        now = time.monotonic()
        n = len(_key_pool)
        order = [(_rr_next + i) % n for i in range(n)]
        ready = [i for i in order if _cooldown_until.get(_key_pool[i], 0) <= now]
        i = ready[0] if ready else min(order, key=lambda j: _cooldown_until.get(_key_pool[j], 0))
        _rr_next = (i + 1) % n
        return _key_pool[i]


class RobustGroqClient:
    """
    Wrapper around ChatGroq that intercepts 429 / Rate Limit / TPD errors
    and automatically fails over to the next key in the pool with zero downtime.
    Also handles 400 json_validate_failed by repairing failed_generation
    or falling back to non-enforced JSON completion.
    """
    def __init__(self, temperature: float = 0.3, json_mode: bool = False, max_retries: int = 3, model: str | None = None):
        self.model = model or settings.GROQ_MODEL     # an explicit model lets the evaluation use a separate judge
        self.temperature = temperature
        self.json_mode = json_mode
        self.max_retries = max_retries
        self._llm = None
        self._build_client()

    def _build_client(self, force_no_json: bool = False, key: str | None = None):
        k = key or get_current_key()
        kwargs = {
            "api_key": k,
            "model": self.model,
            "temperature": self.temperature,
            "max_retries": 0,   # our loop rotates keys; the SDK would otherwise sleep up to 30 s per 429
            "max_tokens": 4096,
        }
        if os.getenv("GROQ_API_BASE"):
            kwargs["groq_api_base"] = os.getenv("GROQ_API_BASE")   # e.g. the stress-test fake LLM server
        if self.json_mode and not force_no_json:
            kwargs["model_kwargs"] = {"response_format": {"type": "json_object"}}
        client = ChatGroq(**kwargs)
        if key is not None:
            return client                 # per-call client (round-robin mode): do not touch shared state
        self._llm = client

    def _invoke_round_robin(self, *args, **kwargs):
        import time
        last = None
        for attempt in range(max(len(_key_pool) * 3, 6)):
            key = next_ready_key()
            wait = _cooldown_until.get(key, 0) - time.monotonic()
            if wait > 0:
                time.sleep(min(wait, 30))
            try:
                return self._build_client(key=key).invoke(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                low = str(e).lower()
                if "429" in str(e) or "rate limit" in low or "rate_limit" in low or "tokens per" in low:
                    mark_key_cooldown(key, str(e))
                    last = e
                    continue
                raise
        raise last

    def invoke(self, *args, **kwargs):
        import random
        import time

        if os.getenv("LLM_ROUND_ROBIN") == "1" and len(_key_pool) > 1:
            return self._invoke_round_robin(*args, **kwargs)
        attempts = max(len(_key_pool) * 2, 4)
        for attempt in range(attempts):
            try:
                return self._llm.invoke(*args, **kwargs)
            except Exception as e:
                err_str = str(e)
                low = err_str.lower()
                is_rate_limit = (
                    "429" in err_str or "rate_limit" in low or "rate limit" in low
                    or "tokens per day" in low or "tokens per minute" in low or "tpd" in low
                )
                if is_rate_limit:
                    mark_key_cooldown(get_current_key(), err_str)
                    if len(_key_pool) > 1:
                        logger.warning(f"⚠️ Groq rate limit: {err_str[:120]}. Failing over to next key...")
                        rotate_groq_key()
                        self._build_client()
                    if attempt < attempts - 1:
                        # Exponential backoff with jitter (LLM10): 1s, 2s, 4s ... capped at 20s
                        wait_for_key = max(0.0, _cooldown_until.get(get_current_key(), 0) - time.monotonic())
                        delay = max(min(2 ** attempt, 20), min(wait_for_key, 30)) + random.uniform(0, 0.5)
                        logger.warning(f"   Backing off {delay:.1f}s (attempt {attempt + 1}/{attempts})")
                        time.sleep(delay)
                        continue

                # Handle Groq 400 json_validate_failed
                is_json_fail = (
                    "json_validate_failed" in err_str or
                    "Failed to generate JSON" in err_str or
                    ("400" in err_str and "json" in err_str.lower())
                )
                if is_json_fail:
                    logger.warning(f"⚠️ Groq json_validate_failed caught. Attempting repair from failed_generation...")
                    # 1. Try extracting failed_generation from exception
                    failed_gen = None
                    if hasattr(e, "body") and isinstance(e.body, dict):
                        failed_gen = e.body.get("error", {}).get("failed_generation")
                    if not failed_gen and hasattr(e, "response"):
                        try:
                            data = e.response.json()
                            failed_gen = data.get("error", {}).get("failed_generation")
                        except Exception:
                            pass
                    if not failed_gen:
                        m = re.search(r"'failed_generation':\s*(['\"])(.*?)\1(?:,\s*'|\})", err_str, re.DOTALL)
                        if m:
                            try:
                                failed_gen = m.group(2).encode().decode('unicode_escape')
                            except Exception:
                                failed_gen = m.group(2)

                    if failed_gen:
                        repaired = _repair_json_string(failed_gen)
                        if repaired:
                            logger.info("✅ Successfully repaired failed_generation JSON!")
                            from langchain_core.messages import AIMessage
                            return AIMessage(content=repaired)

                    # 2. Fallback: retry with non-json mode so Groq does not reject the response
                    try:
                        logger.warning("🔄 Retrying request without strict json_object enforcement...")
                        self._build_client(force_no_json=True)
                        res = self._llm.invoke(*args, **kwargs)
                        self._build_client()  # restore
                        return res
                    except Exception as fallback_err:
                        logger.error(f"Fallback without json_mode failed: {fallback_err}")
                        self._build_client()

                raise e
        return self._llm.invoke(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._llm, name)


def get_llm(
    temperature: float = 0.3,
    json_mode: bool = False,
    max_retries: int = 3,
    model: str | None = None
) -> RobustGroqClient:
    """
    Get an auto-rotating, fault-tolerant Groq LLM client.
    """
    return RobustGroqClient(temperature=temperature, json_mode=json_mode, max_retries=max_retries, model=model)


def get_llm_with_structured_output(output_schema):
    """
    Get an LLM that returns structured Pydantic output.
    
    Uses LangChain's .with_structured_output() which adds
    schema validation and automatic retries.
    
    Args:
        output_schema: A Pydantic BaseModel class defining the expected output
    
    Returns:
        An LLM that returns instances of the output_schema
    
    Example:
        class ClusterName(BaseModel):
            name: str
            description: str
        
        llm = get_llm_with_structured_output(ClusterName)
        result = llm.invoke("Name this cluster: export, download, failed")
        print(result.name)  # "Export Flow Issues"
    """
    base_llm = get_llm(temperature=0.2)  # Lower temp for structured output
    return base_llm.with_structured_output(output_schema)


def get_llm_concurrency() -> int:
    """
    How many LLM calls to run in parallel. More keys means more headroom; capped to stay polite.
    Override with LLM_CONCURRENCY. Rate-limit handling (cooldowns, key rotation) is in RobustGroqClient.
    """
    import os
    env = os.getenv("LLM_CONCURRENCY", "").strip()
    if env.isdigit() and int(env) > 0:
        return min(8, int(env))
    if not _key_pool:
        _init_key_pool()
    return max(2, min(4, len(_key_pool)))
