import json
import uuid
from pathlib import Path

import pytest

from core.speech import TranscriptResult
from engines.speaker import service
from engines.speaker.provider import SpeakerTurn


def sample_transcript() -> TranscriptResult:
    return TranscriptResult(
        media_id="media",
        language="en",
        duration_seconds=5.0,
        model="test",
        segments=[
            {"start": 0.0, "end": 1.0, "text": "First line"},
            {"start": 1.2, "end": 2.0, "text": "Second line"},
            {"start": 3.0, "end": 4.0, "text": "Unclear line"},
        ],
    )


def test_assigns_ids_in_first_appearance_order() -> None:
    result = service._assign_speakers(
        sample_transcript(),
        [SpeakerTurn(0.0, 1.1, "B"), SpeakerTurn(1.1, 2.2, "A")],
    )
    assert [segment.speaker_id for segment in result.segments] == [
        "speaker_001", "speaker_002", None
    ]
    assert [speaker.label for speaker in result.speakers] == ["Speaker 1", "Speaker 2"]


def test_uses_largest_overlap_for_segment_assignment() -> None:
    result = service._assign_speakers(
        sample_transcript(),
        [SpeakerTurn(0.0, 0.3, "A"), SpeakerTurn(0.3, 1.0, "B")],
    )
    assert result.segments[0].speaker_id == "speaker_002"


def test_no_turns_leaves_segments_unassigned() -> None:
    result = service._assign_speakers(sample_transcript(), [])
    assert all(segment.speaker_id is None for segment in result.segments)
    assert result.speakers == []


@pytest.mark.asyncio
async def test_diarization_saves_speaker_assignments_as_child_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    audio = project / "artifacts" / "audio"
    audio.mkdir(parents=True)
    (audio / "speech.wav").write_bytes(b"wav")
    transcripts = project / "artifacts" / "transcripts"
    transcripts.mkdir(parents=True)

    transcript_id = str(uuid.uuid4())
    source = sample_transcript().model_copy(update={"media_id": media_id})
    (transcripts / f"{transcript_id}.json").write_text(
        json.dumps({
            **source.model_dump(mode="json"),
            "transcript_id": transcript_id,
            "parent_id": None,
            "created_at": "2026-01-01T00:00:00+00:00",
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))

    class FakeProvider:
        def diarize(self, audio_path: Path):
            assert audio_path.is_file()
            return [SpeakerTurn(0.0, 1.1, "A"), SpeakerTurn(1.1, 2.5, "B")]

    monkeypatch.setattr(service, "_get_provider", lambda: FakeProvider())
    result = await service.diarize_transcript(media_id, transcript_id)

    assert result["parent_id"] == transcript_id
    assert result["segments"][0]["speaker_id"] == "speaker_001"
    assert result["segments"][1]["speaker_id"] == "speaker_002"
    assert len(result["speakers"]) == 2

    stored = service.transcript_service.get_transcript(
        media_id, str(result["transcript_id"])
    )
    assert stored["speakers"][0]["speaker_id"] == "speaker_001"
