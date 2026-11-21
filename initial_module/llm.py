# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# THE AI LAYER (Groq) WITH BACKUPS. AI is ON by default; --offline turns it off.
#
# WHAT: ask() / ask_json() send one prompt and return the answer plus WHO answered it.
#       They walk down a FALLBACK CHAIN of providers until one works:
#           1. main model   openai/gpt-oss-120b  on key 1, then key 2, key 3 ...   (GROQ_API_KEY(S))
#           2. backup model openai/gpt-oss-20b   on key 1, key 2 ...               (separate daily quota)
#       A provider that hits its daily limit (HTTP 429) is skipped for the rest of the run.
#       If EVERY provider fails, the function returns None and the calling stage uses its offline
#       template instead, and says so in the terminal. So the demo never breaks.
# WHERE THE AI IS USED:
#       Stage 2  names the themes and classifies the problem type      (1 call for all themes)
#       Stage 3  writes each PRD, epic, user stories and rubric scores  (1 call per theme)
#       Precedent Engine gate 2: "same root cause? YES/NO"             (1 small call per candidate)
#       Every AI answer is CHECKED by code: citations must be real rows, stories are linted,
#       rubric scores are clamped to 1-3, and invalid JSON moves on to the next provider.
# SECURITY: feedback is wrapped in <untrusted_feedback> tags (and "<", ">" inside it replaced) so a
#       review cannot close the tag and give orders. Keys come only from .env and are never printed.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import json
import os
import re
import threading
from pathlib import Path

MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]   # main, backup
ENABLED = True                                           # main.py sets False for --offline

_lock = threading.Lock()
_exhausted: set[str] = set()                              # providers that hit their daily limit
STATS = {"ok": 0, "failed_over": 0, "offline_fallbacks": 0, "used": {}}


def _keys() -> list[str]:
    """GROQ_API_KEY plus the comma-separated GROQ_API_KEYS pool, from the environment or .env."""
    env = dict(os.environ)
    for env_file in (Path(__file__).parent / ".env", Path(__file__).parent.parent / ".env"):
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    name, value = line.split("=", 1)
                    env.setdefault(name.strip(), value.strip().strip('"').strip("'"))
    keys = []
    for k in [env.get("GROQ_API_KEY", "")] + env.get("GROQ_API_KEYS", "").split(","):
        k = k.strip()
        if k and k not in keys and "your-groq" not in k:
            keys.append(k)
    return keys


class GroqProvider:
    def __init__(self, key: str, key_no: int, model: str):
        self.key, self.model = key, model
        self.label = f"groq key {key_no} / {model.split('/')[-1]}"

    def call(self, prompt: str, max_tokens: int) -> str:
        from groq import Groq
        client = Groq(api_key=self.key, max_retries=0, timeout=60)
        resp = client.chat.completions.create(
            model=self.model, temperature=0, max_tokens=max_tokens, reasoning_effort="low",
            messages=[{"role": "user", "content": prompt}])
        return (resp.choices[0].message.content or "").strip()


def build_providers() -> list:
    keys = _keys()
    return [GroqProvider(k, i, m) for m in MODELS for i, k in enumerate(keys, start=1)]


PROVIDERS = None   # built on first use; selftest.py replaces it with fake providers


def chain_description() -> str:
    providers = PROVIDERS if PROVIDERS is not None else build_providers()
    keys = len({p.label.split(" / ")[0] for p in providers})
    return f"{len(providers)} providers ({keys} keys x {len(MODELS)} models: {', '.join(MODELS)})"


def wrap_untrusted(text: str) -> str:
    return "<untrusted_feedback>" + text.replace("<", "‹").replace(">", "›") + "</untrusted_feedback>"


def _parse_json(text: str):
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    return json.loads(m.group(0)) if m else None


def _run_chain(prompt: str, max_tokens: int, want_json: bool):
    """Try each provider in order. Returns (answer, provider label) or (None, 'offline')."""
    global PROVIDERS
    if not ENABLED:
        return None, "offline"
    if PROVIDERS is None:
        PROVIDERS = build_providers()
    first = True
    for p in PROVIDERS:
        with _lock:
            if p.label in _exhausted:
                continue
        try:
            text = p.call(prompt, max_tokens)
            answer = _parse_json(text) if want_json else text
            if not answer:
                raise ValueError("empty or invalid answer")
            with _lock:
                STATS["ok"] += 1
                STATS["used"][p.label] = STATS["used"].get(p.label, 0) + 1
                if not first:
                    STATS["failed_over"] += 1
            return answer, p.label
        except Exception as e:  # 429 quota, network, bad JSON: try the next provider
            if "429" in str(e) or "rate_limit" in str(e):
                with _lock:
                    _exhausted.add(p.label)
            first = False
    with _lock:
        STATS["offline_fallbacks"] += 1
    return None, "offline"


def ask(prompt: str, max_tokens: int = 400):
    return _run_chain(prompt, max_tokens, want_json=False)


def ask_json(prompt: str, max_tokens: int = 3000):
    return _run_chain(prompt, max_tokens, want_json=True)
