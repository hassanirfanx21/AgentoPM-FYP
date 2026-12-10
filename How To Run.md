# AgentoPM — Setup & Execution Guide

Here is the exact, step-by-step guide for running the project on your machine right now, followed by what happens when you share the repository with your friends and what they must do.

---

### Part 1: How YOU Run the Project (Right Now)

Because your virtual environment (`venv`) and frontend (`node_modules`) are already installed on your PC, you only need **two terminals**:

#### Terminal 1: Backend (FastAPI / Uvicorn)

Open PowerShell in your project root (`D:\NUST SEMESTERS STUFF\FYP Agento PM`):

```powershell
# 1. Activate virtual environment
.\venv\Scripts\activate

# 2. Start Uvicorn backend server
python -m uvicorn src.main:app --reload --port 8000
```

- Your backend will start at: **`http://127.0.0.1:8000`**
- Interactive API documentation is available at: **`http://127.0.0.1:8000/docs`**

---

#### Terminal 2: Frontend (Next.js)

Open a second PowerShell window in your project root:

```powershell
# 1. Navigate to the frontend directory
cd frontend

# 2. Start Next.js development server
npm run dev
```

- Your frontend will start at: **`http://localhost:3000`**

Open your browser to **`http://localhost:3000`**, log in / select your project, and start testing the pipeline!

---

### Part 2: When You Share the Repo With Your Friends

> [!WARNING]
> **Can your friends just run `npm install` like you?**  
> **NO!** If they only do `npm install`, the frontend will open but immediately error with:  
> _"Cannot reach the backend server. Make sure Uvicorn is running on port 8000."_

There are **two critical reasons** why cloning the git repository requires more steps:

1. **`npm install` only installs the frontend UI (Next.js / React)**:  
   AgentoPM's entire intelligence engine (BERTopic, LangGraph, RoBERTa sentiment, Groq LLM synthesis, Jira/Notion publishers) runs in Python. Python dependencies are not installed by npm.
2. **`.env` and `venv/` are gitignored**:  
   Because `.env` contains database credentials, Supabase keys, and API keys, it is never committed to GitHub (to protect your secrets). When your friends clone the repo, they will **not have a `.env` file** or a `venv` folder.

---

### Part 3: What Your Friends Must Do (Friend Setup Guide)

Share these exact steps with your friends:

#### Step 1: Clone the Repository

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd "FYP Agento PM"
```

#### Step 2: Set up the Environment File (`.env`)

_(A template has been created in your repo: [`.env.example`](file:///d:/NUST%20SEMESTERS%20STUFF/FYP%20Agento%20PM/.env.example))_

Your friends need to create their `.env` file:

- **On Windows (PowerShell)**:
  ```powershell
  Copy-Item .env.example .env
  ```
- **On Mac / Linux**:
  ```bash
  cp .env.example .env
  ```

> [!TIP]
> **How to handle `.env` keys with your group members**:
>
> 1. **Shared Database & Keys (Easiest)**: Privately send your current `.env` file to your teammates via WhatsApp/Slack/Discord (never commit it to GitHub). They can paste it directly into their project root. Since Supabase and Pinecone are cloud-hosted, all teammates will share the same database and precedent history.
> 2. **Individual Keys**: They can open `.env` and paste their own free Groq API key from [console.groq.com](https://console.groq.com).

---

#### Step 3: Set up and Run the Python Backend

In the project root:

**On Windows:**

```powershell
# 1. Create Python virtual environment
python -m venv venv

# 2. Activate virtual environment
.\venv\Scripts\activate

# 3. Install Python backend dependencies
pip install -r requirements.txt

# 4. Start the backend
python -m uvicorn src.main:app --reload --port 8000
```

**On Mac / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 -m uvicorn src.main:app --reload --port 8000
```

---

#### Step 4: Set up and Run the Next.js Frontend

In a separate terminal:

```bash
# 1. Enter frontend folder
cd frontend

# 2. Install Node dependencies (only needed the first time!)
npm install

# 3. Run development server
npm run dev
```

---

### Quick Reference Checklist for Your Friends

| Component    | First Time Setup Command                                                                | Daily Run Command                                                                  |
| ------------ | --------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| **Config**   | `Copy-Item .env.example .env` (fill keys)                                               | _Nothing (persists locally)_                                                       |
| **Backend**  | `python -m venv venv`<br>`.\venv\Scripts\activate`<br>`pip install -r requirements.txt` | `.\venv\Scripts\activate`<br>`python -m uvicorn src.main:app --reload --port 8000` |
| **Frontend** | `cd frontend`<br>`npm install`                                                          | `cd frontend`<br>`npm run dev`                                                     |
