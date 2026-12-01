# Module Ownership: Abdul Hadi Saqib (Backend & Infra Lead)

**Subsystem:** Pipeline Stage 5 — Third-Party Integrations & Multi-Platform Publishing  
**Team Member:** Abdul Hadi Saqib  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)  

---

### Contained Files:
- `node.py`: Stage 5 Orchestrator ensuring only human-approved clusters are published.
- `jira_client.py`: Atlassian Jira Cloud REST API v3 integration with Story Point assignment and Notion backlinks.
- `notion_client.py`: Notion REST API block renderer (PRDs, Why-Builds, Conflict Reports).
- `notify.py`: Slack webhook broadcast notifier.

### Standards Enforced:
- **OWASP LLM05**: Output sanitization stripping stored XSS or malicious script payloads before external writes.
- **OWASP LLM06**: Enforces review verification gate; rejects publishing if not approved.

### How to Run / Debug:
```bash
python -m unittest tests/test_stage5.py
```
