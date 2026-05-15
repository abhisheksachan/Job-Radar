from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from job_radar.db.models import ScrapingRun
from job_radar.db.session import get_session

router = APIRouter()
templates = Jinja2Templates(directory="job_radar/templates")

PER_PAGE = 10


@router.get("/runs", response_class=HTMLResponse)
async def run_history(
    request: Request,
    page: int = Query(default=1, ge=1),
    session: AsyncSession = Depends(get_session),
):
    total = (await session.execute(select(func.count()).select_from(ScrapingRun))).scalar_one()
    total_pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, total_pages)

    result = await session.execute(
        select(ScrapingRun)
        .order_by(desc(ScrapingRun.started_at))
        .offset((page - 1) * PER_PAGE)
        .limit(PER_PAGE)
    )
    runs = result.scalars().all()

    return templates.TemplateResponse("runs.html", {
        "request": request,
        "runs": runs,
        "page": page,
        "total_pages": total_pages,
        "total": total,
    })
