# Contributing to DUBX

## Development principles

- Keep processing engines independently testable.
- Put external integrations behind provider interfaces.
- Do not commit media files, model weights, credentials, or generated artifacts.
- Add tests for pipeline behavior and provider contracts.
- Keep changes focused and document architectural decisions that affect module boundaries.

## Local setup

Install Python 3.11+, FFmpeg, and `uv`, then run `bash scripts/bootstrap.sh`.
