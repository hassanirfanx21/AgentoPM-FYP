# Module Ownership: Hassan Irfan (AI / LLM Lead)

**Subsystem:** Pipeline Stage 3 — Autonomous Agentic Synthesis  
**Team Member:** Hassan Irfan  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)  

---

### Contained Files:
- `node.py`: Stage 3 Orchestrator coordinating Steps 3A through 3D.
- `prd_agent.py`: Generates 8-section Product Requirements Documents with cross-encoder reranked evidence quotes.
- `ticket_agent.py`: Generates Jira Epics and 3-5 child User Stories with acceptance criteria.
- `rubric_agent.py`: Evaluates story points (1, 2, 3, 5, 8) against High-Level Design (HLD) architecture rubrics.
- `whybuild_agent.py`: Produces engineering-facing persuasion briefs detailing technical value and trade-offs.
- `conflict_agent.py`: Detects architectural contradictions and cross-PRD dependency conflicts.

### How to Run / Debug:
```bash
python -m unittest tests/test_stage3.py
```
