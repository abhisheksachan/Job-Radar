from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from job_radar.db.models import ScrapingRun
from job_radar.db.session import get_session

router = APIRouter()
templates = Jinja2Templates(directory="job_radar/templates")


@router.get("/runs", response_class=HTMLResponse)
async def run_history(request: Request, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(ScrapingRun).order_by(desc(ScrapingRun.started_at)).limit(10)
    )
    runs = result.scalars().all()
    return templates.TemplateResponse("runs.html", {"request": request, "runs": runs})
