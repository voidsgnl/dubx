# DUBX

AI-powered movie dubbing and localization studio. DUBX is being built as a modular media-processing pipeline for transcription, translation, voice generation, lip synchronization, and final audio/video rendering.

> **Status:** early development. The first runnable API milestone supports source-video ingestion and FFprobe-based media inspection. Transcription, translation, voice generation, and dubbing are not implemented yet.

## Current capability

- FastAPI service with a health endpoint.
- Import supported video files into isolated project directories.
- Validate uploads and inspect media streams, duration, codecs, and format with FFprobe.
- Keep imported source media separate from generated artifacts.

## Planned pipeline

1. Extract and inspect audio/video with FFmpeg.
2. Separate dialogue from music and effects.
3. Transcribe speech and identify speakers.
4. Translate and adapt dialogue to fit timing.
5. Generate voices with appropriate speaker authorization.
6. Synchronize lips.
7. Mix and export the dubbed result.

## Development setup

Requirements: Python 3.11+, FFmpeg (including `ffprobe`), and `uv`.

```bash
bash scripts/bootstrap.sh
uv run uvicorn apps.api.main:app --reload
```

The API listens on `http://127.0.0.1:8000` by default. Interactive API documentation is available at `/docs`.

## API

- `GET /api/v1/health` — service health.
- `POST /api/v1/media/import` — multipart upload using the `file` field. Supported formats: MP4, MKV, MOV, WebM, M4V, and AVI. Maximum upload size: 2 GiB.

Imported media is stored under `data/projects/` by default. Set `DUBX_MEDIA_ROOT` to use another local directory.

## Project layout

- `apps/` — API and future desktop, web, worker, and CLI applications.
- `engines/` — independent media and AI processing engines.
- `core/` — shared domain models and interfaces.
- `orchestration/` — pipeline and job execution.
- `providers/` — external service adapters.
- `plugins/` — optional extensions.
- `studio/` — editing and timeline workflows.
- `tests/` — unit, integration, pipeline, and end-to-end tests.

## Responsible use

Only process media you have the rights to use. Voice replication features must require the speaker's permission.

## License

[MIT](LICENSE)
