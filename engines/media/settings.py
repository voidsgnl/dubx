"""Persistence for project-level dubbing settings."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from pydantic import ValidationError

from core.dubbing import DubbingSettings


class DubbingSettingsError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _settings_path(media_id: str) -> Path:
    try:
        normalized_id = str(uuid.UUID(media_id))
    except (ValueError, AttributeError) as exc:
        raise DubbingSettingsError("Invalid media identifier.") from exc

    project_dir = (
        Path(os.environ.get("DUBX_MEDIA_ROOT", "data/projects")).expanduser().resolve()
        / normalized_id
    )
    if not project_dir.is_dir():
        raise DubbingSettingsError("Unknown media project.", 404)
    return project_dir / "settings" / "dubbing.json"


def get_dubbing_settings(media_id: str) -> dict[str, object]:
    path = _settings_path(media_id)
    if not path.exists():
        return DubbingSettings().model_dump(mode="json")
    try:
        settings = DubbingSettings.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as exc:
        raise DubbingSettingsError("Stored dubbing settings are invalid.", 500) from exc
    return settings.model_dump(mode="json")


def save_dubbing_settings(
    media_id: str, settings: DubbingSettings
) -> dict[str, object]:
    path = _settings_path(media_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".dubbing-{uuid.uuid4().hex}.tmp")
    try:
        temporary_path.write_text(settings.model_dump_json(indent=2) + "\n", encoding="utf-8")
        temporary_path.replace(path)
    except OSError as exc:
        temporary_path.unlink(missing_ok=True)
        raise DubbingSettingsError("Could not save project dubbing settings.", 500) from exc
    return settings.model_dump(mode="json")
