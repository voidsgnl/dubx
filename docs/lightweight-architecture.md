# Lightweight application architecture

## Decision

DUBX is a lightweight movie dubbing and localization application. A small local application owns media files, project state, editing, deterministic processing, and final output. Tasks that require language or generative intelligence are delegated to optional, replaceable AI providers, normally through external APIs.

This is a product requirement, not a later optimization. New features must not silently make large local models, GPU runtimes, or persistent background services mandatory.

## Default installation

The standard installation should contain only what is needed to run the application and perform local media work:

- DUBX application and API.
- FFmpeg and FFprobe for media inspection, audio processing, mixing, and rendering.
- Lightweight subtitle parsing and timeline utilities.
- SQLite for local project and job metadata.
- Small supporting Python/runtime dependencies.

The standard installation must not download or bundle AI model weights, voice-model packs, CUDA/PyTorch stacks, or large inference runtimes. It must not require a GPU.

Measure package size, installed dependency footprint, idle memory use, and startup time as the application matures. Keep optional integrations outside the default dependency set.

## Responsibility split

| Capability | Default responsibility | AI/provider requirement |
|---|---|---|
| Project and media management | Local DUBX core | None |
| Media inspection and stream discovery | FFprobe | None |
| Subtitle import, parsing, normalization | Local DUBX core | None |
| Basic subtitle/audio timing checks | Local signal processing | None |
| Manual transcript and translation editing | Local DUBX core | None |
| Audio extraction, conversion, mixing | FFmpeg | None |
| Video rendering and export | FFmpeg | None |
| Speech recognition | User-selected provider | Optional API |
| Speaker diarization | User-selected provider | Optional API |
| Translation and dialogue adaptation | User-selected provider | Optional API |
| Voice generation | User-selected provider | Optional API |
| Dialogue/music separation | User-selected provider or optional plugin | Optional |
| Face-to-speaker intelligence | User-selected provider or optional plugin | Optional |
| Lip synchronization | Specialized user-selected provider | Optional API |

A capability may have an optional self-hosted implementation in the future, but it must be isolated as an opt-in plugin or advanced deployment. It must not increase the default installation footprint.

## API provider behavior

- Providers are selected and configured by the user, independently per capability.
- No AI provider is required to launch DUBX or manage a project.
- AI requests run only when the user invokes a feature or explicitly enables an automation.
- Subtitle-first processing avoids unnecessary speech-to-text requests when usable subtitles are available.
- Before sending media or dialogue to a provider, disclose what will be sent and honor project data-sharing settings.
- Keep provider credentials out of project files, logs, and API responses.
- Show provider, operation, usage, and available cost information for each AI task. Do not imply that API usage is free.
- Support retries and actionable provider errors without silently switching providers.
- Do not initialize, download, or warm up AI models during application startup.

External APIs require an internet connection and may charge for usage. DUBX itself should not require a mandatory AI subscription. Users can continue with local/manual work when offline; provider-backed intelligence is unavailable until connectivity returns.

## Offline workflow

Offline use should support project creation, media import and inspection, subtitle parsing, manual dialogue and translation editing, audio processing, mixing, and rendering, provided the required media utilities are installed.

Features that need AI intelligence must clearly show that a provider connection is required. Never imply that API-backed transcription, translation, voice generation, or lip synchronization works offline.

## Data and storage

- Keep source media and project artifacts on the user's machine by default.
- Use SQLite for lightweight project, media, and job metadata; avoid a database server.
- Keep large media artifacts on disk and store paths/metadata in SQLite rather than storing media bytes in the database.
- Preserve imported source media and immutable revision history.
- Send only the minimum selected content needed for a provider operation.
- Make provider data sharing explicit and configurable.

## Engineering rules

1. Keep the base dependency set small and free of ML inference packages.
2. Put provider-specific network and request logic behind stable capability interfaces.
3. Do not couple project, subtitle, timeline, or rendering code to a particular AI vendor.
4. Load provider adapters only when their capability is invoked.
5. Avoid always-on workers or polling when no work is queued.
6. Keep local processing deterministic, cancellable where appropriate, and independently testable.
7. Treat optional local model integrations as opt-in plugins with separate installation instructions.
8. Add performance and footprint checks before expanding the default dependency set.

## Current repository status

The repository contains optional local adapters for Faster-Whisper, pyannote, Argos Translate, Ollama-based adaptation, Piper, and a MuseTalk worker boundary. These were developed before this lightweight-first decision was made. They are not evidence that the standard DUBX installation should require those packages or model assets. Retain or refactor them as optional integrations; do not install their extras or download their weights as part of the default setup.

This document defines the target architecture. It does not claim that external API adapters, provider billing, complete offline workflows, or the final lightweight desktop package are already implemented.
