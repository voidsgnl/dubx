from pathlib import Path

import pytest

from engines.speech.provider import FasterWhisperProvider


def test_provider_normalizes_segments_without_loading_model() -> None:
    class FakeSegment:
        def __init__(self, start, end, text):
            self.start = start
            self.end = end
            self.text = text
            self.avg_logprob = -0.5

    class FakeInfo:
        language = "en"
        language_probability = 0.9
        duration = 2.0

    class FakeModel:
        def transcribe(self, *args, **kwargs):
            return iter(
                [
                    FakeSegment(-0.1, 1.0, " Hello "),
                    FakeSegment(1.0, 1.0, " "),
                    FakeSegment(1.1, 2.0, "world"),
                ]
            ), FakeInfo()

    provider = FasterWhisperProvider()
    provider._model = FakeModel()
    result = provider.transcribe(Path("speech.wav"), media_id="media-1")

    assert [segment.text for segment in result.segments] == ["Hello", "world"]
    assert result.segments[0].start == 0
    assert result.language == "en"
    assert result.segments[0].confidence == pytest.approx(0.6065, abs=1e-4)


def test_transcript_segment_rejects_invalid_time_range() -> None:
    from pydantic import ValidationError

    from core.speech import TranscriptSegment

    with pytest.raises(ValidationError, match="end must be after its start"):
        TranscriptSegment(start=1.0, end=1.0, text="Invalid")

    with pytest.raises(ValidationError, match="text cannot be empty"):
        TranscriptSegment(start=0.0, end=1.0, text="  ")
