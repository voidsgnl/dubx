from fastapi import FastAPI

from apps.api.routes.health import router as health_router
from apps.api.routes.media import router as media_router
from apps.api.routes.projects import router as projects_router
from apps.api.routes.rendering import router as rendering_router
from apps.api.routes.translations import router as translations_router
from apps.api.routes.voice import router as voice_router
from apps.api.routes.workflow import router as workflow_router

app = FastAPI(
    title="DUBX API",
    description="Media ingestion and dubbing pipeline API.",
    version="0.1.0",
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(translations_router, prefix="/api/v1")
app.include_router(voice_router, prefix="/api/v1")
app.include_router(workflow_router, prefix="/api/v1")
app.include_router(rendering_router, prefix="/api/v1")
