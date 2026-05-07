# JobRadar

Autonomous job-matching agent. Scrapes LinkedIn Jobs every 6 hours, scores each JD against your resume using semantic embeddings, and surfaces the top 20 matches in a clean web UI where you track your application status.

## How it works

1. **Agent scrapes LinkedIn Jobs** using Playwright (stealth mode, human-like delays)
2. **Scores each JD** against your resume via cosine similarity of embeddings (LiteLLM → Gemini/OpenAI)
3. **Stops at 20 qualifying jobs** (score ≥ threshold) per run — goal-directed, not exhaustive
4. **Deduplicates** across runs — never shows you the same job twice
5. **UI** lets you mark jobs as Applied or Skipped with one click (HTMX, no page reload)
6. **Runs automatically** every 6 hours via Celery Beat

## Setup

### 1. Prerequisites

- Docker + Docker Compose
- A Gemini API key (free tier works)
- Your LinkedIn credentials

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your LinkedIn creds, Gemini API key, and search keywords
```

### 3. Add your resume

Drop your resume as `resume.pdf` in the project root.

### 4. Start

```bash
docker-compose up --build
```

### 5. Initialize database (first time only)

```bash
docker-compose exec api alembic upgrade head
```

### 6. Open UI

```
http://localhost:8000
```

## Manual scrape trigger

```bash
docker-compose exec worker celery -A job_radar.tasks.worker call job_radar.tasks.scrape_task.run_scrape
```

## Running tests

```bash
# Unit tests (no external services needed)
docker-compose exec api pytest tests/unit -v

# Integration tests (requires running services)
docker-compose exec api pytest tests/integration -v
```

## Tech stack

| Layer | Tech |
|---|---|
| Agent orchestration | LangGraph |
| LLM / embeddings | LiteLLM (Gemini primary) |
| Browser automation | Playwright + playwright-stealth |
| PDF parsing | pdfplumber |
| API + UI | FastAPI + Jinja2 + HTMX |
| Database | PostgreSQL + SQLAlchemy (async) + Alembic |
| Task queue | Celery + Redis |
| Scheduler | Celery Beat (6h cron) |
| Config | pydantic-settings |
| Logging | structlog |

## Architecture

```
Browser (you)
    ↕ HTMX
FastAPI + Jinja2 (port 8000)
    │
    └── Celery Beat (every 6h) → Celery Worker → LangGraph Agent
                                                        │
                                              resume_loader → scraper → scorer → filter_store
                                                                  ↑                   │
                                                                  └── (< 20 jobs) ───┘
                                                        │
                                                  PostgreSQL + Redis
```

## Configuration reference

| Variable | Default | Description |
|---|---|---|
| `LINKEDIN_EMAIL` | — | Your LinkedIn email |
| `LINKEDIN_PASSWORD` | — | Your LinkedIn password |
| `LINKEDIN_SEARCH_KEYWORDS` | — | Comma-separated job search terms |
| `LINKEDIN_LOCATION` | Remote | Job location filter |
| `SCORE_THRESHOLD` | 0.70 | Min cosine similarity to qualify |
| `MAX_JOBS_PER_RUN` | 20 | Stop after this many qualifying jobs |
| `SCRAPE_INTERVAL_HOURS` | 6 | How often the agent runs |
