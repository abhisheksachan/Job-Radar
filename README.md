# JobRadar

Autonomous job-matching agent. Scrapes LinkedIn Jobs every 6 hours, scores each JD against your resume using semantic embeddings, filters with a local LLM, and surfaces the top matches in a clean web UI where you track your application status.

## Screenshots

**Job list** — sorted by match score, with LLM reasoning under each title and one-click Apply / Skip actions:

![Job list](docs/screenshots/jobs.png)

**Run history** — paginated log of every scrape with status and job counts:

![Run history](docs/screenshots/runs.png)

## How it works

1. **Scrapes LinkedIn Jobs** using the LinkedIn guest API (httpx + BeautifulSoup — no browser, no bot detection)
2. **Embeds your resume once** and caches the result; re-embeds only when the PDF changes
3. **Scores each JD** against your resume via cosine similarity (local Ollama embeddings, no API cost)
4. **LLM filter** reads `job_criteria.json` and asks a local LLM (Ollama) to approve or reject each job with a 2–3 sentence reason
5. **Deduplicates** across runs — never shows you the same job twice
6. **Stops at the configured max** qualifying jobs per run — goal-directed, not exhaustive
7. **UI** lets you mark jobs as Applied or Skipped with one click (HTMX, no page reload)
8. **Runs automatically** every 6 hours via Celery Beat, with task expiry to prevent overlapping runs

## Prerequisites

- Docker + Docker Compose
- [Ollama](https://ollama.com) running on your Mac (used for both embeddings and LLM filtering)

## Setup

### 1. Install and start Ollama

```bash
# Download from https://ollama.com or via Homebrew:
brew install ollama

# Pull the required models
ollama pull nomic-embed-text   # embeddings (~274 MB)
ollama pull llama3.2:3b        # LLM filter (~2 GB)
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env — at minimum set your LinkedIn credentials/cookie and search keywords
```

**Getting your LinkedIn session cookie** (recommended over credentials — avoids 2FA from Docker IPs):

1. Open Chrome → linkedin.com → sign in
2. DevTools → Application → Cookies → `linkedin.com`
3. Copy the value of `li_at` → paste into `LINKEDIN_LI_AT` in `.env`

### 3. Add your resume

```bash
cp /path/to/your/resume.pdf resume/resume.pdf
```

### 4. Set your job criteria

Edit `job_criteria.json` to define what the LLM should approve or reject. Two criteria are included by default (experience level and backend-only). Add or remove criteria as needed.

### 5. Start

```bash
docker-compose up --build
```

### 6. Initialize database (first time only)

```bash
docker-compose exec api alembic upgrade head
```

### 7. Open the UI

```
http://localhost:8000
```

## Manual scrape trigger

```bash
docker-compose exec worker celery -A job_radar.tasks.worker call job_radar.tasks.scrape_task.run_scrape
```

## UI pages

| Page | URL | Description |
|---|---|---|
| Job list | `http://localhost:8000` | All jobs, filterable by status (New / Applied / Skipped) |
| Run history | `http://localhost:8000/runs` | Scraping run log with status and jobs found, paginated |

## Architecture

```
Browser (you)
    ↕ HTMX
FastAPI + Jinja2 (port 8000)
    │
    └── Celery Beat (every 6h) → Celery Worker → LangGraph Agent
                                                        │
                                              ┌─────────▼──────────────┐
                                              │  resume_loader         │  parse PDF → embed (cached)
                                              │  scraper               │  LinkedIn guest API → job cards
                                              │  scorer                │  Ollama embed JD → cosine sim
                                              │  llm_filter            │  Ollama LLM → approve/reject
                                              │  filter_store          │  dedup + threshold + DB write
                                              └────────────────────────┘
                                                  stop when max jobs found or no more pages
                                                        │
                                                  PostgreSQL  Redis
```

## Tech stack

| Layer | Tech |
|---|---|
| Agent orchestration | LangGraph |
| Embeddings | Ollama (`nomic-embed-text`) via direct API call |
| LLM filter | Ollama (`llama3.2:3b`) via LiteLLM |
| Job scraping | httpx + BeautifulSoup (LinkedIn guest API) |
| PDF parsing | pdfplumber |
| API + UI | FastAPI + Jinja2 + HTMX |
| Database | PostgreSQL + SQLAlchemy (async) + Alembic |
| Task queue | Celery + Redis |
| Scheduler | Celery Beat (6h cron, task expiry to prevent overlap) |
| Config | pydantic-settings |
| Logging | structlog |

## Configuration reference

| Variable | Default | Description |
|---|---|---|
| `LINKEDIN_LI_AT` | — | LinkedIn `li_at` session cookie (preferred) |
| `LINKEDIN_EMAIL` | — | LinkedIn email (fallback if no cookie) |
| `LINKEDIN_PASSWORD` | — | LinkedIn password (fallback if no cookie) |
| `LINKEDIN_SEARCH_KEYWORDS` | `software engineer` | Comma-separated search terms |
| `LINKEDIN_LOCATION` | `Remote` | Location filter |
| `EMBEDDING_MODEL` | `ollama/nomic-embed-text` | LiteLLM embedding model string |
| `FILTER_MODEL` | — | LiteLLM model for LLM filter (e.g. `ollama/llama3.2:3b`) |
| `OLLAMA_API_BASE` | `http://host.docker.internal:11434` | Ollama host (from inside Docker) |
| `SCORE_THRESHOLD` | `0.70` | Min cosine similarity to qualify a job |
| `MAX_JOBS_PER_RUN` | `20` | Stop after this many qualifying jobs per run |
| `SCRAPE_INTERVAL_HOURS` | `6` | How often the agent runs |

## Job criteria

Edit `job_criteria.json` to control what the LLM approves. Each criterion has:

```json
{
  "name": "human-readable label",
  "reject_keywords": ["words in description that cause rejection"],
  "reject_title_keywords": ["words in title that cause rejection"],
  "require_keywords": ["at least one of these must appear — leave empty to skip"]
}
```

The LLM reads all criteria and returns an `approved` decision with a short reasoning paragraph shown under each job title in the UI.
