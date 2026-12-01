# Module Ownership: Abdul Hadi Saqib (Backend Lead) & Muneeb Rifaq (Frontend Lead)

**Subsystem:** Pipeline Stage 4 — Human Review Gate & Agency Enforcement  
**Team Leads:** Abdul Hadi Saqib (Backend Orchestration) & Muneeb Rifaq (PM Interface)  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)  

---

### Contained Files:
- `node.py`: Stage 4 Review Gate utilizing LangGraph `interrupt()` primitive.

### Standards Enforced:
- **EU AI Act Article 14**: Mandatory Human-in-the-Loop oversight.
- **OWASP LLM06**: Excessive Agency prevention — Zero autonomous external publishing to Jira or Notion.
- **Institutional Precedent Memory**: Logs human decisions (`APPROVED`, `REJECTED`, `DEFERRED`) to PostgreSQL database.

### How to Run / Debug:
```bash
python -c "from src.pipeline.stage4_review.node import run_review; print('Stage 4 Gate Ready')"
```
