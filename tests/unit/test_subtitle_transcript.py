import json
import uuid
from types import SimpleNamespace

import pytest

from engines.speech import service


def _subtitle_artifact(project_dir, media_id, subtitle_id):
    directory = project_dir / "artifacts" / "subtitles"
    directory.mkdir(parents=True)
    payload = {
        "subtitle_id": subtitle_id,
        "media_id": media_id,
        "filename": "english.srt",
        "format": "srt",
        "language": "en",
        "cue_count": 2,
        "cues": [
            {"cue_id": "1", "start": 1.0, "end": 2.2, "text": "Hello there!", "settings": None},
            {"cue_id": "2", "start": 3.0, "end": 4.0, "text": "Welcome back.", "settings": None},
        ],
    }
    path = directory / f"{subtitle_id}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_list_subtitle_imports_returns_track_summaries(tmp_path, monkeypatch):
    media_id, subtitle_id = str(uuid.uuid4()), str(uuid.uuid4())
    _subtitle_artifact(tmp_path, media_id, subtitle_id)
    monkeypatch.setattr(service, "_project_dir", lambda _: tmp_path)
    result = service.list_subtitle_imports(media_id)
    assert len(result) == 1
    assert result[0]["subtitle_id"] == subtitle_id
    assert result[0]["language"] == "en"
    assert result[0]["cue_count"] == 2


def test_create_transcript_from_subtitle_preserves_cue_provenance_and_source(tmp_path, monkeypatch):
    media_id, subtitle_id = str(uuid.uuid4()), str(uuid.uuid4())
    source_path = _subtitle_artifact(tmp_path, media_id, subtitle_id)
    original_source = source_path.read_bytes()
    monkeypatch.setattr(service, "_project_dir", lambda _: tmp_path)
    monkeypatch.setattr(service, "get_media", lambda _: SimpleNamespace(duration_seconds=90.0))

    created = service.create_transcript_from_subtitle(media_id, subtitle_id)
    transcript_id = created["transcript_id"]
    assert created["source_kind"] == "subtitle"
    assert created["source_subtitle_id"] == subtitle_id
    assert created["model"] == "subtitle-import"
    assert created["segments"][0]["source_cue_id"] == "1"
    assert created["segments"][1]["source_cue_id"] == "2"
    assert source_path.read_bytes() == original_source

    loaded = service.get_transcript(media_id, transcript_id)
    assert loaded["source_kind"] == "subtitle"
    assert loaded["segments"][0]["source_subtitle_id"] == subtitle_id
    assert loaded["segments"][0]["source_cue_id"] == "1"


def test_create_transcript_from_subtitle_rejects_wrong_media_and_invalid_id(tmp_path, monkeypatch):
    media_id, other_media_id, subtitle_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    _subtitle_artifact(tmp_path, other_media_id, subtitle_id)
    monkeypatch.setattr(service, "_project_dir", lambda _: tmp_path)
    with pytest.raises(service.TranscriptionError) as wrong_media:
        service.create_transcript_from_subtitle(media_id, subtitle_id)
    assert wrong_media.value.status_code == 404
    with pytest.raises(service.TranscriptionError) as invalid:
        service.create_transcript_from_subtitle(media_id, "../bad")
    assert invalid.value.status_code == 400


def test_create_transcript_from_subtitle_rejects_cue_beyond_media_duration(tmp_path, monkeypatch):
    media_id, subtitle_id = str(uuid.uuid4()), str(uuid.uuid4())
    _subtitle_artifact(tmp_path, media_id, subtitle_id)
    monkeypatch.setattr(service, "_project_dir", lambda _: tmp_path)
    monkeypatch.setattr(service, "get_media", lambda _: SimpleNamespace(duration_seconds=3.0))
    with pytest.raises(service.TranscriptionError) as error:
        service.create_transcript_from_subtitle(media_id, subtitle_id)
    assert error.value.status_code == 422


def test_editing_transcript_cannot_forge_or_retain_changed_cue_provenance(tmp_path, monkeypatch):
    media_id, subtitle_id = str(uuid.uuid4()), str(uuid.uuid4())
    _subtitle_artifact(tmp_path, media_id, subtitle_id)
    monkeypatch.setattr(service, "_project_dir", lambda _: tmp_path)
    monkeypatch.setattr(service, "get_media", lambda _: SimpleNamespace(duration_seconds=90.0))
    created = service.create_transcript_from_subtitle(media_id, subtitle_id)
    transcript_id = created["transcript_id"]

    from core.speech import TranscriptSegment
    edited = [
        TranscriptSegment(
            start=1.0, end=2.2, text="Edited greeting",
            source_kind="subtitle", source_subtitle_id="forged", source_cue_id="forged",
        )
    ]
    revision = service.revise_transcript(media_id, transcript_id, edited)
    assert revision["source_kind"] == "subtitle"
    assert revision["source_subtitle_id"] == subtitle_id
    assert revision["segments"][0]["source_kind"] is None
    assert revision["segments"][0]["source_subtitle_id"] is None
    assert revision["segments"][0]["source_cue_id"] is None
