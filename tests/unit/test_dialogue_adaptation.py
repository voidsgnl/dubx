import json
import uuid
from pathlib import Path

import pytest

from engines.translation import service


def make_translation(root: Path) -> tuple[str, str]:
    media_id = str(uuid.uuid4())
    project = root / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    directory = project / "artifacts" / "translations"
    directory.mkdir(parents=True)
    translation_id = str(uuid.uuid4())
    payload = {
        "media_id": media_id,
        "source_transcript_id": str(uuid.uuid4()),
        "source_language": "en",
        "target_language": "fr",
        "provider": "openai-compatible",
        "segments": [
            {
                "source_segment_index": 0,
                "start": 0.0,
                "end": 1.0,
                "source_text": "I do not know.",
                "translated_text": "Je ne sais vraiment pas.",
                "speaker_id": "speaker_001",
            },
            {
                "source_segment_index": 1,
                "start": 1.0,
                "end": 3.0,
                "source_text": "Hello.",
                "translated_text": "Bonjour.",
                "speaker_id": "speaker_002",
            },
        ],
        "translation_id": translation_id,
        "parent_id": None,
        "created_at": "2026-12-31T00:00:00+00:00",
    }
    (directory / f"{translation_id}.json").write_text(json.dumps(payload), encoding="utf-8")
    return media_id, translation_id


@pytest.mark.asyncio
async def test_adaptation_saves_only_over_budget_lines_as_child_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, translation_id = make_translation(tmp_path)

    class FakeAdapter:
        name = "fake-adapter"

        def adapt(self, text, *, target_language, max_characters, context=None):
            assert target_language == "fr"
            assert max_characters == 10
            assert context == "Two friends speaking"
            return "Sais pas."

    monkeypatch.setattr(service, "_get_adaptation_provider", lambda: FakeAdapter())
    result = await service.adapt_dialogue(
        media_id, translation_id, 10, context="Two friends speaking"
    )

    assert result["parent_id"] == translation_id
    assert result["adaptation_provider"] == "fake-adapter"
    assert result["segments"][0]["translated_text"] == "Sais pas."
    assert result["segments"][1]["translated_text"] == "Bonjour."
    original = service.get_translation(media_id, translation_id)
    assert original["segments"][0]["translated_text"] == "Je ne sais vraiment pas."


@pytest.mark.asyncio
async def test_adaptation_rejects_candidate_that_exceeds_budget_without_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, translation_id = make_translation(tmp_path)

    class BadAdapter:
        name = "bad-adapter"

        def adapt(self, text, *, target_language, max_characters, context=None):
            return "This is still much too long."

    monkeypatch.setattr(service, "_get_adaptation_provider", lambda: BadAdapter())
    with pytest.raises(service.TranslationError, match="still over budget"):
        await service.adapt_dialogue(media_id, translation_id, 10)

    directory = tmp_path / media_id / "artifacts" / "translations"
    assert len(list(directory.glob("*.json"))) == 1
