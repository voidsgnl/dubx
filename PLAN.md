# DUBX Development Plan

> **Vision:** Build a modular AI-powered movie dubbing and localization studio.
>
> **Tagline:** Every voice. Every language. Every story.
>
> **Project status:** Early development. Media ingestion, audio extraction, translation review, and the initial local Piper voice-generation path are implemented. Transcription, diarization, translation, and voice generation still require runtime verification on a configured machine.

This document is the working development plan for DUBX. It records the intended build order, deliverables, and completion criteria. Update the checkboxes as features are implemented and verified.

## 1. Product vision

DUBX should let a user import a movie or video, create a localized version, review and edit the result, and export a finished video with the new dialogue integrated into the original soundtrack.

The workflow should support:

- Importing common video formats and organizing work into projects.
- Importing external subtitle files and discovering embedded subtitle tracks as a first-class dialogue source.
- Extracting and inspecting audio and video streams.
- Transcribing dialogue with accurate timestamps.
- Detecting and managing individual speakers.
- Translating and adapting dialogue for the target language and available speaking time.
- Generating natural speech with selectable voices.
- Preserving delivery, emotion, pacing, and speaker consistency where supported.
- Synchronizing dubbed speech with the video.
- Mixing dubbed dialogue with the original music and sound effects.
- Reviewing, revising, and exporting the final result.

## 2. Development principles

1. **Build working capabilities, not placeholders.** Each milestone should deliver executable functionality with tests.
2. **Keep the architecture modular.** Engines should have clear interfaces so providers and models can be changed without rewriting the pipeline.
3. **Keep the application lightweight by default.** The local core owns media, subtitles, projects, editing, mixing, and rendering. AI intelligence is optional and API-first; no model weights, ML runtimes, or GPU are required by the standard installation.
4. **Make long jobs manageable.** Pipeline jobs should report progress and support cancellation, failure reporting, retries, and checkpoints where appropriate.
5. **Preserve source media.** Never overwrite the imported original; generated files belong in separate project artifact directories.
6. **Make results reviewable.** Users should be able to inspect and correct transcripts, translations, speaker assignments, and timing before final rendering.
7. **Avoid premature complexity.** Start with a single coherent application and introduce additional services only when a real workload requires them.
8. **Use explicit permissions.** Voice cloning or replication must require the speaker's permission. Users must have the rights to process the media they import.

## 3. Roadmap

Status key: [x] implemented, [~] in progress, [ ] planned.

### Phase 1 — Foundation

Establish the repository structure and the core application conventions.

- [x] Create the modular project scaffold.
- [x] Establish the Python project configuration and development scripts.
- [x] Add initial API application structure and health endpoint.
- [x] Define shared project, media asset, job, and pipeline domain models in `core/projects.py`.
- [ ] Define stable interfaces for engines and providers.
- [ ] Establish structured logging, configuration validation, and error conventions.

**Completion criteria:** The application starts consistently, core domain contracts are documented, and the test/lint workflow is repeatable.

### Phase 2 — Media ingestion

Allow users to import source videos and inspect their technical properties.

- [x] Implement the media import API.
- [x] Validate supported file extensions and upload size.
- [x] Store imported files in isolated per-media directories and associate them with projects in the catalogue.
- [x] Inspect media streams and metadata with FFprobe.
- [x] Clean up incomplete imports and close uploaded files on all API outcomes.
- [x] Persist project and media-asset metadata in a local SQLite catalogue.
- [x] Add project creation, listing, retrieval, update/archive, and project media-list endpoints.
- [x] Add media metadata retrieval and associate uploads with a project (auto-create one when omitted).
- [ ] Add stronger content validation and clear media error reporting.
- [~] Import external SRT, WebVTT, ASS/SSA files and inspect/extract embedded text subtitle streams (API and parser implemented; runtime tests pending; bitmap subtitle formats are listed but cannot be converted to text).

**Current API:**
- `GET /api/v1/health`
- `POST /api/v1/projects`, `GET /api/v1/projects`, `GET/PATCH /api/v1/projects/{project_id}`
- `GET /api/v1/projects/{project_id}/media`
- `POST /api/v1/media/import?project_id={project_id}` (project ID optional; omitted creates a project)
- `GET /api/v1/media/{media_id}`
- `GET /api/v1/media/{media_id}/source` (original media preview stream)
- `POST /api/v1/media/{media_id}/subtitles/import?language={language}`
- `GET /api/v1/media/{media_id}/subtitles`
- `POST /api/v1/media/{media_id}/subtitles/{subtitle_id}/transcript`
- `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment`
- `GET /api/v1/media/{media_id}/subtitles/embedded`
- `POST /api/v1/media/{media_id}/subtitles/embedded/{stream_index}/extract`
- `POST /api/v1/media/{media_id}/audio`
- `POST /api/v1/media/{media_id}/transcript/prepare` (subtitle-first transcript preparation; optional `subtitle_id` and `language`)

**Completion criteria:** A user can import a valid video, retrieve its project/asset information, and reliably manage the imported source without modifying it.

### Phase 3 — Audio extraction and preparation

Extract the source audio and prepare a consistent input for speech-processing engines.

- [x] Extract audio from an imported video using FFmpeg.
- [x] Preserve the original video and source audio.
- [x] Produce a standardized speech-processing WAV artifact (initial target: mono, 16 kHz, PCM).
- [x] Inspect extracted audio metadata: duration, sample rate, channels, codec, and file size.
- [x] Detect videos with no usable audio stream and return a clear error.
- [x] Make extraction repeatable without accidentally overwriting unrelated artifacts.
- [x] Add unit and API tests for success and failure paths.

**Completion criteria:** An imported video can produce a verified, standardized audio artifact stored in its project, with metadata returned by the API.

### Phase 4 — Speech recognition and speaker detection

Turn extracted audio into editable, timestamped dialogue.

- [x] Define a provider-independent speech-recognition interface.
- [x] Integrate an initial local Faster-Whisper transcription engine (optional dependency).
- [x] Produce timestamped phrase-level segments.
- [x] Enable voice-activity filtering to reduce non-speech segments.
- [x] List imported subtitle tracks and create immutable subtitle-derived transcript revisions with track and cue provenance.
- [~] Compare subtitle cue windows and inter-cue gaps against local audio activity; flag low-activity cues, active gaps and overlapping cues (signal-level review hints implemented; semantic speech verification and precise automatic offset estimation remains outstanding; the studio exposes a user-reviewed global offset preview and apply action).
- [x] Add subtitle-first transcript preparation: automatically use one unambiguous imported subtitle track, request a choice when multiple tracks exist, and fall back to speech recognition when none are usable.
- [~] Add speaker diarization and stable speaker identifiers (local pyannote provider, overlap-based segment assignment, and immutable revision API implemented; execution verification pending).
- [~] Store immutable transcript revisions; add segment-level confidence metadata (implemented; verification pending).
- [~] Expose transcript data through the API; listing, retrieval, immutable edits, subtitle selection, and subtitle-derived transcript creation are implemented; speaker management and verification remain pending; the studio now exposes diarization and manual speaker-ID editing.
- [~] Add representative unit and API tests (authored; execution is blocked because project dependencies are unavailable in the environment and network access failed).

**Current implementation:** `GET /api/v1/media/{media_id}/subtitles` lists imported tracks, `POST /api/v1/media/{media_id}/subtitles/{subtitle_id}/transcript` creates an immutable transcript revision from the selected track, and `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment` creates a separate audio-activity alignment report. Transcript-level and segment-level provenance preserve the source subtitle and cue IDs. Editing a segment retains cue provenance only when its timing and text are unchanged. `POST /api/v1/media/{media_id}/transcript` consumes the prepared `artifacts/audio/speech.wav`, returns timestamped segments, and writes a new JSON revision under `artifacts/transcripts/`. Transcript revisions can be listed, retrieved, and edited by creating a child revision; existing revisions are not modified. The local engine is installed with `uv sync --extra speech --group dev`. Its model is loaded lazily and defaults to CPU/int8 with the `small` model. Subtitle alignment currently uses lightweight PCM signal activity only; it flags low-activity cue windows, active gaps and overlaps, and saves a non-destructive report under `artifacts/alignments/`. It does not claim to detect speech or estimate exact subtitle offsets. Speaker diarization and end-to-end verification remain outstanding.

**Completion criteria:** A user can inspect and correct a transcript with timestamps, confidence metadata, and stable speaker assignments. This phase is not complete until diarization and transcript review are implemented and verified.

### Phase 5 — Translation and dialogue adaptation

Translate dialogue while keeping it suitable for the original scene and timing.

- [x] Define a provider-independent translation-provider interface.
- [x] Support source and target language selection through transcript metadata and request input.
- [x] Translate transcript segments while retaining their timestamps and speaker IDs.
- [~] Support dialogue adaptation for natural phrasing and approximate speaking duration (configurable character budgets and optional Ollama-generated alternatives are implemented; language-specific rate calibration and quality verification remain outstanding).
- [x] Preserve segment-to-segment alignment and immutable translation revisions.
- [x] Add API endpoints to list, retrieve, and edit translation revisions.
- [~] Establish initial local language-package support through Argos Translate; language-pair installation and quality evaluation remain outstanding.

**Current implementation:** The `translation` optional extra installs Argos Translate. The adapter uses locally installed language routes and exposes a provider-independent interface. `POST /api/v1/media/{media_id}/transcripts/{transcript_id}/translations` creates an immutable translation revision under `artifacts/translations/`. Each translated segment retains its source segment index, timestamps, source text, and speaker ID. Translation revisions can be listed, retrieved, and edited through child revisions; source alignment and speaker metadata are validated and remain unchanged. The fit endpoint reports a caller-configured character budget for each segment's fixed time window. The optional Ollama adaptation endpoint can generate concise alternatives and saves them as immutable child revisions after validating the configured character budget. Runtime tests and language-quality evaluation are still pending.

**Completion criteria:** A user can review and edit translated dialogue while preserving its connection to the source transcript, and adapt the wording to fit the scene's available speaking time.

### Phase 6 — Voice generation

Generate dubbed speech for translated dialogue.

- [x] Define a text-to-speech provider interface.
- [x] Support voice selection and per-speaker voice assignment.
- [x] Generate audio per dialogue segment through the local Piper CLI adapter.
- [x] Track generated audio artifacts and their source text in immutable generation manifests.
- [x] Support regeneration of individual segments as immutable child revisions without rebuilding the entire project.
- [x] Add speaker voice selection and literal pronunciation override controls for TTS input.
- [ ] Support consent-based voice replication only where explicitly authorized.
- [ ] Evaluate output quality, latency, and hardware requirements.

**Completion criteria:** A user can generate, preview, replace, and manage dubbed speech for each speaker.

### Phase 7 — Emotion, delivery, and timing

Improve the expressive quality and fit of generated dialogue.

- [x] Represent delivery instructions and supported emotion metadata at default, speaker, and segment level.
- [x] Preserve per-speaker delivery profiles across that speaker's segments; retain per-segment overrides.
- [x] Compare generated segment duration with the source dialogue window through a timing assessment API.
- [x] Apply conservative post-generation timing correction with FFmpeg `atempo`, retaining immutable parent revisions and unchanged sibling audio.
- [~] Provide manual timing correction and segment preview (single-segment automatic fit and preview are implemented; interactive timeline editing remains outstanding; the studio exposes per-segment audio preview, regeneration, and timing-fit actions).
- [x] Record when the current provider does not apply expressive instructions instead of implying that emotion was synthesized.

**Current implementation:** Delivery metadata is persisted in immutable voice manifests with precedence of segment override, speaker profile, then default profile. The timing endpoint compares generated WAV duration with the source segment window and reports `fits`, `too_short`, or `too_long`. Piper applies speaking-rate instructions during synthesis. The timing-fit endpoint uses FFmpeg's `atempo` filter to create a new immutable child revision for a single segment, with a default maximum tempo factor of 1.25 and a configurable tolerance; other segment files and the parent revision remain unchanged. Emotion and delivery labels remain metadata-only in the Piper adapter.

**Completion criteria:** Generated dialogue can be reviewed and adjusted to fit the scene with controllable delivery.

### Phase 8 — Lip synchronization

Align visible mouth movement with the generated dialogue.

- [x] Define shared segment-level lip-sync input/result contracts and a provider protocol. The contract carries source timing, speaker identity, optional reviewed face-track selection, confidence, warnings, and an explicit synchronized/skipped outcome.
- [x] Evaluate suitable implementations and pin the initial backend source revision (`TMElyralab/MuseTalk@69963839c0cdb66f63a6530c98a329dc3015138b`; model weights and third-party assets remain separately provisioned).
- [x] Add a persisted per-project lip-sync setting, defaulting to off, with API read/update endpoints.
- [~] Associate detected faces with reviewed DWPose person landmarks (geometric association and per-frame MuseTalk crop-selection adapter implemented; upstream worker wiring, speaker-to-face review, and end-to-end validation remain outstanding).
- [~] Define a versioned isolated worker protocol and host-side subprocess adapter (implemented; tests authored but execution verification remains pending).
- [ ] Generate synchronized video segments with a concrete provider.
- [ ] Handle scenes with multiple visible speakers, off-screen dialogue, and uncertain face matches.
- [ ] Provide a way to review synchronization before final rendering.

**Project mode setting:** `GET /api/v1/media/{media_id}/settings/dubbing` reads the project's `lip_sync_enabled` flag; `PUT` updates it. The default is `false` (standard dubbing), and the value is atomically persisted under `settings/dubbing.json` inside that media project's directory. Standard rendering is implemented when the flag is false. When true, rendering returns HTTP 501 until the real synchronized-video path is available.

**Current implementation:** `core/lipsync.py` defines validated segment inputs and explicit results. `engines/lipsync/provider.py` defines the provider boundary. `engines/lipsync/worker.py` implements a host-side `MuseTalkWorkerProvider` that invokes a separately provisioned worker using a versioned JSON-over-stdin protocol, validates input streams and segment bounds with FFprobe, applies a timeout, and validates synchronized output (exactly one video and one dubbed audio stream, with plausible duration). The worker command is trusted server-side configuration and is never accepted from a request. Contract documentation is in `docs/lipsync-worker-protocol.md`. Unit tests have been authored but not executed in this environment. A detector-independent face-tracking and reviewed-selection primitive now assigns run-local IDs from per-frame boxes and fails closed on ambiguous matches or insufficient segment coverage. An optional OpenCV YuNet adapter now converts decoded frames into confidence-scored boxes and `analyze_frame_sequence` feeds those detections directly into the face tracker without adding OpenCV to the API dependencies. A detector-independent DWPose association helper now matches a reviewed face detection to one person's COCO-WholeBody face landmarks (indices 23:91) using landmark-derived bounds, IoU, and normalized center distance; missing, weak, or ambiguous matches fail closed. Synthetic tests cover the association policy. The helper is not yet wired into MuseTalk's frame preprocessing; real-video/model validation and the maintained preprocessing patch remain outstanding; the worker must not claim synchronization until those pieces are integrated. The actual CUDA inference, API endpoint, and end-to-end video generation are still outstanding; the current Intel HD 620 laptop cannot run the selected CUDA-based inference path. Upstream integration assessment is recorded in `docs/musetalk-integration-assessment.md`. The pinned upstream normal inference script loads its own face/pose preprocessing and selects the first pose keypoint set (`keypoints[0]`); it does not accept DUBX's reviewed `face_track_id`. It also shells out to FFmpeg internally and handles per-task exceptions without consistently returning a failing process exit code. Therefore, the upstream script cannot safely be wrapped as-is for DUBX's worker protocol. The DUBX-owned per-frame preprocessing adapter is ready to replace upstream's unconditional first-person selection: the maintained worker must call it for every selected frame and pass its returned pose index, landmarks, and crop box through the crop/mask/blend path. The worker must also replace shell-based FFmpeg calls with safe subprocesses and propagate failures; multi-face scenes must be explicitly skipped whenever per-frame association is uncertain.

**Completion criteria:** Supported scenes can be synchronized and previewed, with unsupported scenes handled gracefully.

### Phase 9 — Audio mixing and soundtrack preservation

Combine generated dialogue with the original audio.

- [ ] Separate dialogue from music and sound effects where possible.
- [x] Preserve a supplied dialogue-separated music/effects bed; fall back to the original soundtrack with explicit source-dialogue warning and ducking.
- [x] Mix generated dialogue at its source timestamps into the soundtrack.
- [x] Provide dialogue/background gain and ducking controls.
- [x] Apply limiting and EBU R128 loudness normalization; record the FFmpeg loudness report.
- [~] Save immutable mix revisions and provide WAV preview; section-only preview/re-rendering remains outstanding.

**Completion criteria:** The dubbed dialogue is intelligible and integrated with the retained soundtrack.

**Current implementation:** `core/audio.py` defines validated mix controls. `engines/audio/mixer.py` combines every generated voice WAV at its source timestamp with either the original soundtrack or an optional dialogue-separated `artifacts/audio/background.wav` stem. The default `auto` mode prefers the stem when present; otherwise it uses the original soundtrack, applies sidechain ducking, and returns a warning because ducking does not remove the original dialogue. The mixer applies gain controls, a limiter, EBU R128 loudness normalization, validates the resulting PCM stereo WAV, and stores immutable mix revisions. API routes provide mix creation, metadata retrieval, and audio preview. Automatic stem separation and section-only re-rendering are not implemented.

### Phase 10 — Final rendering and export

Produce a complete dubbed video.

- [~] Define the initial H.264 MP4 profile and validated output controls; additional profiles remain outstanding.
- [x] Combine the untouched source video with the final audio mix for standard dubbing (lip-sync OFF).
- [x] Preserve source frame dimensions and frame rate while encoding H.264/AAC MP4.
- [ ] Report asynchronous render progress and support cancellation.
- [x] Validate exported video/audio streams, dimensions, and duration with FFprobe.
- [x] Support immutable export history, metadata retrieval, and video download.
- [x] Provide a one-call standard dubbing workflow that mixes an existing voice revision and renders the final MP4, returning both artifact records.

**Current implementation:** `engines/rendering/renderer.py` creates an immutable MP4 export from a project-owned audio mix. The initial profile uses H.264/yuv420p video and AAC audio, retains source dimensions/frame rate, and validates output streams and duration. API routes create exports, list history, retrieve metadata, and stream the MP4. Lip-sync OFF is the working standard-dub path. If lip-sync is ON, rendering returns HTTP 501 rather than silently ignoring the setting; synchronized-video rendering still requires the actual MuseTalk worker and face association. Rendering is synchronous with a one-hour timeout; background jobs, progress, cancellation, and more profiles remain outstanding.

**Completion criteria:** A user can render and play a complete standard dubbed video in the selected target language; the lip-sync path becomes available after real synchronization is integrated.

### Phase 11 — DUBX Studio interface

Build the editing experience around the working processing pipeline.

- [x] Implement the DUBX Studio visual system, navigation, project library, media library, and project workspace.
- [x] Launch into a project-focused welcome screen, show recent projects, and restore the last opened project.
- [x] Connect project creation, media import, and media listing to the project/media APIs.
- [x] Stream original source media into the native browser video preview and seek dialogue segments from the editor.
- [x] Add subtitle track import, embedded subtitle discovery/extraction, and subtitle-derived transcript creation.
- [x] Connect transcript revision listing and dialogue display to the transcript APIs.
- [x] Connect transcript translation creation and translation revision display.
- [x] Add local voice catalog and generated voice revision views.
- [x] Connect per-media dubbing settings to the settings API.
- [x] Add inline transcript and translation editing with immutable revision saves.
- [x] Connect voice generation to installed voice selection and translation revisions.
- [x] Add generated dialogue preview, configurable soundtrack mixing, and mixed-audio preview.
- [x] Connect final MP4 rendering, export history, and download links to rendering APIs.
- [x] Add persisted processing jobs with stage/status, measured voice-generation progress, cancellation, retry, startup recovery, and Studio job monitoring. Mix/render progress remains indeterminate until completion.

**Completion criteria:** Users can operate the complete dubbing workflow through the studio without relying on manual API calls.

### Phase 12 — Expansion and production readiness

Improve scale, language coverage, extensibility, and reliability.

- [x] Add a starter language catalog for English, Spanish, French, Chichewa, Portuguese, and Swahili, with API discovery and Studio target-language population. Provider-specific language-pair availability remains dynamic.
- [x] Add a hosted OpenAI-compatible translation adapter alongside the optional offline Argos adapter, selected through environment configuration.
- [x] Document provider contracts, configuration, optional dependencies, network requirements, and hosted API cost considerations.
- [x] Add a hosted OpenAI-compatible transcription adapter behind the existing speech-recognition protocol; hosted audio uploads are currently limited to 25 MiB.
- [x] Add an OpenAI-compatible hosted text-to-speech adapter behind the provider-neutral voice ID contract; Piper remains the default local provider.
- [ ] Add more language packs and evaluate language-specific quality with real dialogue samples.
- [ ] Add provider and engine plugin discovery beyond the current explicit adapter selection.
- [x] Add a provider-readiness API and Studio view for selected adapters, local dependency status, installed Argos routes, and configured voice IDs; hosted connectivity remains untested until a real request.
- [ ] Add batch project processing.
- [ ] Add optional GPU acceleration and hardware-aware execution.
- [ ] Add resource management for large media and limited-memory systems.
- [ ] Add performance, reliability, and end-to-end test coverage.
- [ ] Prepare packaging and distribution for supported platforms.

**Completion criteria:** DUBX is installable, documented, extensible, and reliable for its declared supported workflows. Language catalog entries describe available Studio choices; actual processing support must be confirmed by the selected provider.

## 4. Immediate next milestone

**Continue Phase 12 — complete API-first provider coverage.**

The starter language catalog, optional hosted translation adapter, optional hosted timestamped-transcription adapter, and optional hosted text-to-speech adapter are implemented. Provider readiness and locally verifiable language-pair availability are now exposed through the API and Studio. Next, evaluate quality with real dialogue samples before expanding the declared language coverage.

The standard installation must remain lightweight: no large model downloads, no mandatory hosted subscription, and no unnecessary background services.

## 5. Architecture direction

Keep the processing engines independent and connect them through shared contracts and pipeline orchestration.

- `apps/` — API, desktop, web, worker, and CLI entry points.
- `core/` — shared domain models, configuration, errors, and interfaces.
- `engines/` — media, speech, speaker, translation, voice, emotion, lip-sync, audio, and rendering implementations.
- `orchestration/` — pipeline execution, job state, progress, retries, and checkpoints.
- `providers/` — adapters for external models and services.
- `models/` — model definitions and metadata; large weights/checkpoints remain outside version control.
- `studio/` — editing, timeline, preview, and project workflows.
- `languages/` — language metadata, locale rules, and language-specific resources.
- `plugins/` — optional extensions.
- `infrastructure/` — database, deployment, monitoring, and operational scripts.
- `tests/` — unit, integration, contract, pipeline, performance, and end-to-end tests.
- `docs/` — architecture, development, engine, provider, and API documentation.

Use a provider abstraction where implementations genuinely differ. Avoid tying the core pipeline to one transcription, translation, or voice provider.

### Subtitle-first dialogue sourcing

Subtitle ingestion is a first-class part of media preparation. DUBX should inspect embedded subtitle streams and accept external SRT, WebVTT, and ASS/SSA files. Parsing, normalization, cue provenance, basic audio timing checks, and transcript revision management are local SYS responsibilities. A selected, usable subtitle track is the preferred initial dialogue-text source; do not request full-movie AI transcription by default when subtitles are available. Use transcription/alignment APIs only for missing, uncertain, or mismatched intervals, or when no usable subtitles exist. Subtitles can paraphrase, omit speech, or contain timing errors, so they must be checked against audio and exposed for review rather than treated as guaranteed verbatim speech. See `docs/subtitle-workflow.md` for the full workflow and data rules. This is an approved design decision, not an implemented feature.

## 6. Definition of done

A milestone is complete when:

- The feature works end to end for its stated scope.
- Relevant unit and integration tests are added and pass.
- Errors and unsupported inputs are handled explicitly.
- Configuration and API behavior are documented.
- Generated artifacts do not overwrite source media.
- The README and this plan accurately reflect the current implementation.

## 7. Current project snapshot

| Area | Current state |
|---|---|
| Repository scaffold | Implemented |
| Shared project, media-asset, and processing-job contracts | Implemented and integrated with SQLite project/media APIs |
| FastAPI application | Implemented |
| Health endpoint | Implemented |
| Video import endpoint | Implemented; creates or associates a persistent project/media record |
| SQLite project/media catalogue | Implemented; project CRUD/list/archive and media listing/retrieval APIs |
| Upload validation and storage | Implemented |
| FFprobe media inspection | Implemented |
| Audio extraction | Implemented |
| Subtitle ingestion | External and embedded text subtitle import/extraction, immutable subtitle-derived transcript revisions, cue provenance, signal-level audio diagnostics, and user-reviewed immutable global offset correction implemented; runtime verification pending |
| Transcription and transcript review | Local and hosted providers, revision listing/retrieval/edit API, subtitle-derived revisions, alignment diagnostics, and subtitle-first preparation routing implemented; real-media quality verification remains outstanding |
| Speaker diarization | Local pyannote adapter, overlap assignment, and API revision flow implemented; verification pending |
| Translation | Optional offline Argos and configurable OpenAI-compatible hosted adapters; six-language starter catalog, ISO/BCP-47 normalization, aligned segment translation, immutable revisions, edit API, and fit review implemented; provider runtime and language-quality verification pending |
| Voice generation | Provider-neutral voice ID contract, default local Piper provider, optional OpenAI-compatible hosted WAV synthesis, per-speaker assignments, pronunciation overrides, per-segment WAV artifacts, audio preview, immutable manifests, single-segment regeneration, delivery metadata, and timing assessment implemented; runtime verification pending |
| Emotion, delivery, and timing | Piper speaking-rate control, duration assessment, and conservative FFmpeg single-segment timing fit implemented; expressive emotion synthesis and interactive timeline editing remain outstanding |
| Lip synchronization | Shared contracts, host-side worker adapter, and pinned MuseTalk source assessment implemented; concrete GPU worker, face association, API orchestration, and synchronized rendering remain outstanding |
| Audio mixing | Implemented; automatic dialogue/music/effects stem separation and section-only re-rendering remain outstanding |
| Final rendering | Standard H.264/AAC export implemented; async jobs and lip-synced rendering remain outstanding |
| Studio UI | Modern web-first Studio with a recent-project welcome screen, last-project restoration, responsive navigation, accessible controls, media/subtitle workflows, transcript and translation revision editing, source-video preview, voice generation, measured job progress, soundtrack mixing, and final export |

> Keep this snapshot synchronized with the actual code. A planned feature should only be marked implemented after it exists and has been verified.

## 8. AI-agent execution protocol

This plan is intended to be usable by different coding agents without relying on prior chat history. Any agent working on DUBX must first read:

1. `AGENTS.md` — repository-wide working rules.
2. `PLAN.md` — roadmap, current milestone, and acceptance criteria.
3. `README.md` — setup and current capabilities.
4. Relevant architecture and API documentation, plus the source and tests for the area being changed.

### Task selection

- Work on the earliest incomplete milestone unless the task explicitly names another item.
- Break milestones into small, independently verifiable tasks.
- Before implementation, identify the exact files/modules expected to change, dependencies, and acceptance tests.
- Do not mark roadmap items complete based only on code being written; verify them with tests or a documented manual check.
- If a task is blocked by a missing contract or decision, document the blocker and propose the smallest compatible resolution rather than inventing a competing architecture.

### Parallel work

Parallel agents are encouraged when tasks have clear boundaries.

- Assign each agent explicit file or module ownership.
- Prefer independent work such as API contracts, isolated engine adapters, documentation, and tests.
- Shared interfaces and domain models must be agreed before dependent engine implementations begin.
- Do not have multiple agents edit the same file at the same time.
- Do not integrate unreviewed changes blindly. Reconcile interfaces, run the full relevant checks, and inspect the combined diff.
- Keep integration commits serialized to avoid lost updates and conflicting repository writes.

### Task completion report

Every completed task should report:

- Task and milestone addressed.
- Files added, changed, or removed.
- Design or interface decisions made.
- Tests and commands actually executed, with results.
- Known limitations or follow-up tasks.
- Roadmap checkboxes changed, if any.

Agents must distinguish clearly between tests that were run and tests that were merely added or recommended.

### Roadmap maintenance

- Keep this file as the single high-level source of truth for project progress.
- Update the current project snapshot and milestone status when implementation changes.
- Add detailed implementation notes to `docs/` rather than allowing this roadmap to become an implementation diary.
- If scope or sequencing changes, explain why in the relevant plan section and update dependent milestones.


### Subtitle ingestion implementation status

- [~] Implement external SRT, WebVTT, ASS and SSA parsers locally; runtime tests pending.
- [~] Implement immutable source-byte storage and separate normalized cue artifacts; runtime tests pending.
- [~] Implement external subtitle import API with file-size, encoding, format and media-ID validation; API tests pending.
- [x] Discover and extract supported embedded text subtitle streams; bitmap streams are listed but not converted.
- [x] Create immutable subtitle-derived transcript revisions and cue provenance links.
- [~] Add deterministic subtitle/audio alignment diagnostics and timing correction; signal-level checks and user-reviewed global offset preview/application are implemented, while automatic speech-based offset estimation, speech verification and UI review remain outstanding.



## Quality evaluation

- [x] Add a lightweight offline evaluation harness for reference-based transcription WER/CER, translation text-difference metrics, dialogue timing boundary error, and PCM WAV health.
- [x] Support optional human review ratings for translation accuracy/naturalness, voice naturalness, speaker consistency, and synchronization.
- [ ] Run representative real-media evaluation scenes across configured speech, translation, and TTS providers; record provider/model, language pair, and reviewer results before selecting defaults.

See `docs/quality-evaluation.md` for the manifest format and evaluation protocol. Automated text metrics do not measure semantic translation quality or perceived voice naturalness; those require fluent human review.
