# Module Ownership: Abdul Hadi Saqib (Backend & Infra Lead)

**Subsystem:** Pipeline Stage 1 — Multi-Format Ingestion & Ingress Sanitization  
**Team Member:** Abdul Hadi Saqib  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)

---

### Contained Files:

- `node.py`: Stage 1 Orchestrator coordinating file extraction and PII/Security filtering.
- `parsers.py`: Multi-format deterministic parsers for CSV, TXT, DOCX, and PDF documents.

### Standards Enforced:

- Pakistan PECA 2016 & Draft Personal Data Protection Bill (PDPB 2023) Section 13 (Data Minimization).
- OWASP LLM01: Prompt Injection token scanning.
- OWASP LLM02: Automated PII redaction on all ingested text items.

### How to Run / Debug:

```bash
python -c "from src.pipeline.stage1_ingestion.parsers import parse_file; print(parse_file('tests/sample_data/sample_feedback.csv'))"
```
