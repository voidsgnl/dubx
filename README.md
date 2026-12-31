# DUBX

AI-powered movie dubbing and localization studio. DUBX is being built as a modular media-processing pipeline for transcription, translation, voice generation, lip synchronization, and final audio/video rendering.

> **Status:** early development. Source-video ingestion, FFmpeg audio preparation, and local speech transcription are implemented. A local speaker-diarization path has been added and is awaiting runtime verification. Translation, voice generation, and final dubbing are still in development.

## Current capability

- FastAPI service with a health endpoint.
- Import supported video files into isolated project directories.
- Validate uploads and inspect media streams, duration, codecs, and format with FFprobe.
- Keep imported source media separate from generated artifacts.
- Extract mono, 16 kHz PCM WAV audio from imported videos for speech processing.
- Transcribe prepared audio locally with Faster-Whisper, returning timestamped segments and detected language.
- Save each transcription as a separate JSON artifact so a later run does not overwrite an earlier transcript.
- Run local speaker diarization and assign per-revision speaker IDs using temporal overlap (runtime verification pending).

## Planned pipeline

1. Separate dialogue from music and effects.
2. Transcribe speech and identify speakers.
3. Translate and adapt dialogue to fit timing.
4. Generate voices with appropriate speaker authorization.
5. Synchronize lips.
6. Mix and export the dubbed result.

## Development setup

Requirements: Python 3.11+, FFmpeg (including `ffprobe`), and `uv`.

Install the API and development dependencies:

```bash
bash scripts/bootstrap.sh
```

Install the optional local speech-recognition engine:

```bash
uv sync --extra speech --extra diarization --group dev
```

The first transcription run downloads the configured Faster-Whisper model. Defaults are `small`, CPU, and `int8`. Speaker diarization uses pyannote.audio and downloads its model on first use. Configure these with:

- `DUBX_WHISPER_MODEL` — model size/name (default: `small`).
- `DUBX_WHISPER_DEVICE` — `cpu` or a supported accelerator (default: `cpu`).
- `DUBX_WHISPER_COMPUTE_TYPE` — compute precision (default: `int8`).
- `DUBX_DIARIZATION_MODEL` — Hugging Face pyannote model (default: `pyannote/speaker-diarization-community-1`).
- `HF_TOKEN` — Hugging Face access token; accept the model's access conditions before use.

Start the API:

```bash
uv run uvicorn apps.api.main:app --reload
```

The API listens on `http://127.0.0.1:8000` by default. Interactive API documentation is available at `/docs`.

## API

- `GET /api/v1/health` — service health.
- `POST /api/v1/media/import` — multipart upload using the `file` field. Supported formats: MP4, MKV, MOV, WebM, M4V, and AVI. Maximum upload size: 2 GiB.
- `POST /api/v1/media/{media_id}/audio` — extract the first audio stream to `artifacts/audio/speech.wav` in the asset's project and return its metadata. Running it again replaces only that file. Errors: 400 invalid identifier, 404 unknown media, 422 no audio or failed extraction, 503 FFmpeg unavailable, 504 timeout.
- `POST /api/v1/media/{media_id}/transcript` — transcribe the prepared WAV and save a new JSON transcript revision under `artifacts/transcripts/`. Optional query parameter: `language` (for example, `?language=en`). Requires the `speech` extra and a prepared audio artifact. Errors: 400 invalid media path, 404 unknown media, 409 audio not extracted, 503 speech engine not installed, 422 transcription failure.
- `GET /api/v1/media/{media_id}/transcripts` — list transcript revision summaries, oldest first.
- `GET /api/v1/media/{media_id}/transcripts/{transcript_id}` — retrieve one transcript revision.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/revisions` — submit a full replacement segment list and save it as a new immutable revision. Segments must be ordered by start time and fit within the source audio duration (with a small rounding tolerance). Confidence is retained only for segments whose timing and text are unchanged.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/diarize` — run speaker diarization and save speaker assignments as a new immutable transcript revision. Requires the `diarization` extra and an accepted pyannote model with `HF_TOKEN` configured. Speaker IDs are assigned in first-appearance order within that diarization run.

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
