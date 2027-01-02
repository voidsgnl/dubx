from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from apps.api.routes.health import router as health_router
from apps.api.routes.languages import router as languages_router
from apps.api.routes.jobs import router as jobs_router
from apps.api.routes.media import router as media_router
from apps.api.routes.projects import router as projects_router
from apps.api.routes.transcript_preparation import router as transcript_preparation_router
from apps.api.routes.rendering import router as rendering_router
from apps.api.routes.translations import router as translations_router
from apps.api.routes.voice import router as voice_router
from apps.api.routes.workflow import router as workflow_router
from engines.jobs.service import recover_interrupted_jobs
from engines.provider_readiness import get_provider_readiness

app = FastAPI(
    title="DUBX API",
    description="Media ingestion and dubbing pipeline API.",
    version="0.1.0",
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(languages_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(voice_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")
app.include_router(transcript_preparation_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(translations_router, prefix="/api/v1")
app.include_router(workflow_router, prefix="/api/v1")
app.include_router(rendering_router, prefix="/api/v1")


@app.get("/api/v1/providers/readiness", tags=["providers"])
def provider_readiness() -> dict[str, object]:
    return get_provider_readiness()


@app.on_event("startup")
def recover_jobs_on_startup() -> None:
    recover_interrupted_jobs()


# Serve the lightweight, same-origin Studio without introducing a frontend build
# toolchain or a separate development server.
WEB_DIR = Path(__file__).resolve().parents[2] / "apps" / "web"
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="studio")
