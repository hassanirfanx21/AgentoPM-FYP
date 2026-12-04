#!/bin/bash
# One-shot EVAL pass (frozen lock required). Cheap components first, C3 last. Never edit hashed files while this runs.
# Annotation here is by three LLM raters (annotation_tools/llm_raters.py), NOT humans; results are tagged accordingly.
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
PY=./venv/Scripts/python.exe
LOG=evaluation/results/eval_chain.log
: > $LOG
step() { echo "=== $* $(date +%H:%M:%S)" >> $LOG; "$@" 2>&1 | grep -a "^===\|^[A-Za-z%(].* [0-9.-]* [0-9.-]* \|^[0-9.-]* [0-9.-]* [+-]\|kappa\|Kendall\|consensus\|STOP\|Traceback\|Error\|needs\|^{'metric'\|wrote\|^group" >> $LOG; }

step $PY -m evaluation.components.c1_clustering.run --split eval
for c in c6 c2 c5 c4; do
  step $PY -m evaluation.annotation_tools.export_sheets --component $c --split eval
  step $PY -m evaluation.annotation_tools.llm_raters --component $c
  step $PY -m evaluation.annotation_tools.agreement --component $c
done
step $PY -m evaluation.components.c6_precedent.run --split eval
step $PY -m evaluation.components.c2_subtheme.run --split eval
step $PY -m evaluation.components.c5_points.run --split eval
step $PY -m evaluation.components.c4_stories.run --split eval
step $PY -m evaluation.components.c3_prd.run --split eval --n-groups 10
echo "=== CHAIN DONE $(date +%H:%M:%S)" >> $LOG
