import uuid
from pathlib import Path

import pytest

from engines.speech import preparation


@pytest.mark.asyncio
async def test_automatically_uses_single_usable_subtitle_without_transcription(monkeypatch):
    track = {"subtitle_id": str(uuid.uuid4()), "filename": "movie.en.srt", "cue_count": 12}
    expected = {"transcript_id": str(uuid.uuid4()), "status": "created_from_subtitle"}
    monkeypatch.setattr(preparation, "list_subtitle_imports", lambda _: [track])
    monkeypatch.setattr(preparation, "create_transcript_from_subtitle", lambda *_: expected)

    async def fail_transcription(*args, **kwargs):
        raise AssertionError("transcription must not run when one usable subtitle exists")

    monkeypatch.setattr(preparation, "transcribe_media", fail_transcription)
    result = await preparation.prepare_transcript(str(uuid.uuid4()))

    assert result["preparation_source"] == "subtitle"
    assert result["transcription_requested"] is False
    assert result["selected_subtitle"] == track


@pytest.mark.asyncio
async def test_requires_selection_when_multiple_usable_subtitles_exist(monkeypatch):
    tracks = [
        {"subtitle_id": str(uuid.uuid4()), "filename": "movie.en.srt", "cue_count": 10},
        {"subtitle_id": str(uuid.uuid4()), "filename": "movie.fr.srt", "cue_count": 10},
    ]
    monkeypatch.setattr(preparation, "list_subtitle_imports", lambda _: tracks)

    async def fail_transcription(*args, **kwargs):
        raise AssertionError("ambiguous subtitle tracks must not trigger transcription")

    monkeypatch.setattr(preparation, "transcribe_media", fail_transcription)
    with pytest.raises(preparation.TranscriptPreparationError) as error:
        await preparation.prepare_transcript(str(uuid.uuid4()))

    assert error.value.status_code == 409
    assert error.value.available_subtitles == tracks


@pytest.mark.asyncio
async def test_explicit_subtitle_selection_works_with_multiple_tracks(monkeypatch):
    first = {"subtitle_id": str(uuid.uuid4()), "filename": "movie.en.srt", "cue_count": 10}
    second = {"subtitle_id": str(uuid.uuid4()), "filename": "movie.fr.srt", "cue_count": 11}
    expected = {"transcript_id": str(uuid.uuid4())}
    monkeypatch.setattr(preparation, "list_subtitle_imports", lambda _: [first, second])
    monkeypatch.setattr(preparation, "create_transcript_from_subtitle", lambda _, selected: expected if selected == second["subtitle_id"] else None)

    result = await preparation.prepare_transcript(str(uuid.uuid4()), subtitle_id=second["subtitle_id"])

    assert result["selected_subtitle"] == second
    assert result["preparation_source"] == "subtitle"


@pytest.mark.asyncio
async def test_falls_back_to_transcription_when_no_usable_subtitles_exist(monkeypatch):
    expected = {"transcript_id": str(uuid.uuid4()), "status": "transcribed"}
    monkeypatch.setattr(
        preparation, "list_subtitle_imports",
        lambda _: [{"subtitle_id": str(uuid.uuid4()), "filename": "empty.srt", "cue_count": 0}],
    )

    async def transcribe(media_id, *, language=None):
        assert language == "en"
        return expected

    monkeypatch.setattr(preparation, "transcribe_media", transcribe)
    result = await preparation.prepare_transcript(str(uuid.uuid4()), language="en")

    assert result["preparation_source"] == "speech_recognition"
    assert result["transcription_requested"] is True
    assert result["selected_subtitle"] is None


@pytest.mark.asyncio
async def test_rejects_unavailable_explicit_subtitle(monkeypatch):
    track = {"subtitle_id": str(uuid.uuid4()), "filename": "empty.srt", "cue_count": 0}
    monkeypatch.setattr(preparation, "list_subtitle_imports", lambda _: [track])

    with pytest.raises(preparation.TranscriptPreparationError) as error:
        await preparation.prepare_transcript(str(uuid.uuid4()), subtitle_id=track["subtitle_id"])

    assert error.value.status_code == 404
