from pathlib import Path

from engines.speech.provider import FasterWhisperProvider


def test_provider_normalizes_segments_without_loading_model() -> None:
    class FakeSegment:
        def __init__(self, start, end, text):
            self.start = start
            self.end = end
            self.text = text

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
