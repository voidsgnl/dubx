"""Project-level dubbing mode settings."""

from pydantic import BaseModel, ConfigDict


class DubbingSettings(BaseModel):
    """Settings that determine which post-voice video path a project uses."""

    model_config = ConfigDict(extra="forbid")

    # Standard dubbing is the default. Lip-sync is an explicit opt-in per project.
    lip_sync_enabled: bool = False
