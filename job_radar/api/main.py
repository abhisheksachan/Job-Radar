from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from job_radar.observability.logging import configure_logging
from job_radar.api.routes import jobs, runs


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield


app = FastAPI(title="JobRadar", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="job_radar/static"), name="static")

app.include_router(jobs.router)
app.include_router(runs.router)


@app.get("/health")
async def health():
    return JSONResponse({"status": "ok"})
