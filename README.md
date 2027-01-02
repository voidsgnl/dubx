# DUBX

Lightweight movie dubbing and localization studio. DUBX keeps media management, subtitles, editing, audio processing, mixing, and rendering on the local machine while making AI-powered capabilities optional and provider-driven.

> **Status:** early development. The API supports media ingestion, FFmpeg audio preparation, transcript and translation revisions, voice generation integrations, mixing, and standard video export. Existing local AI adapters are optional integrations, not requirements for the default installation. The lightweight architecture and provider API integrations are still being developed.

## Quality evaluation\n\nDUBX includes an offline evaluation harness for reference-based transcription/translation text metrics, dialogue timing, WAV health and human review ratings. See [the evaluation guide](docs/quality-evaluation.md). It does not upload media or claim to automatically judge translation meaning or perceived voice quality.\n\n## Lightweight by design

DUBX must remain small and usable without downloading large AI models.

- The standard application does not require local AI model weights, CUDA, PyTorch, or a GPU.
- FFmpeg/FFprobe handle local media inspection, extraction, mixing, and rendering.
- Subtitle parsing, project management, timeline editing, and manual review are local capabilities.
- Speech recognition, diarization, translation, voice generation, and lip synchronization are optional provider-backed capabilities.
- AI providers are configured independently and invoked only when needed.
- External AI APIs require internet access and may charge per use; DUBX will not require a mandatory AI subscription.
- Manual editing and local media workflows remain available offline where the operation does not require AI.

See [the lightweight architecture decision](docs/lightweight-architecture.md), [the subtitle workflow](docs/subtitle-workflow.md), and [external subtitle import details](docs/subtitle-ingestion-implementation.md).


## Current capability

- FastAPI service with a health endpoint.
- Import supported video files into isolated project directories.
- Import external SRT, WebVTT, and ASS/SSA subtitle files through the media API.
- Inspect embedded subtitle streams with FFprobe, including codec, language and title metadata; extract supported text subtitle streams with FFmpeg.
- List imported subtitle tracks and create immutable transcript revisions from a selected track, retaining source subtitle and cue provenance.
- Generate lightweight, non-destructive subtitle/audio alignment reports that flag low-activity cues, active gaps and overlapping cues.
- Preview and apply a user-specified global subtitle timing offset as a new immutable transcript revision, preserving source cue provenance.
- Validate uploads and inspect media streams, duration, codecs, and format with FFprobe.
- Keep imported source media separate from generated artifacts.
- Extract mono, 16 kHz PCM WAV audio from imported videos for speech processing.
- Prepare transcripts through a subtitle-first route: automatically use one unambiguous imported subtitle track, request user selection when multiple tracks exist, and fall back to optional local Faster-Whisper or hosted speech recognition when no usable subtitles exist.
- Transcribe prepared audio with optional local Faster-Whisper or a hosted OpenAI-compatible speech API, returning timestamped segments and detected language.
- Save each transcription as a separate JSON artifact so a later run does not overwrite an earlier transcript.
- Run local speaker diarization and assign per-revision speaker IDs using temporal overlap (runtime verification pending).
- Translate transcript segments through optional offline Argos Translate or an OpenAI-compatible hosted API while preserving source timestamps and speaker assignments.
- Save translation results as immutable revisions and edit translated text without changing source alignment.
- Assess translated dialogue against a configurable character budget and optionally generate shorter alternatives with a local Ollama model, saving accepted adaptations as child revisions.
- Generate separate WAV dialogue segments using the configured Piper or OpenAI-compatible TTS provider, with per-speaker voice assignments and immutable generation manifests. Hosted synthesis is optional and uses environment-configured credentials.
- Apply per-segment speaking-rate controls through Piper's native length-scale setting (0.75x–1.25x); emotion and delivery labels are retained as metadata because Piper does not provide expressive emotion controls through this adapter.
- Compare generated speech duration with each source dialogue window and identify segments that are too short, too long, or within tolerance.
- Define provider-independent lip-sync segment inputs and explicit synchronized/skipped outcomes so future backends can be integrated without coupling the pipeline to one model.
- Mix generated dialogue segments at their source timestamps over the original soundtrack or a dialogue-separated background stem, with gain controls, sidechain ducking, loudness normalization, and immutable mix revisions.
- Run voice generation, soundtrack mixing, and final video rendering through persisted processing jobs with status, cancellation, retry, and restart recovery. Voice generation reports measured segment progress; mix and render operations report indeterminate progress until they finish.

## AI provider configuration

The Studio's AI providers page reads `GET /api/v1/providers/readiness` to show selected speech, translation, and text-to-speech engines, local dependency availability, installed Argos language routes, and configured voice IDs. Hosted providers are marked configured only when `OPENAI_API_KEY` is present; this does not perform a network test or make a paid request. API keys are never returned. Configure providers through environment variables described in [provider setup](providers/README.md).

## Dubbing modes

Each imported media project has its own dubbing setting. **Standard dubbing** is the default and keeps the source video unchanged; **AI lip synchronization** is an optional mode that can be enabled per project. The setting is persisted at `settings/dubbing.json` inside that project's media directory.

- `GET /api/v1/media/{media_id}/settings/dubbing` — read the project's mode; a new project returns `{"lip_sync_enabled":false}` without creating a settings file.
- `PUT /api/v1/media/{media_id}/settings/dubbing` — set the mode with `{"lip_sync_enabled":true}` or `{"lip_sync_enabled":false}`.

This API setting is now available to the future Studio toggle and pipeline orchestration. Enabling it does not claim that a lip-sync worker is installed; the actual MuseTalk inference and final rendering stages remain separate implementation work.

## Planned pipeline

1. Inspect the media and discover embedded subtitle tracks; extract supported text tracks or import external SRT, WebVTT, and ASS/SSA files.
2. Prefer usable subtitle cues as the initial dialogue text, parse them locally, and align/check their timing against the extracted audio.
3. Use speech-to-text APIs only for missing, uncertain, or mismatched intervals (or for the full dialogue when no usable subtitles exist); identify speakers and retain reviewable transcript revisions.
4. Translate and adapt dialogue to fit timing.
5. Generate voices with appropriate speaker authorization.
6. Detect visible faces, review speaker-to-face matches, and synchronize supported dialogue segments.
7. Mix and export the dubbed result.

Subtitle parsing, stream discovery, cue normalization, basic timing checks, and project management are local DUBX responsibilities. Subtitle content is not assumed to be a verbatim transcript; uncertain intervals must be flagged for review or optional API verification. See [the subtitle workflow](docs/subtitle-workflow.md).

## DUBX Studio

DUBX Studio is served by the FastAPI application at `http://127.0.0.1:8000/`. The redesigned web studio opens into a project-focused welcome screen with recent projects and recently imported media. It restores the last opened project on launch and provides project and media libraries, a dubbing workspace, subtitle management, editable transcript and translation revisions, native source-video preview, background voice generation, soundtrack mixing and MP4 rendering with persisted job progress, cancellation and retry, provider overview, and per-media dubbing settings. It uses plain HTML, CSS, and JavaScript, keeping the standard application free of a separate frontend build service.

The Studio connects to the project and media APIs, subtitle import and embedded-stream extraction, subtitle-derived transcript creation, transcript and translation revisions, local voice catalog and generated voice revisions, and dubbing settings. The workspace keeps the same-origin API and local media architecture.

## Development setup

Requirements: Python 3.11+, FFmpeg (including `ffprobe`), and `uv`. The standard setup does not install AI model runtimes or download model weights.

Install the API and development dependencies:

```bash
bash scripts/bootstrap.sh
```

The standard setup installs only the application and development dependencies. Do not install the `speech`, `diarization`, or `translation` extras unless you deliberately want to experiment with the optional local integrations described below.

### Optional local AI integrations

The repository currently contains advanced local adapters. They are not part of the lightweight default installation:

- Faster-Whisper requires the `speech` extra and downloads a speech model on first use.
- Pyannote requires the `diarization` extra, an accepted model, and a Hugging Face token.
- Argos Translate requires the `translation` extra and separately installed language packages.
- Ollama-based dialogue adaptation requires a separately installed Ollama runtime and a local model.
- Piper voice generation requires the Piper CLI and separately downloaded voice files.
- MuseTalk requires a separately provisioned GPU worker and model assets.

These integrations may be used for development or advanced self-hosting, but they must remain opt-in and must not be pulled into the default application package. The intended normal path for AI capabilities is through replaceable external API providers. Provider API adapters and usage/cost reporting are not yet complete.

Start the API:

```bash
uv run uvicorn apps.api.main:app --reload
```

The API listens on `http://127.0.0.1:8000` by default. Interactive API documentation is available at `/docs`.

## Audio mixing

Generated dialogue can be mixed into a complete stereo WAV soundtrack with `POST /api/v1/media/{media_id}/voices/{revision_id}/mix` using controls such as:

```json
{
  "background_mode": "auto",
  "dialogue_gain_db": 0,
  "background_gain_db": -6,
  "ducking_strength": "medium",
  "target_loudness_lufs": -16,
  "true_peak_db": -1.5
}
```

The default `auto` mode prefers a dialogue-separated background stem at `artifacts/audio/background.wav` when one exists. Otherwise, it uses the original soundtrack and ducks it under generated speech. This fallback does **not** remove original dialogue; the API returns a warning. DUBX does not yet perform automatic dialogue/music/effects separation, so a clean stem must currently be supplied separately.

Mixes are immutable revisions. `GET /api/v1/media/{media_id}/mixes/{mix_id}` returns the mix manifest and `GET /api/v1/media/{media_id}/mixes/{mix_id}/audio` streams the WAV preview. The mixer applies a limiter and EBU R128 loudness normalization, then records FFmpeg's loudness report when available.

## API

- `GET /api/v1/health` — service health.
- `POST /api/v1/projects` — create a project; `GET /api/v1/projects` — list projects.
- `GET/PATCH /api/v1/projects/{project_id}` — retrieve, update, or archive a project.
- `GET /api/v1/projects/{project_id}/media` — list a project’s imported media.
- `POST /api/v1/media/import` — multipart upload using the `file` field. Supported formats: MP4, MKV, MOV, WebM, M4V, and AVI; maximum size 2 GiB. An optional `project_id` query parameter associates the upload with an existing project; omit it to create a project automatically.
- `GET /api/v1/media/{media_id}` — retrieve imported media metadata.
- `POST /api/v1/media/{media_id}/audio` — extract the first audio stream to `artifacts/audio/speech.wav` in the asset's project and return its metadata. Running it again replaces only that file. Errors: 400 invalid identifier, 404 unknown media, 422 no audio or failed extraction, 503 FFmpeg unavailable, 504 timeout.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment` — create non-destructive signal-level subtitle/audio diagnostics; activity is not speech verification.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment/offset-preview` — preview a user-specified global timing shift using `{"offset_seconds":-0.25}` without changing the transcript.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment/offset` — apply the reviewed shift as a new immutable child revision; the original remains unchanged and cue provenance is retained.
- `POST /api/v1/media/{media_id}/transcript` — transcribe the prepared WAV and save a new JSON transcript revision under `artifacts/transcripts/`. Optional query parameter: `language` (for example, `?language=en`). Requires the `speech` extra and a prepared audio artifact. Errors: 400 invalid media path, 404 unknown media, 409 audio not extracted, 503 speech engine not installed, 422 transcription failure.
- `GET /api/v1/media/{media_id}/transcripts` — list transcript revision summaries, oldest first.
- `GET /api/v1/media/{media_id}/transcripts/{transcript_id}` — retrieve one transcript revision.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/revisions` — submit a full replacement segment list and save it as a new immutable revision. Segments must be ordered by start time and fit within the source audio duration (with a small rounding tolerance). Confidence is retained only for segments whose timing and text are unchanged.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/diarize` — run speaker diarization and save speaker assignments as a new immutable transcript revision. Requires the `diarization` extra and an accepted pyannote model with `HF_TOKEN` configured. Speaker IDs are assigned in first-appearance order within that diarization run.
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/translations` — translate a transcript using JSON `{"target_language":"fr"}`. Requires the `translation` extra and an installed Argos language route. Timestamps, source text, segment order, and speaker IDs are retained.
- `GET /api/v1/media/{media_id}/translations` and `GET /api/v1/media/{media_id}/translations/{translation_id}` — list and retrieve immutable translation revisions.
- `GET /api/v1/media/{media_id}/translations/{translation_id}/fit?max_characters_per_second=17` — compare each translated segment with a caller-selected character budget for its existing dialogue window. This is a configurable review aid, not a language-specific speaking-rate estimate.
- `POST /api/v1/media/{media_id}/translations/{translation_id}/adapt` — ask the optional local Ollama model to shorten over-budget lines. JSON body: `{"max_characters_per_second":17,"context":"Two friends arguing in a kitchen"}`. The endpoint preserves source text, timestamps, segment order, and speaker IDs, then saves successful suggestions as a new immutable child revision. If any generated line still exceeds its budget, the request fails without saving a partial revision.
- `POST /api/v1/media/{media_id}/translations/{translation_id}/revisions` — submit a full replacement `segments` list to edit translated dialogue. Source text, timestamps, speaker assignments, and segment alignment are server-validated and cannot be changed.
- `GET /api/v1/media/voice-models` — list Piper voices installed in the configured local voice directory.
- `POST /api/v1/media/{media_id}/translations/{translation_id}/voices` — generate one WAV per translated segment. Example body: `{"assignments":[{"speaker_id":"speaker_001","voice_id":"en_US-lessac-medium"}],"default_voice_id":"en_US-lessac-medium","pronunciation_overrides":{"DUBX":"dub-ex"},"default_delivery":{"emotion":"neutral","delivery":"calm"},"speaker_delivery_overrides":{"speaker_001":{"emotion":"happy","delivery":"firm"}}}`. Pronunciation overrides are literal text substitutions applied only to TTS input; original translated dialogue remains unchanged and both forms are recorded in the manifest. Every referenced voice must have a local Piper `.onnx` model and `.onnx.json` sidecar. Speaker assignments are checked against the source translation. Each run creates a new immutable artifact directory under `artifacts/voice/{voice_revision_id}/` with a manifest and segment WAV files.
- `GET /api/v1/media/{media_id}/voices` and `GET /api/v1/media/{media_id}/voices/{revision_id}` — list and retrieve generated voice revisions and their segment metadata.
- `GET /api/v1/media/{media_id}/voices/{revision_id}/timing?tolerance_ratio=0.10` — compare each generated WAV duration with its source dialogue window. The default tolerance is 10%; results are `fits`, `too_short`, or `too_long`.
- `POST /api/v1/media/{media_id}/voices/{revision_id}/segments/{segment_index}/fit` — fit one WAV to its original dialogue window with FFmpeg's `atempo` filter. JSON body: `{"tolerance_ratio":0.10,"max_tempo_factor":1.25}`. This creates an immutable child revision, retains every other segment unchanged, and rejects corrections outside the configured tempo range. Requires FFmpeg on PATH (or `DUBX_FFMPEG_EXECUTABLE`).
- `POST /api/v1/media/{media_id}/voices/{revision_id}/segments/{segment_index}/regenerate` — regenerate one WAV, optionally with a different `voice_id` and/or `pronunciation_overrides`. This creates a child voice revision and copies the other segment audio unchanged; the original revision is retained.
- `GET /api/v1/media/{media_id}/voices/{revision_id}/segments/{segment_index}/audio` — stream the generated WAV for preview.
- `POST /api/v1/media/{media_id}/voices/{revision_id}/mix` — mix generated dialogue at its source timestamps over the original soundtrack or `artifacts/audio/background.wav`. Supports background/dialogue gain, sidechain ducking, target loudness, and true-peak controls; creates an immutable mix revision.
- `GET /api/v1/media/{media_id}/mixes/{mix_id}` and `GET /api/v1/media/{media_id}/mixes/{mix_id}/audio` — retrieve mix metadata and preview its WAV output.

Lip synchronization now has shared Python contracts and a host-side subprocess adapter for an isolated MuseTalk 1.5 worker. The adapter sends a versioned JSON request over stdin, never invokes a shell, enforces a timeout, preserves source inputs, and validates the generated file with FFprobe (one video stream, one dubbed audio stream, and plausible segment duration). The actual MuseTalk worker, GPU inference, face detection/tracking, and API endpoint are not implemented yet. See `docs/lipsync-backend-evaluation.md`, `docs/lipsync-worker-protocol.md`, and `docs/musetalk-integration-assessment.md` for the pinned upstream revision and compatibility gaps. Configure the trusted worker command with `DUBX_LIPSYNC_WORKER_COMMAND` as a JSON argument array; keep CUDA/PyTorch and model assets in that separate environment.

Imported media is stored under `data/projects/` by default. Set `DUBX_MEDIA_ROOT` to use another local directory.

## Languages and translation providers

The initial language catalog exposes English (`en`), Spanish (`es`), French (`fr`), Chichewa (`ny`), Portuguese (`pt`), and Swahili (`sw`). The catalog is metadata for the Studio; actual language-pair availability depends on the selected provider and its installed models or hosted service.

- `GET /api/v1/languages` — list the starter language catalog.
- `GET /api/v1/languages/{language_code}` — retrieve a language by code or common name (for example, `Chichewa`).
- Transcription defaults to the optional local Faster-Whisper adapter. Set `DUBX_SPEECH_PROVIDER=openai-compatible`, `OPENAI_API_KEY`, and optionally `OPENAI_BASE_URL` / `DUBX_TRANSCRIPTION_MODEL` to use hosted timestamped transcription (default model `whisper-1`; current upload ceiling 25 MiB).
- Translation defaults to the optional offline Argos adapter. Set `DUBX_TRANSLATION_PROVIDER=openai-compatible`, `OPENAI_API_KEY`, and optionally `OPENAI_BASE_URL` / `DUBX_TRANSLATION_MODEL` to use a hosted Chat Completions-compatible provider. The default hosted model is `gpt-4o-mini`.
- Hosted translation sends dialogue text to the configured provider and may incur API charges. Credentials stay in environment configuration and are never exposed by the API. No hosted key or large model download is required for the default installation.

See [provider configuration](providers/README.md) for the adapter contract and extension steps.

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


## Final video rendering

Create a standard dubbed MP4 from a completed audio mix using `POST /api/v1/media/{media_id}/mixes/{mix_id}/render` with `{"mix_id":"<mix_id>","profile":"mp4_h264","preset":"medium","video_crf":20}`. The initial profile encodes H.264/yuv420p video and AAC audio, preserving source dimensions and frame rate. Exports are immutable under `artifacts/exports/<render_id>/`. List them with `GET /api/v1/media/{media_id}/exports`, retrieve metadata with `GET /api/v1/media/{media_id}/exports/{render_id}`, and download with `GET /api/v1/media/{media_id}/exports/{render_id}/video`.

Rendering follows the project setting. Lip-sync OFF (default) retains the source video and replaces its audio. Lip-sync ON is deliberately refused with HTTP 501 until synchronized-video rendering is implemented; DUBX will not silently ignore the selected mode.


### One-call standard dubbing export

Once a translation has been converted into a generated voice revision, the standard workflow can mix that dialogue with the source soundtrack and render the final MP4 in one request:

`POST /api/v1/media/{media_id}/dub`

Example body:

```json
{
  "voice_revision_id": "<voice-revision-uuid>",
  "audio_mix": {"background_mode": "auto", "ducking_strength": "medium"},
  "preset": "medium"
}
```

The response contains both immutable mix and export metadata. If rendering fails after mixing, the error identifies the failed stage and includes the retained mix ID so the mix can be inspected or rendered separately. This endpoint starts from an existing generated voice revision; it does not silently perform transcription, translation, or voice generation.
