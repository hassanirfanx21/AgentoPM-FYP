# Module Ownership: Muneeb Rifaq (Frontend & HCI Lead)

**Subsystem:** Next.js 14 Web Application & Human-Computer Interaction (HCI) Layer  
**Team Member:** Muneeb Rifaq  
**Academic Role:** Final Year Design Project I (FYDP-I) — NUST SEECS (BESE-14-A)  

---

### Key Subdirectories:
- `src/app/`: Next.js 14 App Router routes:
  - `page.tsx`: Main Evidence Backlog with RICE metrics, AHP composite scores, and team defense credits.
  - `login/page.tsx`: Authentication & PM login portal.
  - `projects/page.tsx`: Multi-tenant workspace selector.
  - `prd/[id]/page.tsx`: Detailed PRD reader with Gherkin criteria and Why-Build tabs.
  - `review/[id]/page.tsx`: Stage 4 Human Review Gate approval console.
- `src/components/`:
  - `AHPPreferenceModal.tsx`: Interactive glassmorphic modal with 6 pairwise comparison sliders and live Consistency Ratio ($CR < 0.10$) badge.
  - `Header.tsx`: Workspace context, real-time stage progress polling, and Pinecone LLM08 namespace badge.
  - `Sidebar.tsx`: Navigation rail.
  - `NewRunModal.tsx`: Multi-file upload interface with HLD architecture document ingestion.
- `src/lib/`:
  - `api.ts`: Typed REST client interfacing with FastAPI backend.
  - `types.ts`: Comprehensive TypeScript interfaces for RICE, AHP, Clusters, PRDs, and Tickets.

### How to Run / Build:
```bash
cd frontend
npm install
npm run dev        # Starts Next.js dev server on port 3000
npm run build      # Verifies TypeScript & builds production bundle
```
