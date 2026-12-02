# ============================================================
# AgentoPM — Dockerfile
# ============================================================
# Build: docker build -t agentopm .
# Run:   docker run -p 8000:8000 --env-file .env agentopm
# ============================================================

FROM python:3.12-slim

# Prevent Python from writing .pyc files and buffer stdout
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies (needed for some Python packages)
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (Docker layer caching trick)
# This layer only rebuilds when requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download local CPU NLP model weights directly into the Docker image
# This ensures zero download delay when deployed to AWS/Render/Docker!
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2'); from transformers import pipeline; pipeline('sentiment-analysis', model='cardiffnlp/twitter-roberta-base-sentiment-latest')"

# Copy the rest of the source code
COPY . .

# Run as an unprivileged user (a compromised process must not own the container).
# data/ holds the SQLite DB, checkpoints, uploads and vectors: mount it as a volume to persist it.
RUN useradd --create-home --uid 10001 appuser     && mkdir -p data/chromadb data/uploads     && chown -R appuser:appuser /app
USER appuser
VOLUME ["/app/data"]

# Hugging Face Spaces and standard container port
EXPOSE 8000 7860

# Start the FastAPI server on port 7860 (overridable via PORT env var in python)
CMD ["python", "-m", "src.main"]

