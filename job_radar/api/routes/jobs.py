from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from job_radar.db.models import Job
from job_radar.db.session import get_session

router = APIRouter()
templates = Jinja2Templates(directory="job_radar/templates")


class StatusUpdate(BaseModel):
    status: str  # 'applied' | 'skipped' | 'new'


@router.get("/", response_class=HTMLResponse)
async def job_list(
    request: Request,
    status: str = "new",
    session: AsyncSession = Depends(get_session),
):
    valid_statuses = {"new", "applied", "skipped", "all"}
    if status not in valid_statuses:
        status = "new"

    query = select(Job).order_by(desc(Job.score))
    if status != "all":
        query = query.where(Job.status == status)

    result = await session.execute(query)
    jobs = result.scalars().all()

    # Counts for tab badges
    counts = {}
    for s in ("new", "applied", "skipped"):
        r = await session.execute(select(Job).where(Job.status == s))
        counts[s] = len(r.scalars().all())

    return templates.TemplateResponse("jobs.html", {
        "request": request,
        "jobs": jobs,
        "active_status": status,
        "counts": counts,
    })


@router.patch("/jobs/{job_id}/status", response_class=HTMLResponse)
async def update_job_status(
    job_id: str,
    body: StatusUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    job = await session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    job.status = body.status
    if body.status == "applied":
        job.applied_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(job)

    return templates.TemplateResponse("partials/job_row.html", {
        "request": request,
        "job": job,
    })
