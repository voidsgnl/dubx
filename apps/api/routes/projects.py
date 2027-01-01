from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from core.projects import Project, utc_now
from engines.projects.repository import (
    ProjectNotFoundError, ProjectRepositoryError, create_project, get_project,
    list_project_media, list_projects, update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    source_language: str | None = Field(default=None, min_length=2, max_length=16)
    target_languages: list[str] = Field(default_factory=list, max_length=32)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "archived"] | None = None
    source_language: str | None = Field(default=None, min_length=2, max_length=16)
    target_languages: list[str] | None = Field(default=None, max_length=32)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a project")
def create_project_endpoint(payload: ProjectCreate) -> dict[str, object]:
    try:
        return create_project(Project(**payload.model_dump())).model_dump(mode="json")
    except ProjectRepositoryError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("", summary="List projects")
def list_projects_endpoint(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict[str, object]]:
    try:
        return [item.model_dump(mode="json") for item in list_projects(limit=limit, offset=offset)]
    except ProjectRepositoryError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/{project_id}", summary="Get a project")
def get_project_endpoint(project_id: UUID) -> dict[str, object]:
    try:
        return get_project(project_id).model_dump(mode="json")
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{project_id}", summary="Update or archive a project")
def update_project_endpoint(project_id: UUID, payload: ProjectUpdate) -> dict[str, object]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one project field is required.")
    try:
        current = get_project(project_id)
        updated = Project.model_validate({
            **current.model_dump(), **changes, "updated_at": utc_now(),
        })
        return update_project(updated).model_dump(mode="json")
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{project_id}/media", summary="List a project's media assets")
def list_project_media_endpoint(
    project_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict[str, object]]:
    try:
        return [
            asset.model_dump(mode="json")
            for asset in list_project_media(project_id, limit=limit, offset=offset)
        ]
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
