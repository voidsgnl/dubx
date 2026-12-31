import json
import uuid
from pathlib import Path

import pytest

from core.translation import TranslationSegment
from engines.speech import service as speech_service
from engines.translation import service


def make_project(root: Path) -> tuple[str, str]:
    media_id = str(uuid.uuid4())
    project = root / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    directory = project / "artifacts" / "transcripts"
    directory.mkdir(parents=True)
    transcript_id = str(uuid.uuid4())
    payload = {
        "media_id": media_id,
        "language": "en",
        "language_probability": 0.99,
        "duration_seconds": 3.0,
        "model": "test",
        "segments": [
            {"start": 0.2, "end": 1.2, "text": "Hello.", "speaker_id": "speaker_001"},
            {"start": 1.4, "end": 2.5, "text": "Goodbye.", "speaker_id": None},
        ],
        "speakers": [{"speaker_id": "speaker_001", "label": "Speaker 1"}],
        "transcript_id": transcript_id,
        "parent_id": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    (directory / f"{transcript_id}.json").write_text(json.dumps(payload), encoding="utf-8")
    return media_id, transcript_id


class FakeProvider:
    name = "fake"

    def translate(self, text, *, source_language, target_language):
        return f"[{target_language}] {text}"


@pytest.mark.asyncio
async def test_translation_preserves_timing_and_speakers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeProvider())
    media_id, transcript_id = make_project(tmp_path)

    result = await service.translate_transcript(media_id, transcript_id, "fr")

    assert result["parent_id"] is None
    assert result["target_language"] == "fr"
    assert result["segments"][0]["start"] == 0.2
    assert result["segments"][0]["speaker_id"] == "speaker_001"
    assert result["segments"][1]["translated_text"] == "[fr] Goodbye."


def test_translation_edit_creates_immutable_child_and_preserves_alignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, transcript_id = make_project(tmp_path)
    directory = tmp_path / media_id / "artifacts" / "translations"
    directory.mkdir(parents=True)
    translation_id = str(uuid.uuid4())
    payload = {
        "media_id": media_id,
        "source_transcript_id": transcript_id,
        "source_language": "en",
        "target_language": "fr",
        "provider": "test",
        "segments": [
            {"source_segment_index": 0, "start": 0.2, "end": 1.2, "source_text": "Hello.",
             "translated_text": "Bonjour.", "speaker_id": "speaker_001"},
            {"source_segment_index": 1, "start": 1.4, "end": 2.5, "source_text": "Goodbye.",
             "translated_text": "Au revoir.", "speaker_id": None},
        ],
        "translation_id": translation_id,
        "parent_id": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    (directory / f"{translation_id}.json").write_text(json.dumps(payload), encoding="utf-8")

    edited = [
        TranslationSegment(**{**item, "translated_text": "Edited " + item["translated_text"]})
        for item in payload["segments"]
    ]
    child = service.revise_translation(media_id, translation_id, edited)

    assert child["parent_id"] == translation_id
    assert child["segments"][0]["translated_text"] == "Edited Bonjour."
    assert json.loads((directory / f"{translation_id}.json").read_text())["segments"][0][
        "translated_text"
    ] == "Bonjour."


def test_rejects_edits_that_change_source_alignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, transcript_id = make_project(tmp_path)
    directory = tmp_path / media_id / "artifacts" / "translations"
    directory.mkdir(parents=True)
    translation_id = str(uuid.uuid4())
    payload = {
        "media_id": media_id, "source_transcript_id": transcript_id,
        "source_language": "en", "target_language": "fr", "provider": "test",
        "segments": [{
            "source_segment_index": 0, "start": 0.2, "end": 1.2,
            "source_text": "Hello.", "translated_text": "Bonjour.", "speaker_id": "speaker_001"
        }],
        "translation_id": translation_id, "parent_id": None, "created_at": "now",
    }
    (directory / f"{translation_id}.json").write_text(json.dumps(payload), encoding="utf-8")
    edited = [TranslationSegment(
        source_segment_index=0, start=0.0, end=1.2, source_text="Hello.",
        translated_text="Salut.", speaker_id="speaker_001"
    )]
    with pytest.raises(service.TranslationError, match="cannot be changed"):
        service.revise_translation(media_id, translation_id, edited)
