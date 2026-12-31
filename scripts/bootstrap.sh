#!/usr/bin/env bash
set -euo pipefail
command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
command -v ffmpeg >/dev/null || { echo 'FFmpeg is required.' >&2; exit 1; }
command -v uv >/dev/null || { echo 'Install uv: https://docs.astral.sh/uv/' >&2; exit 1; }
uv sync --all-groups
