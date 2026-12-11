# AgentoPM — Project Memory & System Architecture (FYDP-I Defense Edition)

**Defense Academic Year:** 2026–2027 (October 2026 Defense)  
**Institution:** National University of Sciences and Technology (NUST) SEECS  
**Department:** Department of Computing (BESE-14-A)  
**Project:** AgentoPM — Autonomous Agentic Product Management Platform  
**Status:** All 5 Stages Implemented, RICE + AHP Mathematical Formulation Wired, Pinecone Multi-Tenancy Operational, Verified  

---

## 1. Project Leadership & Division of Work

| Team Member | Role | Primary Responsibility | Dedicated Directory Subsystems |
| :--- | :--- | :--- | :--- |
| **Hassan Irfan** | AI / LLM Lead | State Orchestration, BERTopic, RICE+AHP Prioritization, PRD & Jira Agentic Synthesis, Evaluation | `src/pipeline/stage2_analysis/`, `src/pipeline/stage3_synthesis/`, `src/prompts/` |
| **Abdul Hadi Saqib** | Backend & Infra Lead | FastAPI Service, Pinecone Vector DB (LLM08 Namespace Partitioning), Guardrails (OWASP/PECA/PDPB), Postgres, Docker, CI/CD | `src/main.py`, `src/services/`, `stage1_ingestion/`, `stage4_review/`, `stage5_output/`, `Dockerfile` |
| **Muneeb Rifaq** | Frontend & HCI Lead | Next.js 14 Web UI, Interactive AHP Preference Weight Tuning Modal, Dynamic Prioritization Backlog, Telemetry | `frontend/` |
| **Dr. Hashir Moheed Kiani** | Advisor | Academic Guidance & Project Direction | Defense Committee |
| **Ayesha Kanwal** | Co-Advisor | Research Guidance & Evaluation Rigor | Defense Committee |

---

## 2. Core Mathematical & Algorithmic Architecture

### RICE + AHP Feature Prioritization (Saaty 1980 + Intercom)
- **Base RICE Calculation**:
  $$\text{RICE} = \frac{\text{Reach} \times \text{Impact} \times \text{Confidence}}{\text{Effort}}$$
- **AHP Pairwise Comparison Matrix ($4 \times 4$)**:
  $$\mathbf{A} = \begin{pmatrix} 1 & a_{12} & a_{13} & a_{14} \\ 1/a_{12} & 1 & a_{23} & a_{24} \\ 1/a_{13} & 1/a_{23} & 1 & a_{34} \\ 1/a_{14} & 1/a_{24} & 1/a_{34} & 1 \end{pmatrix}$$
- **Geometric Mean Weight Derivation**:
  $$w_i = \frac{\left( \prod_{j=1}^4 a_{ij} \right)^{1/4}}{\sum_{k=1}^4 \left( \prod_{j=1}^4 a_{kj} \right)^{1/4}}$$
- **Consistency Verification**:
  $$\lambda_{\max} = \frac{1}{n} \sum_{i=1}^n \frac{(\mathbf{A}\mathbf{w})_i}{w_i}, \quad CI = \frac{\lambda_{\max} - n}{n - 1}, \quad CR = \frac{CI}{RI_{n=4}} \quad (RI = 0.89)$$
  Strictly enforces $CR < 0.10$ to ensure transitivity and eliminate subjective bias.
- **Normalized Composite Score ($0.0 - 10.0$)**:
  $$S_k = 10 \cdot \left[ w_R \cdot \tilde{R}_k + w_I \cdot \tilde{I}_k + w_C \cdot \tilde{C}_k + w_E \cdot (1 - \tilde{E}_k) \right]$$

---

## 3. Technology Stack & Key Decisions

- **State Orchestration**: LangGraph (`StateGraph`) with explicit `interrupt()` at Stage 4 (Human Review Gate) complying with **EU AI Act Article 14**.
- **Vector Database**: **Pinecone Cloud** (`agentopm-index`, 384-dim cosine) with strict **Per-Tenant Namespace Isolation** (`namespace=f"proj_{project_id}"`) preventing cross-tenant leakage (**OWASP LLM08**).
- **Embeddings**: `sentence-transformers` (`all-MiniLM-L6-v2`, 384 dimensions).
- **Topic Clustering**: `BERTopic` with UMAP dimensionality reduction and HDBSCAN density clustering.
- **Sentiment Scoring**: `cardiffnlp/twitter-roberta-base-sentiment-latest` yielding continuous frustration scores $[0.0, 1.0]$.
- **Inference Provider**: Groq API (`openai/gpt-oss-120b` & `llama-3.3-70b-versatile`).
- **Data Protection & PII Guardrails**: Pre-inference anonymization regexes for CNIC, Email, Phone, Credit Card complying with **Pakistan PECA 2016** & **Draft Personal Data Protection Bill (PDPB 2023)**.
- **Frontend**: Next.js 14 App Router, TypeScript, Tailwind CSS, Lucide React icons, Glassmorphic UI with dynamic AHP preference tuning.

---

## 4. Pipeline Execution Map

```
Stage 1: Multi-Source Ingestion & PII Masking (Abdul Hadi)
    │
    ▼
Stage 2: Vector Embedding, BERTopic Clustering & RICE+AHP Prioritization (Hassan)
    │
    ▼
Stage 3: Agentic Synthesis: PRD, Jira Epics/Stories, Why-Build Docs, Conflict Matrix (Hassan)
    │
    ▼
Stage 4: Mandatory Human-in-the-Loop Review Gate [EU AI Act Art. 14] (Abdul Hadi)
    │
    ▼
Stage 5: Multi-Platform Publishing: Jira REST v3, Notion API, Webhook Broadcasts (Abdul Hadi)
```
