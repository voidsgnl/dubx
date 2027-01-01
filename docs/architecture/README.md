# DUBX architecture

DUBX is a lightweight media application with a local project engine and optional provider-backed AI capabilities.

## Boundaries

- `apps/`: API, desktop, web, worker, and CLI entry points.
- `engines/`: independently testable local media and optional AI capability engines.
- `core/`: shared domain models, contracts, configuration, errors, and utilities.
- `orchestration/`: explicit pipeline/job execution, progress, retries, and checkpoints.
- `providers/`: replaceable external AI and infrastructure service adapters.
- `plugins/`: opt-in extensions, including any future self-hosted model integrations.
- `studio/`: project timeline, editing, preview, and review workflows.

## Lightweight-first rules

1. The standard installation must not include ML inference runtimes, model weights, CUDA/PyTorch, or a GPU requirement.
2. Local core responsibilities include project/media management, FFprobe inspection, subtitle parsing, deterministic alignment checks, editing, audio processing, mixing, and rendering.
3. Speech recognition, diarization, translation, dialogue adaptation, voice generation, and lip synchronization are optional provider-backed capabilities.
4. External providers are selected per capability and invoked only when requested; no model is downloaded or initialized at application startup.
5. API calls must disclose data sharing, keep credentials out of logs/project files, and expose provider usage and cost information where available.
6. Keep source media and large generated artifacts on disk. Use SQLite for local metadata rather than requiring a database server.
7. Offline/manual workflows remain usable for operations that do not require AI. Provider-backed intelligence requires internet connectivity.
8. Any self-hosted model implementation remains an opt-in plugin or advanced deployment, separate from default dependencies.

## Engineering rules

- Engines expose stable interfaces and do not import UI code.
- Provider-specific code stays behind adapters.
- Pipeline stages exchange typed data and explicit artifacts.
- Subtitle parsing, stream discovery, and basic alignment are local media-engine responsibilities; speech recognition and translation intelligence are provider-backed and invoked only where needed.
- Run long tasks as explicit jobs; avoid idle background services and unnecessary polling.
- Keep CPU usage and installation footprint low by default.
