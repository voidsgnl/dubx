# Local project and media catalogue

DUBX stores project and media metadata in SQLite. The database uses Python's standard-library `sqlite3`; no database server or additional package is required.

## Storage

- Default database: `<DUBX_MEDIA_ROOT>/.dubx.sqlite3`.
- Override with `DUBX_DATABASE_PATH` when the database should live elsewhere.
- Media bytes remain in per-media directories under `DUBX_MEDIA_ROOT`.
- SQLite stores project fields, media metadata, and indexed project relationships; it never stores video/audio bytes.
- Foreign keys are enabled and writes use SQLite transactions. A newly auto-created project and its first media record are committed atomically.

Existing media folders created before the catalogue was introduced are not automatically indexed. Their files remain untouched; they can be re-imported or indexed by a future migration utility.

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

When an upload omits `project_id`, DUBX creates a project named from the uploaded filename and associates the media with it. When an existing project ID is supplied, it must exist and be active. Archived projects remain readable but reject new media imports.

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

The import response includes both `project_id` and `media_id`. Use those identifiers to retrieve project/media metadata and list all assets associated with the project.

## Retention and safety

Archiving a project is a metadata operation. It does not delete source media or generated artifacts. Project deletion and physical media deletion are intentionally not exposed by this initial catalogue API.
