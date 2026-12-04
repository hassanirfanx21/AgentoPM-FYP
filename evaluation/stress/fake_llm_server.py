# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A fake Groq-compatible server that can fail, rate-limit, or return broken JSON on command.
# WHY: Lets us test failure handling without real quota or real outages.
# WORKS WITH: Started by run_stress.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
Groq-compatible fake LLM (OpenAI chat-completions shape) with fault injection, so stress tests cost no quota and
are repeatable. Point the app at it with GROQ_API_BASE=http://127.0.0.1:<port>.
Runtime knobs: POST /_config {"latency_ms":0,"p429":0,"p500":0,"p_malformed":0}; GET /_stats.
"""
import json
import random
import threading
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()
CFG = {"latency_ms": 0, "p429": 0.0, "p500": 0.0, "p_malformed": 0.0, "seed": 1}
STATS = {"requests": 0, "429": 0, "500": 0, "malformed": 0}
_rng = random.Random(1)
_lock = threading.Lock()

GOOD = {"epic_summary": "Fix crash on export", "epic_description": "Users report crashes.", "epic_priority": "High",
        "epic_labels": ["bug"], "source_ids": [],
        "stories": [{"summary": "Stop export crash",
                     "user_story": "As a user, I want export not to crash, so that I keep my data.",
                     "acceptance_criteria": ["Given a large file When I export Then it completes"], "labels": ["bug"],
                     "dependency_notes": "", "source_ids": [],
                     "rubric": {"technical_complexity": 2, "uncertainty": 1, "dependencies": 1, "testing_effort": 2}}]}


@app.post("/_config")
async def config(req: Request):
    body = await req.json()
    with _lock:
        CFG.update(body)
        _rng.seed(CFG.get("seed", 1))
        for k in STATS:
            STATS[k] = 0
    return CFG


@app.get("/_stats")
def stats():
    return STATS


@app.post("/openai/v1/chat/completions")
async def chat(req: Request):
    with _lock:
        STATS["requests"] += 1
        r1, r2, r3 = _rng.random(), _rng.random(), _rng.random()
    if CFG["latency_ms"]:
        time.sleep(CFG["latency_ms"] / 1000)
    if r1 < CFG["p429"]:
        STATS["429"] += 1
        return JSONResponse({"error": {"message": "rate_limit_exceeded", "type": "rate_limit"}}, 429,
                            headers={"retry-after": "1"})
    if r2 < CFG["p500"]:
        STATS["500"] += 1
        return JSONResponse({"error": {"message": "internal error"}}, 500)
    content = json.dumps(GOOD)
    if r3 < CFG["p_malformed"]:
        STATS["malformed"] += 1
        content = '{"stories": [ {"summary": "cut off'
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "fake",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def start(port: int = 8799):
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(cfg)
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    return server
