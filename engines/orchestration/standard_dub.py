"""One-call orchestration for the standard, non-lip-synced dubbing export."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.audio import AudioMixRequest
from engines.audio.mixer import AudioMixError, create_audio_mix
from engines.rendering.renderer import RenderError, RenderRequest, create_render


class StandardDubRequest(BaseModel):
    """Create a final standard dub from an already generated voice revision."""

    model_config = ConfigDict(extra="forbid")

    voice_revision_id: str = Field(min_length=36, max_length=36)
    audio_mix: AudioMixRequest = Field(default_factory=AudioMixRequest)
    profile: Literal["mp4_h264"] = "mp4_h264"
    video_crf: int = Field(default=20, ge=16, le=28)
    preset: Literal["ultrafast", "veryfast", "faster", "fast", "medium", "slow"] = "medium"
    audio_bitrate: Literal["128k", "192k", "256k", "320k"] = "192k"


class StandardDubError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int,
        *,
        stage: Literal["mix", "render"],
        mix_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.stage = stage
        self.mix_id = mix_id


async def create_standard_dub(media_id: str, request: StandardDubRequest) -> dict[str, object]:
    """Mix an existing voice revision, then render and return the final export."""
    try:
        mix = await create_audio_mix(media_id, request.voice_revision_id, request.audio_mix)
    except AudioMixError as exc:
        raise StandardDubError(str(exc), exc.status_code, stage="mix") from exc

    mix_id = str(mix["mix_id"])
    render_request = RenderRequest(
        mix_id=mix_id,
        profile=request.profile,
        video_crf=request.video_crf,
        preset=request.preset,
        audio_bitrate=request.audio_bitrate,
    )
    try:
        export = await create_render(media_id, render_request)
    except RenderError as exc:
        raise StandardDubError(
            str(exc), exc.status_code, stage="render", mix_id=mix_id
        ) from exc

    return {
        "status": "completed",
        "media_id": media_id,
        "voice_revision_id": request.voice_revision_id,
        "mix": mix,
        "export": export,
    }
