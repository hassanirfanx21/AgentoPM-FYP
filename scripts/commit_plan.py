#!/usr/bin/env python3
# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Groups changed files by team owner and prints the git commands each owner should run.
# WHY: Keeps commits attributed to the right person in a three-person team.
# WORKS WITH: Reads TEAM_CODEBASE_MAP.md; never runs git itself.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
commit_plan.py: who commits what.

Groups every changed/untracked file by OWNER (from TEAM_CODEBASE_MAP.md) and prints ready-to-run
`git add` + `git commit` commands per owner. It never runs git add/commit itself.

Usage (from the repository root):
    python scripts/commit_plan.py                 # everyone
    python scripts/commit_plan.py --owner hassan  # only Hassan's files (hassan | hadi | muneeb | shared)
    python scripts/commit_plan.py --list          # just list files per owner

Rules live in OWNERSHIP below. The first matching rule wins, so more specific paths come first.
A file that matches no rule is shown under "UNASSIGNED": decide its owner and add a rule.
"""

import argparse
import fnmatch
import subprocess
import sys

OWNERS = {
    "hassan": "Hassan Irfan (AI / LLM)",
    "hadi": "Abdul Hadi Saqib (Backend & Infra)",
    "muneeb": "Muneeb Rifaq (Frontend & HCI)",
    "shared": "Shared / docs / tests (agree who commits)",
}

COMMIT_MESSAGES = {
    "hassan": "feat(ai): evidence-based scoring, clustering fixes, grounded PRD/Why-Build/stories, guardrails",
    "hadi": "feat(backend): auth + tenant isolation, durable runs, traceability API, audit log, integrations",
    "muneeb": "feat(frontend): guided UX, review gate with reasons, traceability page, accessibility, info tips",
    "shared": "docs/tests: security audit, regression tests, commit guide, env template",
}

# first match wins -----------------------------------------------------------------------------
OWNERSHIP = [
    # ---- frontend: Muneeb
    ("frontend/*", "muneeb"),
    # ---- AI / LLM: Hassan
    ("src/pipeline/stage2_analysis/*", "hassan"),
    ("src/pipeline/stage3_synthesis/*", "hassan"),
    ("src/prompts/*", "hassan"),
    ("src/services/guardrails.py", "hassan"),
    ("src/services/llm.py", "hassan"),
    ("src/services/vector_store.py", "hassan"),
    ("src/models/analysis.py", "hassan"),
    ("src/models/synthesis.py", "hassan"),
    # ---- backend / infra: Hadi
    ("src/main.py", "hadi"),
    ("src/config.py", "hadi"),
    ("src/services/*", "hadi"),
    ("src/pipeline/stage1_ingestion/*", "hadi"),
    ("src/pipeline/stage4_review/*", "hadi"),
    ("src/pipeline/stage5_output/*", "hadi"),
    ("src/pipeline/graph.py", "hadi"),
    ("src/pipeline/state.py", "hadi"),
    ("src/models/feedback.py", "hadi"),
    ("Dockerfile", "hadi"),
    ("docker-compose.yml", "hadi"),
    (".dockerignore", "hadi"),
    ("requirements.txt", "hadi"),
    (".env.example", "hadi"),
    # ---- shared
    ("tests/*", "shared"),
    ("docs/*", "shared"),
    ("scripts/*", "shared"),
    ("*.md", "shared"),
    (".gitignore", "shared"),
    (".claude/*", "shared"),
]


def changed_files() -> list[str]:
    out = subprocess.run(["git", "status", "--porcelain", "-uall"], capture_output=True, text=True, check=True).stdout
    files = []
    for line in out.splitlines():
        path = line[3:].strip().strip('"')
        if " -> " in path:                       # rename
            path = path.split(" -> ")[1]
        files.append(path)
    return files


def owner_of(path: str) -> str | None:
    for pattern, owner in OWNERSHIP:
        if fnmatch.fnmatch(path, pattern):
            return owner
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner", choices=list(OWNERS), help="only show this owner")
    ap.add_argument("--list", action="store_true", help="list files only, no commands")
    args = ap.parse_args()

    groups: dict[str, list[str]] = {k: [] for k in OWNERS}
    unassigned: list[str] = []
    for f in changed_files():
        o = owner_of(f)
        (groups[o] if o else unassigned).append(f)

    for key, label in OWNERS.items():
        if args.owner and args.owner != key:
            continue
        files = groups[key]
        print(f"\n=== {label}: {len(files)} file(s) ===")
        if not files:
            continue
        for f in files:
            print(f"   {f}")
        if not args.list:
            quoted = " ".join(f'"{f}"' for f in files)
            print("\n   # run these (review `git diff` first):")
            print(f"   git add {quoted}")
            print(f'   git commit -m "{COMMIT_MESSAGES[key]}"')

    if unassigned and not args.owner:
        print("\n=== UNASSIGNED (add a rule to OWNERSHIP) ===")
        for f in unassigned:
            print(f"   {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
