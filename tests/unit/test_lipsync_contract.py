import pytest
from pydantic import ValidationError

from core.lipsync import LipSyncSegmentInput, LipSyncSegmentResult


def test_lipsync_segment_input_accepts_reviewed_speaker_and_face_track() -> None:
    segment = LipSyncSegmentInput(
        source_segment_index=3,
        start=4.25,
        end=6.75,
        speaker_id="speaker_002",
        face_track_id="face_track_01",
    )

    assert segment.source_segment_index == 3
    assert segment.end - segment.start == 2.5
    assert segment.face_track_id == "face_track_01"


@pytest.mark.parametrize(
    ("start", "end"),
    [(2.0, 2.0), (3.0, 2.0), (-1.0, 2.0), (0.0, float("inf"))],
)
def test_lipsync_segment_input_rejects_invalid_time_windows(start: float, end: float) -> None:
    with pytest.raises(ValidationError):
        LipSyncSegmentInput(source_segment_index=0, start=start, end=end)


def test_synchronized_result_requires_output_path() -> None:
    with pytest.raises(ValidationError, match="output path"):
        LipSyncSegmentResult(
            source_segment_index=0,
            start=0,
            end=1,
            provider="test",
            status="synchronized",
        )


def test_skipped_result_has_no_output_and_must_explain_why() -> None:
    result = LipSyncSegmentResult(
        source_segment_index=2,
        start=4,
        end=5,
        provider="test",
        status="skipped",
        warnings=["No confident face match was available."],
    )

    assert result.status == "skipped"
    assert result.output_path is None
    assert result.warnings

    with pytest.raises(ValidationError, match="at least one warning"):
        LipSyncSegmentResult(
            source_segment_index=2,
            start=4,
            end=5,
            provider="test",
            status="skipped",
        )


def test_result_rejects_invalid_confidence_and_skipped_output() -> None:
    with pytest.raises(ValidationError):
        LipSyncSegmentResult(
            source_segment_index=0,
            start=0,
            end=1,
            provider="test",
            status="synchronized",
            output_path="segment.mp4",
            confidence=1.2,
        )

    with pytest.raises(ValidationError, match="cannot claim an output path"):
        LipSyncSegmentResult(
            source_segment_index=0,
            start=0,
            end=1,
            provider="test",
            status="skipped",
            output_path="segment.mp4",
            warnings=["Face match uncertain."],
        )
