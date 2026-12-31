#!/usr/bin/env bash
set -euo pipefail
uv run uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
