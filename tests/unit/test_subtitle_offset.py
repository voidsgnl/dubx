import pytest

from core.speech import TranscriptResult, TranscriptSegment
from engines.speech import service


@pytest.fixture
def transcript_revision(tmp_path, monkeypatch):
    parent = TranscriptResult(
        media_id="media-1",
        language="en",
        duration_seconds=20.0,
        model="subtitle-import",
        source_kind="subtitle",
        source_subtitle_id="subtitle-1",
        segments=[
            TranscriptSegment(
                start=2.0, end=4.0, text="First line",
                source_kind="subtitle", source_subtitle_id="subtitle-1", source_cue_id="cue-1",
            ),
            TranscriptSegment(
                start=7.0, end=9.0, text="Second line",
                source_kind="subtitle", source_subtitle_id="subtitle-1", source_cue_id="cue-2",
            ),
        ],
    )
    revision_path = tmp_path / "parent.json"
    revision_path.touch()
    monkeypatch.setattr(service, "_project_dir", lambda media_id: tmp_path)
    monkeypatch.setattr(service, "_find_revision", lambda project, transcript_id: revision_path)
    monkeypatch.setattr(service, "_read_revision", lambda path: (parent, {"transcript_id": "parent-1"}))
    return parent, tmp_path


def test_offset_preview_is_non_destructive(transcript_revision):
    parent, _ = transcript_revision
    preview = service.preview_transcript_offset("media-1", "parent-1", -0.5)
    assert preview["applied"] is False
    assert preview["segments"][0]["proposed_start"] == 1.5
    assert preview["segments"][1]["proposed_end"] == 8.5
    assert parent.segments[0].start == 2.0


def test_offset_preview_rejects_cues_outside_media(transcript_revision):
    with pytest.raises(service.TranscriptionError):
        service.preview_transcript_offset("media-1", "parent-1", -3.0)
    with pytest.raises(service.TranscriptionError):
        service.preview_transcript_offset("media-1", "parent-1", 12.0)


def test_apply_offset_creates_child_and_preserves_subtitle_provenance(
    transcript_revision, monkeypatch
):
    parent, project_dir = transcript_revision
    saved = {}

    def save_revision(project, result, *, parent_id):
        saved["result"] = result
        saved["parent_id"] = parent_id
        return {"transcript_id": "child-1"}, project / "child-1.json"

    monkeypatch.setattr(service, "_save_revision", save_revision)
    result = service.apply_transcript_offset("media-1", "parent-1", 1.25)
    assert result["status"] == "offset_applied"
    assert saved["parent_id"] == "parent-1"
    assert saved["result"].segments[0].start == 3.25
    assert saved["result"].segments[0].source_cue_id == "cue-1"
    assert saved["result"].segments[1].end == 10.25
    assert parent.segments[0].start == 2.0


def test_offset_preview_rejects_wrong_media(transcript_revision):
    with pytest.raises(service.TranscriptionError) as error:
        service.preview_transcript_offset("other-media", "parent-1", 0.5)
    assert error.value.status_code == 404


def test_offset_preview_requires_subtitle_derived_transcript(transcript_revision, monkeypatch):
    parent, _ = transcript_revision
    monkeypatch.setattr(
        service, "_read_revision",
        lambda path: (parent.model_copy(update={"source_kind": "speech_recognition", "source_subtitle_id": None}), {}),
    )
    with pytest.raises(service.TranscriptionError) as error:
        service.preview_transcript_offset("media-1", "parent-1", 0.5)
    assert error.value.status_code == 422
