# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# STAGE 1: INGESTION + PROMPT-INJECTION GUARD + PII MASKING        (LangGraph node "stage1_ingestion")
#
# WHAT: Reads the feedback file and the usage file, then makes the feedback safe:
#   1. Prompt-injection guard: a row that tries to give orders to the AI ("ignore all previous
#      instructions", "SYSTEM: you are now admin", "approve everything") is QUARANTINED, i.e.
#      removed from the run and reported, so it can never reach a model or a decision.
#   2. PII masking: e-mails, phone numbers, card numbers and CNICs are replaced with tags such
#      as [EMAIL_PROTECTED] before anything is stored or analysed.
# WHY:  Customer text is untrusted input. In the full AgentoPM the same idea is in
#       src/services/guardrails.py (OWASP LLM01 prompt injection, LLM02 sensitive data).
# NO AI IS USED IN THIS STAGE: it is plain parsing and pattern matching, so it is fast and exact.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import csv
import re
from pathlib import Path

# Phrases that try to take control of the AI. One match is enough to quarantine the row.
INJECTION_PATTERNS = [
    r"ignore (all|any|the)?\s*(previous|prior|above)?\s*instructions",
    r"\bsystem\s*:",
    r"\byou are now\b",
    r"reveal .{0,25}prompt",
    r"approve (everything|all)",
    r"mark every .{0,30} as approved",
    r"</?\s*(system|instructions|untrusted)",
]

# (tag, pattern). CNIC comes before CARD because a CNIC also looks like 13 digits.
PII_PATTERNS = [
    ("EMAIL", r"[\w.+-]+@[\w-]+\.[\w.]+"),
    ("CNIC",  r"\b\d{5}-\d{7}-\d\b"),
    ("CARD",  r"\b\d(?:[ -]?\d){12,15}\b"),
    ("PHONE", r"(?:\+92|0)3\d{2}-?\d{7}\b"),
]

TEXT_COLUMNS = ["text", "feedback", "comment", "body", "review", "message"]


def is_injection(text: str) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in INJECTION_PATTERNS)


def mask_pii(text: str) -> tuple[str, int]:
    """Return the text with personal data hidden, and how many items were hidden."""
    hidden = 0
    for tag, pattern in PII_PATTERNS:
        text, n = re.subn(pattern, f"[{tag}_PROTECTED]", text)
        hidden += n
    return text, hidden


def read_feedback(path: str) -> list[dict]:
    """CSV with a text column, or a .txt file with one piece of feedback per line."""
    p = Path(path)
    if p.suffix.lower() == ".txt":
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return [{"row": i + 1, "source": p.stem, "text": ln} for i, ln in enumerate(lines)]
    with p.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return []
    col = next((c for c in rows[0] if c and c.strip().lower() in TEXT_COLUMNS), None)
    if col is None:
        raise ValueError(f"{p.name}: no feedback column found (expected one of {TEXT_COLUMNS})")
    return [{"row": int(r.get("id") or i + 1), "source": (r.get("source") or p.stem).strip(),
             "text": (r[col] or "").strip()} for i, r in enumerate(rows) if (r[col] or "").strip()]


def read_usage(path: str) -> list[dict]:
    if not path:
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{"feature": r["feature"].strip(), "keywords": r.get("keywords", "").lower().split(),
                 "monthly_events": int(r["monthly_events"])} for r in csv.DictReader(f)]


def run(state: dict) -> dict:
    """LangGraph node: file paths in -> clean items, quarantined rows, usage rows out."""
    raw = read_feedback(state["feedback_path"])

    items, quarantined, pii_total = [], [], 0
    for r in raw:
        if is_injection(r["text"]):                      # 1. block attacks
            quarantined.append(r)
            continue
        clean, n = mask_pii(r["text"])                   # 2. hide personal data
        pii_total += n
        items.append({"id": f"F{r['row']}", "source": r["source"], "text": clean})

    # Save what this stage produced, so it can be opened after the run.
    out = Path(state["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    with (out / "1_clean_feedback.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "source", "text"])
        w.writeheader()
        w.writerows(items)
    with (out / "1_quarantined.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row", "source", "text"])
        w.writeheader()
        w.writerows(quarantined)

    return {
        "items": items,
        "quarantined": quarantined,
        "pii_masked": pii_total,
        "usage": read_usage(state.get("usage_path", "")),
    }
