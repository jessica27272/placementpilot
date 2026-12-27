"""FastAPI entrypoint."""
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import llm, models  # noqa: F401  (models import registers tables)
from .config import settings
from .db import Base, engine
from .routes_interview import router as interview_router
from .routes_jobs import router as jobs_router
from .routes_resume import router as resume_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(engine)  # Postgres uses Alembic migrations instead
    sched = None
    if settings.scheduler_enabled:
        from .alerts import start_scheduler
        sched = start_scheduler()
    if settings.index_on_start:  # embed question bank + notes in the background
        from .rag import index_all
        threading.Thread(target=index_all, daemon=True).start()
        threading.Thread(target=lambda: llm.ask("Reply OK.", "hi", max_tokens=3), daemon=True).start()  # load model into RAM
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="PlacementPilot API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"], allow_headers=["*"])
for r in (resume_router, jobs_router, interview_router):
    app.include_router(r)


@app.get("/health")
def health():
    return {"status": "ok", "llm": llm.status()}
