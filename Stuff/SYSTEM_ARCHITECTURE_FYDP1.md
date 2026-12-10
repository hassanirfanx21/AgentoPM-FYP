# AgentoPM — Complete System Architecture & FYDP-I Defense Specification
**Automated, Evidence-Based Customer Feedback-to-Backlog Pipeline**  
**National University of Sciences & Technology (NUST), SEECS — BESE-14-A (October 2026)**

---

## 🏛️ Project Governance & Team Division

| Role / Responsibility | Team Member / Faculty | Primary Codebase Ownership |
|---|---|---|
| **AI / LLM Lead** | **Hassan Irfan** | `src/pipeline/stage2_analysis/`, `src/pipeline/stage3_synthesis/`, `src/prompts/` |
| **Backend & Infrastructure Lead** | **Abdul Hadi Saqib** | `src/main.py`, `src/services/`, `src/pipeline/stage1_ingestion/`, `stage4_review/`, `stage5_output/`, `Dockerfile` |
| **Frontend & HCI Lead** | **Muneeb Rifaq** | `frontend/` (Next.js 14 App Router, UI Components, State, AHP Sliders) |
| **Project Advisor** | **Dr. Hashir Moheed Kiani** | Academic Oversight & Defense Guidance |
| **Co-Advisor** | **Ayesha Kanwal** | Architectural Review & Technical Evaluation |

---

## 🎯 1. Executive Summary & Problem Validation

Product Managers (PMs) spend between **30% and 40% of their working hours** manually triaging customer tickets, reconciling complaint volumes against telemetry analytics, and writing product requirement documents and Jira tickets.

AgentoPM transforms raw, multi-format feedback into mathematically ranked themes, formal Product Requirement Documents (PRDs), Jira Epics/Stories with Gherkin acceptance criteria, and Notion documentation — strictly guarded by an explicit **Stage 4 Human-in-the-Loop Review Gate**.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                   5-STAGE PIPELINE                                     │
│                                                                                        │
│  [Stage 1: Ingestion]  ──► [Stage 2: Intelligence]  ──► [Stage 3: Synthesis]           │
│  CSV/DOCX/TXT/PDF           BERTopic + RICE + AHP        PRDs, Jira Stories, Conflicts │
│  (Pure Parsing, Zero AI)    Pinecone Isolated Namespaces 4-Factor Rubric               │
│                                                                      │                 │
│                                                                      ▼                 │
│  [Stage 5: Live Output] ◄── [Stage 4: Human Review Gate] ◄───────────┘                 │
│  Jira Cloud REST v3          EU AI Act Art. 14 / OWASP LLM06                           │
│  Notion API & Slack          Zero Autonomous Writes; PM Approves / Rejects / Defers    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🧩 2. The 10 Named Modules & System Architecture

| Module ID | Module Name | Lead Owner | Primary File(s) | Role & Capabilities |
|---|---|---|---|---|
| **M1** | **Auth & Workspace Scoping** | Abdul Hadi Saqib | `src/services/auth.py`, `src/main.py` | Multi-tenant user login, PBKDF2 hashing, JWT tokens, project workspace isolation. |
| **M2** | **Multi-Format Ingestion** | Abdul Hadi Saqib | `src/pipeline/stage1_ingestion/` | Deterministic parsing of CSV, TXT transcripts, DOCX notes, and PDF architecture docs (Zero AI). |
| **M3** | **Theme Discovery & Clustering** | Hassan Irfan | `src/pipeline/stage2_analysis/clusterer.py` | Dense vector embedding (`all-MiniLM-L6-v2`) + BERTopic (UMAP + HDBSCAN Leaf + c-TF-IDF). |
| **M4** | **Feature Ranking (RICE + AHP)** | Hassan Irfan | `src/pipeline/stage2_analysis/rice_ahp.py` | Mathematical RICE scoring combined with Saaty's Analytic Hierarchy Process (AHP) pairwise matrix tuner. |
| **M5** | **PRD Generation Engine** | Hassan Irfan | `src/pipeline/stage3_synthesis/prd_agent.py` | 8-section industry-standard PRDs with Confidence Ledger and Cross-Encoder neural RAG quotes. |
| **M6** | **Tickets & Complexity Rubric** | Hassan Irfan | `src/pipeline/stage3_synthesis/ticket_agent.py` | Jira Epics and User Stories with Given/When/Then Gherkin criteria and 4-factor Fibonacci points. |
| **M7** | **Human Review Gate** | Muneeb Rifaq / Abdul Hadi Saqib | `src/pipeline/stage4_review/node.py` | LangGraph `interrupt()` pause gate; enforces human agency before any third-party external write. |
| **M8** | **Institutional Memory** | Abdul Hadi Saqib / Hassan Irfan | `src/services/precedent_store.py` | PostgreSQL precedent store tracking historical PM approvals/rejections and complaint volume deltas. |
| **M9** | **Cross-PRD Conflict Detection** | Hassan Irfan | `src/pipeline/stage3_synthesis/conflict_agent.py` | Batched cross-feature contradiction analysis (scope overlaps, shared DB locks, UX clashes). |
| **M10** | **Third-Party Integration Output** | Abdul Hadi Saqib | `src/pipeline/stage5_output/` | Live publishing to Jira Cloud REST v3, Notion structured blocks, and Slack webhook team alerts. |

---

## ⚖️ 3. Mathematical Prioritization Deep-Dive: RICE + AHP

Previously, feature prioritization relied on fixed weightings. AgentoPM now implements a **defense-grade dual-layer framework**:
1. **RICE (Base Feature Metric)**: Quantifies Reach, Impact, Confidence, and Effort.
2. **AHP (Analytic Hierarchy Process)**: Dynamically derives mathematical criteria weights based on PM pairwise preference trade-offs.

### 1. RICE Base Formulation

$$\text{RICE Score} = \frac{\text{Reach} \times \text{Impact} \times \text{Confidence}}{\text{Effort}}$$

- **Reach ($R \in [1.0, 10.0]$)**:
  $$\text{Reach} = \min\left( \frac{\text{Cluster Mentions}}{\text{Total Items}} \times 10.0 + \text{Telemetry Bonus}, 10.0 \right)$$
- **Impact ($I \in [1.0, 10.0]$)**:
  $$\text{Impact} = (0.70 \times \text{Business Tier Score}) + (0.30 \times \text{RoBERTa Frustration Score})$$
  *(Core Workflow = 10.0, Growth = 6.0, Nice to Have = 3.0)*
- **Confidence ($C \in [0.4, 1.0]$)**:
  Reflects evidence strength across multi-modal data sources (High = 0.95, Medium = 0.75, Low = 0.50).
- **Effort ($E \in [1.0, 10.0]$)**:
  Estimated engineering difficulty based on architectural dependencies and story point scope.

### 2. AHP Dynamic Weighting Engine (Saaty's Method)

The PM completes pairwise comparisons across 4 criteria: **Reach ($C_1$), Impact ($C_2$), Confidence ($C_3$), and Feasibility/Inverse Effort ($C_4$)**.

This constructs a reciprocal $4 \times 4$ comparison matrix $A$:
$$A = \begin{bmatrix} 1 & a_{12} & a_{13} & a_{14} \\ 1/a_{12} & 1 & a_{23} & a_{24} \\ 1/a_{13} & 1/a_{23} & 1 & a_{34} \\ 1/a_{14} & 1/a_{24} & 1/a_{34} & 1 \end{bmatrix}$$

**Weight Calculation via Geometric Mean (Logarithmic Least Squares):**
$$r_i = \left( \prod_{j=1}^{4} a_{ij} \right)^{1/4}, \quad w_i = \frac{r_i}{\sum_{k=1}^{4} r_k}$$

**Consistency Verification:**
1. Compute principal eigenvalue: $\lambda_{\max} = \frac{1}{n} \sum_{i=1}^{n} \frac{(A \cdot w)_i}{w_i}$
2. Consistency Index: $CI = \frac{\lambda_{\max} - n}{n - 1}$
3. Consistency Ratio: $CR = \frac{CI}{RI_4}$ *(where $RI_4 = 0.90$)*
- **Consistency Guarantee**: If $CR < 0.10$, preferences are transitive and mathematically sound. If $CR \ge 0.10$, an alert notifies the PM of contradictory preferences.

**Composite Priority Score:**
$$\text{Priority} = (w_R \cdot R) + (w_I \cdot I) + (w_C \cdot [C \times 10]) + (w_E \cdot [10 - E])$$

---

## 🗄️ 4. Data Storage Architecture & Pinecone Namespacing

### 1. Vector Store: Pinecone Cloud (OWASP LLM08 Compliant)
- **Primary Cloud Store**: Pinecone Cloud Index (`agentopm-index`).
- **OWASP LLM08 (Vector/Embedding Weaknesses)**: In multi-tenant environments, storing all embeddings in a shared global space risks cross-tenant data leakage during k-NN queries.
- **Architectural Solution**: Every Pinecone operation explicitly passes a `namespace` parameter derived from the workspace ID:
  ```python
  index.upsert(vectors=vectors, namespace=f"proj_{project_id}")
  index.query(vector=query_vec, top_k=50, namespace=f"proj_{project_id}")
  ```
- **Local Fallback**: ChromaDB PersistentClient (`data/chromadb`) remains available for offline development.

### 2. Relational Store: Supabase PostgreSQL
- `users`: User identity and PBKDF2 password hashes.
- `projects`: Workspace multi-tenancy and project context.
- `project_integrations`: Encrypted credential tokens for Jira, Notion, and Slack.
- `project_hld_docs`: Architecture blueprints and system module schemas.
- `decisions_precedents`: Institutional memory recording approval/rejection reasons, priority scores, and complaint counts at decision time.

---

## 🛡️ 5. Security, Regulatory & Standards Mapping

| Standard / Framework | Regulatory Scope | AgentoPM Implementation Mechanism |
|---|---|---|
| **Pakistan PECA & Draft PDPB 2023** | Data minimization & user privacy protection | `src/services/guardrails.py`: Automated PII regex masking for emails, phone numbers, CNICs, and credit cards before LLM ingress. |
| **EU AI Act Article 14** | Human oversight and agency safeguards | `src/pipeline/stage4_review/node.py`: Mandatory pause gate. Zero autonomous publishing without human approval. |
| **NIST AI RMF** | Map, Measure, Manage trustworthy AI | Map (BERTopic clustering), Measure (RICE + AHP + RoBERTa), Manage (Precedent Store + Conflict Detector). |
| **OWASP LLM01** | Prompt Injection | Input token scanning + `<untrusted_feedback>` XML boundary isolation. |
| **OWASP LLM02** | Sensitive Information Disclosure | Pre-LLM PII anonymization (`[EMAIL_PROTECTED]`, `[GOVT_ID_PROTECTED]`). |
| **OWASP LLM05** | Improper Output Handling | Strict Pydantic BaseModel validation and markdown backtick sanitization. |
| **OWASP LLM06** | Excessive Agency | Stage 4 review gate prohibits direct unapproved writes to Jira/Notion. |
| **OWASP LLM08** | Vector Weaknesses | Pinecone per-project namespace partitioning prevents cross-tenant embedding retrieval. |
| **OWASP LLM09** | Misinformation & Hallucination | HLD Module Check: forces LLM to debug existing modules or ground new modules in the uploaded HLD. |
| **OWASP LLM10** | Unbounded Consumption | LangGraph deterministic graph boundaries, timeout caps, and noise-gate filtering (threshold < 4.0). |

---

## 🚀 6. Production Deployment Plan

- **Backend API**: Hosted on **Hugging Face Spaces (CPU Basic Tier)** using Docker (`Dockerfile`).
  - Standard port binding via `$PORT` or `7860`.
  - CPU-safe local inference: `all-MiniLM-L6-v2` (~90MB), `twitter-roberta-base-sentiment-latest` (~200MB), `ms-marco-MiniLM-L-6-v2` (~22MB).
  - No GPU or ZeroGPU quota dependencies required.
- **Frontend Console**: Hosted on **Vercel** (`frontend/`).
  - Next.js 14 App Router, TypeScript, TailwindCSS dark-mode tokens.
  - Connects to backend via environment variable `NEXT_PUBLIC_API_URL`.

---

## 📂 7. Modular Repository Directory Structure

```
AgentoPM/
├── Dockerfile                   # Hugging Face Spaces & Container Deployment
├── requirements.txt             # Python dependencies (Pinecone, LangGraph, PyTorch CPU)
├── .env.example                 # Environment configuration template
├── README.md                    # Single Source-of-Truth Project Defense Guide
│
├── src/                         # BACKEND & AI PIPELINE (Leads: Abdul Hadi Saqib & Hassan Irfan)
│   ├── main.py                  # Module 1 & API Gateway (FastAPI, Auth, AHP Endpoints)
│   ├── config.py                # Typed settings loaded from .env
│   │
│   ├── models/                  # Shared Pydantic data schemas
│   │   ├── analysis.py          # ScoredCluster, RICEScores, AHPWeights, Stage2Report
│   │   ├── feedback.py          # FeedbackItem, IngestionResult, DataSource
│   │   └── synthesis.py         # GeneratedPRD, GeneratedTickets, PrecedentEntry
│   │
│   ├── services/                # Cross-cutting platform infrastructure
│   │   ├── auth.py              # Module 1: PBKDF2 authentication & workspace scoping
│   │   ├── database.py          # SQLAlchemy PostgreSQL connection pool
│   │   ├── vector_store.py      # Module 8: Pinecone Cloud namespaced vector storage
│   │   ├── guardrails.py        # Module 8: PII masking & OWASP Top 10 security
│   │   ├── llm.py               # Groq ChatGroq LLM provider
│   │   ├── precedent_store.py   # Module 8: Institutional decision memory store
│   │   └── progress.py          # Real-time SSE stage progress tracker
│   │
│   ├── prompts/                 # Guardrailed LLM system prompt templates
│   │   ├── business_impact.py   # Core Workflow vs Growth classification prompt
│   │   ├── cluster_naming.py    # LLM theme title and executive summary prompt
│   │   ├── prd_generation.py    # RTCE 8-section PRD prompt with HLD constraints
│   │   ├── ticket_generation.py # Jira Gherkin Given/When/Then breakdown prompt
│   │   ├── conflict_detection.py# Batched cross-PRD conflict evaluation prompt
│   │   └── whybuild.py          # Engineer-facing justification prompt
│   │
│   └── pipeline/                # 5-STAGE LANGGRAPH PIPELINE
│       ├── graph.py             # Master StateGraph wiring & interrupt checkpointer
│       ├── state.py             # PipelineState schema definition
│       │
│       ├── stage1_ingestion/    # Module 2: Multi-format parsing (CSV, TXT, DOCX, PDF)
│       ├── stage2_analysis/     # Modules 3 & 4: BERTopic, RoBERTa, RICE + AHP
│       │   ├── clusterer.py     # UMAP + HDBSCAN + c-TF-IDF topic clustering
│       │   ├── embedder.py      # all-MiniLM-L6-v2 dense vector embedder
│       │   ├── scorer.py        # Sentiment frustration & business impact scorer
│       │   ├── rice_ahp.py      # RICE + Analytic Hierarchy Process engine
│       │   └── usage_matcher.py # 2x2 Telemetry-Complaint Matrix classifier
│       │
│       ├── stage3_synthesis/    # Modules 5, 6 & 9: Multi-Agent Synthesis
│       │   ├── prd_agent.py     # PRD generation with Cross-Encoder RAG reranking
│       │   ├── ticket_agent.py  # Epic and User Story generation
│       │   ├── rubric_agent.py  # 4-Factor Fibonacci Complexity Rubric (1-3 scale)
│       │   ├── conflict_agent.py# Batched cross-PRD conflict detector
│       │   └── whybuild_agent.py# Technical debt & architectural justification doc
│       │
│       ├── stage4_review/       # Module 7: Human Review Gate (interrupt_before)
│       │   └── node.py          # Pauses for PM approval; zero AI decisions
│       │
│       └── stage5_output/       # Module 10: Third-Party Integrations
│           ├── jira_client.py   # Jira Cloud REST API v3 (Epics, Stories, Points)
│           ├── notion_client.py # Notion API (PRD, Why-Build & Conflict pages)
│           └── notify.py        # Slack webhook broadcast notifier
│
├── frontend/                    # FRONTEND WEB CONSOLE (Lead: Muneeb Rifaq)
│   ├── src/
│   │   ├── app/                 # Next.js 14 App Router pages
│   │   │   ├── page.tsx         # Priority Backlog Dashboard with RICE chips & AHP tuner
│   │   │   ├── review/          # Stage 4 Human Review Gate console
│   │   │   ├── prd/             # Interactive PRD viewer
│   │   │   ├── conflicts/       # Cross-PRD conflict resolution viewer
│   │   │   ├── precedents/      # Institutional precedent search dashboard
│   │   │   ├── projects/        # Workspace switcher & HLD manager
│   │   │   └── login/           # Authentication screen
│   │   ├── components/          # Reusable UI widgets
│   │   │   ├── AHPPreferenceModal.tsx # Interactive pairwise preference tuner
│   │   │   ├── Header.tsx       # Live pipeline status badge & workspace switcher
│   │   │   ├── Sidebar.tsx      # Navigation drawer
│   │   │   └── NewRunModal.tsx  # Multi-file feedback dropzone uploader
│   │   └── lib/                 # Frontend client services
│   │       ├── api.ts           # FastAPI backend HTTP client
│   │       └── types.ts         # TypeScript interface definitions
│   └── package.json
│
└── tests/                       # TEST SUITES & BENCHMARKS
    ├── test_full_pipeline.py    # Headless end-to-end 5-stage pipeline test
    ├── test_full_precedent_pipeline.py # Institutional memory integration test
    ├── test_live_integrations.py# Live Jira, Notion, and Slack publishing test
    └── sample_data/             # Ground-truth test datasets (135 items, telemetry, HLD)
```

---

## 🏁 8. Verification & Execution Guide

### 1. Execute Self-Contained Pipeline Test
```powershell
.\venv\Scripts\python.exe tests/test_full_pipeline.py
```

### 2. Launch Backend API Server (Hugging Face Spaces Compatible)
```powershell
.\venv\Scripts\python.exe -m uvicorn src.main:app --reload --port 8000
```
- Interactive API Documentation: `http://127.0.0.1:8000/docs`

### 3. Launch Frontend Web Console
```powershell
cd frontend
npm run dev
```
- Open `http://localhost:3000` to access the AgentoPM Product Management Console.
