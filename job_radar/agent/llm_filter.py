"""
Job filter node — LLM evaluation (Groq/Ollama) with keyword fallback.

LLM mode (recommended):
  Set FILTER_MODEL in .env:
    - Ollama (local, free):  ollama/llama3.2:3b
    - Groq  (free API):      groq/llama-3.1-8b-instant

  The LLM reads job_criteria.json, decides approve/reject, and writes a
  2-3 sentence match summary for approved jobs. The summary is stored in
  the DB and shown in the UI so you know *why* a job was surfaced.

Keyword fallback (no API key):
  Pure regex matching against reject_keywords / reject_title_keywords.
  No reasoning output in this mode.

job_criteria.json is read fresh every run — edit it anytime.
"""
import json
import os
import re
import litellm
from job_radar.agent.state import JobSearchState, RawJob
from job_radar.config import get_settings
from job_radar.observability.logging import get_logger

log = get_logger(__name__)

CRITERIA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "job_criteria.json",
)


def _load_criteria() -> dict:
    if not os.path.exists(CRITERIA_PATH):
        log.warning("criteria_file_not_found", path=CRITERIA_PATH)
        return {}
    with open(CRITERIA_PATH) as f:
        return json.load(f)


# ── Keyword fallback ──────────────────────────────────────────────────────────

def _keyword_match(text: str, keywords: list[str]) -> str | None:
    text_lower = text.lower()
    for kw in keywords:
        if re.search(re.escape(kw.lower()), text_lower):
            return kw
    return None


def _evaluate_keyword(job: RawJob, criteria_list: list[dict]) -> tuple[bool, str]:
    title = job.get("title", "")
    full_text = f"{title} {job.get('description', '')}"

    for rule in criteria_list:
        rid = rule.get("id", "rule")

        hit = _keyword_match(title, rule.get("reject_title_keywords", []))
        if hit:
            return False, f"[{rid}] title contains '{hit}'"

        hit = _keyword_match(full_text, rule.get("reject_keywords", []))
        if hit:
            return False, f"[{rid}] contains '{hit}'"

        required = rule.get("require_keywords", [])
        if required and not _keyword_match(full_text, required):
            return False, f"[{rid}] missing required keyword"

    return True, ""   # no reasoning in keyword mode


# ── LLM evaluation ────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are a strict job filter for a senior software engineer.
Your job: evaluate each posting against the candidate profile and filter rules.
For APPROVED jobs also write a concise 2-3 sentence match summary explaining
why this specific role fits the candidate — focus on what aligns (tech stack,
seniority, responsibilities). Be direct and specific, not generic."""


async def _evaluate_llm_batch(
    jobs: list[RawJob], criteria: dict, model: str
) -> dict[str, tuple[bool, str]]:
    profile = criteria.get("candidate_profile", {})
    rules_text = "\n".join(
        f"  - [{c['id']}] {c['rule']}" for c in criteria.get("criteria", [])
    )
    jobs_text = "\n\n".join(
        f"JOB_ID: {j['id']}\n"
        f"Title: {j['title']} | Company: {j['company']}\n"
        f"Description (first 700 chars): {j['description'][:700]}"
        for j in jobs
    )

    user_prompt = f"""CANDIDATE PROFILE:
{json.dumps(profile, indent=2)}

FILTER RULES (all must pass):
{rules_text}

JOBS TO EVALUATE:
{jobs_text}

Respond ONLY with valid JSON — no markdown, no explanation outside JSON:
{{
  "results": [
    {{
      "id": "<job_id>",
      "approved": true,
      "reason": "<if approved: 2-3 sentence match summary. If rejected: which rule failed and why.>"
    }}
  ]
}}"""

    response = await litellm.acompletion(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
        max_tokens=1500,
    )

    content = response.choices[0].message.content.strip()
    # Strip markdown code fences if model adds them
    if content.startswith("```"):
        content = re.sub(r"^```[a-z]*\n?", "", content).rstrip("` \n")

    data = json.loads(content)
    out: dict[str, tuple[bool, str]] = {}
    for item in data.get("results", []):
        jid = str(item.get("id", ""))
        if jid:
            out[jid] = (bool(item.get("approved", True)), item.get("reason", ""))
    return out


# ── Node ─────────────────────────────────────────────────────────────────────

async def llm_filter_node(state: JobSearchState) -> JobSearchState:
    settings = get_settings()
    settings.configure_litellm()

    criteria = _load_criteria()
    criteria_list = criteria.get("criteria", [])
    threshold = settings.score_threshold
    model = settings.filter_model

    # Only jobs that passed score threshold and haven't been evaluated yet
    to_evaluate = [
        j for j in state["jobs_scraped"]
        if j["score"] >= threshold and "llm_approved" not in j
    ]

    if not to_evaluate:
        return state

    if not criteria_list:
        log.warning("llm_filter_skipped", reason="no criteria in file")
        updated = [{**j, "llm_approved": True, "llm_reason": ""} for j in state["jobs_scraped"]]
        return {**state, "jobs_scraped": updated}

    results: dict[str, tuple[bool, str]] = {}

    if model:
        log.info("llm_filter_start", mode="llm", model=model, count=len(to_evaluate))
        try:
            results = await _evaluate_llm_batch(to_evaluate, criteria, model)
        except Exception as exc:
            log.error("llm_filter_error", error=str(exc), fallback="keyword")
            model = ""   # fall through to keyword mode

    if not model:
        log.info("llm_filter_start", mode="keyword", count=len(to_evaluate))
        for job in to_evaluate:
            results[job["id"]] = _evaluate_keyword(job, criteria_list)

    approved_count = sum(1 for approved, _ in results.values() if approved)
    log.info("llm_filter_done", evaluated=len(to_evaluate), approved=approved_count)

    for jid, (approved, reason) in results.items():
        log.info("filter_result", job_id=jid, approved=approved, reason=reason[:80] if reason else "")

    # Write llm_approved + llm_reason back onto each job
    updated_jobs = []
    for job in state["jobs_scraped"]:
        if job["id"] in results:
            approved, reason = results[job["id"]]
            updated_jobs.append({**job, "llm_approved": approved, "llm_reason": reason})
        else:
            updated_jobs.append(job)

    return {**state, "jobs_scraped": updated_jobs}
