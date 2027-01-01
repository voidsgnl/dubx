# DUBX architecture

DUBX is a modular monorepo organized around independently testable processing engines and a provider-neutral pipeline.

## Boundaries

- `apps/`: desktop, web, API, worker, and CLI entry points.
- `engines/`: media, subtitle ingestion/alignment, speech, speaker, translation, voice, emotion, lip-sync, audio, and rendering capabilities.
- `core/`: shared domain types, contracts, configuration, and utilities.
- `orchestration/`: pipeline execution, job lifecycle, progress, retries, and checkpoints.
- `providers/`: integrations with external AI and infrastructure services.
- `plugins/`: optional extensions behind stable interfaces.
- `studio/`: project timeline and editing workflows.

## Design rules

1. Engines expose stable interfaces and do not import UI code.
2. Provider-specific code stays behind adapters.
3. Pipeline stages exchange typed data and explicit artifacts.\n4. Subtitle parsing, stream discovery, and basic alignment are local media-engine responsibilities; transcription/translation intelligence is provider-backed and invoked only where needed.
4. Long-running work runs in workers; API requests create and observe jobs.
5. CPU is the baseline; CUDA/ROCm acceleration is optional.
6. Media, model weights, caches, and exports stay outside version control.
7. Start with local SQLite; add distributed infrastructure only when needed.
