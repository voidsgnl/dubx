# API application

FastAPI entry point for project and media APIs. The first endpoint milestone includes health checks and source-media import. Keep domain logic in `core/`, media processing in `engines/`, and long-running pipeline work in `orchestration/`.

Run locally with:

```bash
uv run uvicorn apps.api.main:app --reload
```
