"""SQLite persistence for project and imported-media metadata."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from core.projects import MediaAsset, Project, utc_now


class ProjectRepositoryError(Exception):
    pass


class ProjectNotFoundError(ProjectRepositoryError):
    pass


class ProjectArchivedError(ProjectRepositoryError):
    pass


def database_path() -> Path:
    configured = os.environ.get("DUBX_DATABASE_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    root = Path(os.environ.get("DUBX_MEDIA_ROOT", "data/projects")).expanduser()
    return root.resolve() / ".dubx.sqlite3"


def _connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


@contextmanager
def _connection():
    connection = _connect()
    try:
        with connection:
            yield connection
    except sqlite3.Error as exc:
        raise ProjectRepositoryError(f"SQLite catalogue operation failed: {exc}") from exc
    finally:
        connection.close()


def initialize_database() -> None:
    with _connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS media_assets (
            media_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id),
            imported_at TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS processing_jobs (
            job_id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(project_id),
            media_id TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL, payload TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_updated ON projects(updated_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_media_created ON processing_jobs(media_id, created_at DESC)")
        db.execute("""CREATE INDEX IF NOT EXISTS idx_media_project_imported
            ON media_assets(project_id, imported_at DESC)""")


def create_project(project: Project) -> Project:
    initialize_database()
    with _connection() as db:
        db.execute(
            "INSERT INTO projects VALUES (?, ?, ?, ?)",
            (str(project.project_id), project.status, project.updated_at.isoformat(),
             project.model_dump_json()),
        )
    return project


def get_project(project_id: UUID) -> Project:
    initialize_database()
    with _connection() as db:
        row = db.execute(
            "SELECT payload FROM projects WHERE project_id = ?", (str(project_id),)
        ).fetchone()
    if row is None:
        raise ProjectNotFoundError(f"Project '{project_id}' was not found.")
    return Project.model_validate_json(row["payload"])


def list_projects(*, limit: int = 50, offset: int = 0) -> list[Project]:
    initialize_database()
    with _connection() as db:
        rows = db.execute(
            "SELECT payload FROM projects ORDER BY updated_at DESC, project_id LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [Project.model_validate_json(row["payload"]) for row in rows]


def update_project(project: Project) -> Project:
    initialize_database()
    with _connection() as db:
        cursor = db.execute(
            """UPDATE projects SET status = ?, updated_at = ?, payload = ?
            WHERE project_id = ?""",
            (project.status, project.updated_at.isoformat(), project.model_dump_json(),
             str(project.project_id)),
        )
        if cursor.rowcount == 0:
            raise ProjectNotFoundError(f"Project '{project.project_id}' was not found.")
    return project


def register_media(asset: MediaAsset, *, new_project_name: str | None = None) -> MediaAsset:
    """Register media; auto-created project and asset are committed atomically."""
    initialize_database()
    with _connection() as db:
        if new_project_name is not None:
            project = Project(project_id=asset.project_id, name=new_project_name)
            db.execute(
                "INSERT INTO projects VALUES (?, ?, ?, ?)",
                (str(project.project_id), project.status, project.updated_at.isoformat(),
                 project.model_dump_json()),
            )
        else:
            row = db.execute(
                "SELECT status, payload FROM projects WHERE project_id = ?",
                (str(asset.project_id),),
            ).fetchone()
            if row is None:
                raise ProjectNotFoundError(f"Project '{asset.project_id}' was not found.")
            if row["status"] != "active":
                raise ProjectArchivedError("Media cannot be imported into an archived project.")
            project = Project.model_validate_json(row["payload"])
            updated = project.model_copy(update={"updated_at": utc_now()})
            db.execute(
                "UPDATE projects SET updated_at = ?, payload = ? WHERE project_id = ?",
                (updated.updated_at.isoformat(), updated.model_dump_json(),
                 str(updated.project_id)),
            )
        db.execute(
            "INSERT INTO media_assets VALUES (?, ?, ?, ?)",
            (str(asset.media_id), str(asset.project_id), asset.imported_at.isoformat(),
             asset.model_dump_json()),
        )
    return asset


def get_media(media_id: UUID) -> MediaAsset:
    initialize_database()
    with _connection() as db:
        row = db.execute(
            "SELECT payload FROM media_assets WHERE media_id = ?", (str(media_id),)
        ).fetchone()
    if row is None:
        raise ProjectNotFoundError(f"Media asset '{media_id}' was not found.")
    return MediaAsset.model_validate_json(row["payload"])


def list_project_media(project_id: UUID, *, limit: int = 50, offset: int = 0) -> list[MediaAsset]:
    initialize_database()
    with _connection() as db:
        exists = db.execute(
            "SELECT 1 FROM projects WHERE project_id = ?", (str(project_id),)
        ).fetchone()
        if exists is None:
            raise ProjectNotFoundError(f"Project '{project_id}' was not found.")
        rows = db.execute(
            """SELECT payload FROM media_assets WHERE project_id = ?
            ORDER BY imported_at DESC, media_id LIMIT ? OFFSET ?""",
            (str(project_id), limit, offset),
        ).fetchall()
    return [MediaAsset.model_validate_json(row["payload"]) for row in rows]


def create_processing_job(job):
    initialize_database()
    with _connection() as db:
        db.execute("INSERT INTO processing_jobs VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(job.job_id), str(job.project_id), str(job.media_id) if job.media_id else None,
             job.status, job.created_at.isoformat(), job.updated_at.isoformat(), job.model_dump_json()))
    return job


def get_processing_job(job_id: UUID):
    initialize_database()
    with _connection() as db:
        row = db.execute("SELECT payload FROM processing_jobs WHERE job_id = ?", (str(job_id),)).fetchone()
    if row is None:
        raise ProjectNotFoundError(f"Processing job '{job_id}' was not found.")
    from core.projects import ProcessingJob
    return ProcessingJob.model_validate_json(row["payload"])


def list_processing_jobs(media_id: UUID, *, limit: int = 50):
    initialize_database()
    with _connection() as db:
        rows = db.execute("SELECT payload FROM processing_jobs WHERE media_id = ? ORDER BY created_at DESC LIMIT ?",
                          (str(media_id), limit)).fetchall()
    from core.projects import ProcessingJob
    return [ProcessingJob.model_validate_json(row["payload"]) for row in rows]


def update_processing_job(job):
    initialize_database()
    with _connection() as db:
        cursor = db.execute("UPDATE processing_jobs SET status = ?, updated_at = ?, payload = ? WHERE job_id = ?",
            (job.status, job.updated_at.isoformat(), job.model_dump_json(), str(job.job_id)))
        if cursor.rowcount == 0:
            raise ProjectNotFoundError(f"Processing job '{job.job_id}' was not found.")
    return job
