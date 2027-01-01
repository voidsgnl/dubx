# Local project and media catalogue

DUBX stores project and media metadata in SQLite using Python's standard-library `sqlite3`. No database server or additional package is required.

## Storage

- Default database: `<DUBX_MEDIA_ROOT>/.dubx.sqlite3`.
- Override with `DUBX_DATABASE_PATH` to place the catalogue elsewhere.
- Media bytes remain in isolated per-media directories under `DUBX_MEDIA_ROOT`.
- SQLite stores project fields, media metadata, and indexed project relationships; it never stores video/audio bytes.
- Foreign keys are enabled, database connections are closed after each operation, and writes use SQLite transactions.
- An automatically created project and its first media record are committed atomically.

Existing media folders created before the catalogue was introduced are not automatically indexed. Their files remain untouched; a migration/indexing utility is future work.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/projects` | Create a project |
| GET | `/api/v1/projects` | List projects (`limit`, `offset`) |
| GET | `/api/v1/projects/{project_id}` | Retrieve project metadata |
| PATCH | `/api/v1/projects/{project_id}` | Update metadata or archive a project |
| GET | `/api/v1/projects/{project_id}/media` | List media in a project |
| POST | `/api/v1/media/import` | Import media; optional `project_id` query parameter |
| GET | `/api/v1/media/{media_id}` | Retrieve media metadata |

If an upload omits `project_id`, DUBX creates a project named from the uploaded filename. If an existing project ID is supplied, it must exist and be active. Archived projects remain readable but reject new imports. Project listing and media listing support `limit` and `offset` pagination.

## Example

Create a project:

```http
POST /api/v1/projects
Content-Type: application/json

{
  "name": "Feature Film",
  "source_language": "en",
  "target_languages": ["fr", "es"]
}
```

Import a video into that project using multipart form data:

```http
POST /api/v1/media/import?project_id=<project-id>
Content-Type: multipart/form-data
```

The import response includes both `project_id` and `media_id`. Use those identifiers to retrieve metadata and list assets in the project.

## Retention

Archiving is a metadata operation. It does not delete source media or generated artifacts. Project deletion and physical media deletion are intentionally not exposed by this initial catalogue API.
