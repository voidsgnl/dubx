from fastapi import FastAPI

from apps.api.routes.health import router as health_router
from apps.api.routes.media import router as media_router

app = FastAPI(
    title="DUBX API",
    description="Media ingestion and dubbing pipeline API.",
    version="0.1.0",
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")
