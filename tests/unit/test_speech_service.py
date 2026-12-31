import json
import uuid
from pathlib import Path

import pytest

from core.speech import TranscriptResult
from engines.speech import service


class FakeProvider:
    def transcribe(self, audio_path: Path, *, media_id: str, language: str | None = None):
        assert audio_path.is_file()
        return TranscriptResult(
            media_id=media_id,
            language=language or "en",
            language_probability=0.98,
            duration_seconds=3.2,
            model="fake",
            segments=[
                {"start": 0.2, "end": 1.4, "text": "Hello there.", "speaker_id": None}
            ],
        )


def make_project(root: Path) -> str:
    media_id = str(uuid.uuid4())
    project = root / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    audio = project / "artifacts" / "audio"
    audio.mkdir(parents=True)
    (audio / "speech.wav").write_bytes(b"wav")
    return media_id


@pytest.mark.asyncio
async def test_transcribes_prepared_audio_and_persists_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeProvider())
    media_id = make_project(tmp_path)

    result = await service.transcribe_media(media_id, language="en")

    assert result["status"] == "transcribed"
    assert result["segments"][0]["text"] == "Hello there."
    saved = json.loads(Path(str(result["path"])).read_text(encoding="utf-8"))
    assert saved["transcript_id"] == result["transcript_id"]
    assert saved["media_id"] == media_id


@pytest.mark.asyncio
async def test_requires_prepared_audio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")

    with pytest.raises(service.TranscriptionError, match="Extract audio") as error:
        await service.transcribe_media(media_id)

    assert error.value.status_code == 409


@pytest.mark.asyncio
async def test_reports_missing_optional_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = make_project(tmp_path)

    class MissingProvider:
        def transcribe(self, *args, **kwargs):
            raise RuntimeError("Local transcription is not installed.")

    monkeypatch.setattr(service, "_get_provider", lambda: MissingProvider())
    with pytest.raises(service.TranscriptionError) as error:
        await service.transcribe_media(media_id)

    assert error.value.status_code == 503
