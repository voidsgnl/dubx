"""Provider interface for segment-level video lip synchronization."""

from pathlib import Path
from typing import Protocol

from core.lipsync import LipSyncSegmentInput, LipSyncSegmentResult


class LipSyncProvider(Protocol):
    """Contract implemented by local or hosted lip-sync engines.

    Providers receive one source video, one generated dialogue WAV, and the
    exact dialogue window. Implementations must write only to output_path and
    return an explicit skipped result when a scene cannot be processed safely
    (for example, no confidently matched visible face).
    """

    name: str

    def synchronize_segment(
        self,
        video_path: Path,
        audio_path: Path,
        output_path: Path,
        segment: LipSyncSegmentInput,
    ) -> LipSyncSegmentResult: ...
