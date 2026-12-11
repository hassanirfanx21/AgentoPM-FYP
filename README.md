# AgentoPM 🚀

> **Automated, Evidence-Based Feedback-to-Backlog Pipeline**  
> _Final Year Design Project (FYDP-I) — National University of Sciences & Technology (NUST), SEECS (BESE-14-A)_

---

## 🏛️ Project Governance & Team Division

| Role / Responsibility             | Team Member / Faculty       | Dedicated Codebase Directory                                                                                       |
| --------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| **AI / LLM Lead**                 | **Hassan Irfan**            | `src/pipeline/stage2_analysis/`, `src/pipeline/stage3_synthesis/`, `src/prompts/`                                  |
| **Backend & Infrastructure Lead** | **Abdul Hadi Saqib**        | `src/main.py`, `src/services/`, `src/pipeline/stage1_ingestion/`, `stage4_review/`, `stage5_output/`, `Dockerfile` |
| **Frontend & HCI Lead**           | **Muneeb Rifaq**            | `frontend/` (Next.js 14 App Router, Web Console, AHP Interactive Slider)                                           |
| **Project Advisor**               | **Dr. Hashir Moheed Kiani** | Academic Guidance & System Evaluation                                                                              |
| **Co-Advisor**                    | **Ayesha Kanwal**           | Architectural Review & Technical Evaluation                                                                        |

---

## 🌟 Overview & Problem Statement

Product Managers (PMs) spend **30% to 40% of their working hours** manually triaging customer tickets, reconciling complaints against analytics data, and writing specifications.

**AgentoPM** automates the entire feedback-to-backlog lifecycle across **5 explicit stages** and **10 named modules**:

1. **Multi-Format Ingestion**: Ingests support tickets (CSV), customer interview transcripts (TXT/DOCX), and architecture context (PDF) with **Zero AI cost**.
2. **Intelligence & Prioritization**: Dense embeddings (`all-MiniLM-L6-v2`), BERTopic clustering (`UMAP` + `HDBSCAN` + `c-TF-IDF`), RoBERTa sentiment frustration, and **RICE + AHP dynamic feature ranking**.
3. **Multi-Agent Synthesis**: Generates 8-section PRDs, Jira Epics & User Stories with Given/When/Then Gherkin criteria, 4-factor Fibonacci story points, engineer-facing Why-Build docs, and batched cross-PRD conflict detection.
4. **Human-in-the-Loop Review Gate (EU AI Act Art. 14)**: Mandatory pause checkpoint via LangGraph `interrupt()`. Zero autonomous external writes. PM approves, rejects, or defers per cluster.
5. **Live Ecosystem Publishing**: Pushes approved deliverables to **Jira Cloud REST v3**, **Notion API**, and **Slack Webhooks**.

---

## 🔬 Core Novelties: RICE + AHP & Namespaced Pinecone

- **RICE Feature Scoring**: Computes Reach, Impact, Confidence, and Effort:
  $$\text{RICE} = \frac{\text{Reach} \times \text{Impact} \times \text{Confidence}}{\text{Effort}}$$
- **Analytic Hierarchy Process (AHP)**: Allows the PM to define pairwise criteria trade-offs. The system constructs a reciprocal comparison matrix, computes dynamic weights via Saaty's Geometric Mean method, verifies the Consistency Ratio ($CR < 0.10$), and produces mathematically auditable backlog rankings.
- **OWASP LLM08 Namespace Partitioning**: Pinecone Cloud vector embeddings are strictly partitioned by tenant workspace ID (`namespace=f"proj_{project_id}"`), eliminating cross-tenant leakage.

---

## 🛡️ Regulatory & Security Standards Alignment

- **Pakistan PECA & Draft Personal Data Protection Bill (2023)**: Automated regex PII masking for emails, phone numbers, CNICs, and credit cards before LLM ingress (`src/services/guardrails.py`).
- **EU AI Act Article 14**: Enforced human oversight via the Stage 4 Human Review Gate before any write action.
- **NIST AI RMF**: Map (Clustering), Measure (RICE + AHP + RoBERTa), Manage (Precedents + Conflict Resolution).
- **OWASP Top 10 for LLM Applications**: Explicit mitigation for LLM01 (Prompt Injection), LLM02 (Sensitive Disclosure), LLM05 (Output Handling), LLM06 (Excessive Agency), LLM08 (Vector Weaknesses), LLM09 (Misinformation), and LLM10 (Unbounded Consumption).

---

## 🚀 Quick Start Guide

### 1. Backend Setup (FastAPI / Uvicorn)

```bash
# Clone the repository
git clone https://github.com/hassanirfanx21/AgentoPM.git
cd AgentoPM

# Create and activate virtual environment
python -m venv venv
.\venv\Scripts\activate   # Windows
# source venv/bin/activate # Mac/Linux

# Install dependencies (CPU Basic Safe — No GPU required)
pip install -r requirements.txt

# Configure environment variables (.env)
cp .env.example .env

# Run FastAPI backend server (Hugging Face Spaces & Local compatible)
python -m uvicorn src.main:app --reload --port 8000
```

- Interactive API Documentation (Swagger UI): `http://127.0.0.1:8000/docs`
- **Before sharing or deploying**, set `JWT_SECRET` and `APP_ENCRYPTION_KEY` in `.env` (see `.env.example`). Every API route except `/health`, sign-up and sign-in requires a login token, and Jira/Notion/Slack tokens are encrypted at rest.
- No Postgres? Set `USE_SQLITE=true` (or just leave `DATABASE_URL` unreachable) and the app uses `data/agentopm.db`. Review-gate state survives restarts via `data/checkpoints.db`.

### 2. Frontend Setup (Next.js 14)

```bash
# In a second terminal
cd frontend
npm install
npm run dev
```

- Open Web Console: `http://localhost:3000`

---

## 🧪 Testing

```bash
# Backend: 58 regression tests (auth, tenant isolation, review gate, guardrails, persistence).
# They use a throw-away SQLite DB and never call an LLM, Jira, Notion, Slack or Pinecone.
pytest tests/test_security_hardening.py tests/test_audit_fixes.py -q

# Frontend: type check + production build
cd frontend && npx tsc --noEmit && npm run build
```

See [`docs/SECURITY_AND_AUDIT.md`](./docs/SECURITY_AND_AUDIT.md) for the audit findings, the OWASP-LLM control map and the remaining known limitations.

---

## 🚢 Production Deployment

- **Backend**: Hosted on **Hugging Face Spaces (CPU Basic Tier)** via `Dockerfile` (Port `$PORT` / `7860`).
- **Frontend**: Hosted on **Vercel** (`frontend/`).

---

## 📖 Master Documentation

For the complete technical breakdown, mathematical formulas, and database ERDs, see:

- 📑 [**Master FYDP-I System Architecture Document**](./Stuff/SYSTEM_ARCHITECTURE_FYDP1.md)
- ⚙️ [**Setup & Execution Guide**](./How%20To%20Run.md)
