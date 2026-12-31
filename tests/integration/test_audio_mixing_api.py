import json
import shutil
import subprocess
import uuid
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="FFmpeg and FFprobe are required",
)


def _make_project(root: Path, *, background_stem: bool = False) -> tuple[str, str]:
    media_id = str(uuid.uuid4())
    project = root / media_id
    source = project / "source" / "original.mp4"
    source.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
            "color=c=black:s=64x64:r=25:d=2", "-f", "lavfi", "-i",
            "sine=frequency=220:duration=2", "-shortest", "-c:v", "mpeg4",
            "-c:a", "aac", str(source),
        ], check=True,
    )
    if background_stem:
        audio_dir = project / "artifacts" / "audio"
        audio_dir.mkdir(parents=True)
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "sine=frequency=110:duration=2", "-c:a", "pcm_s16le",
                str(audio_dir / "background.wav"),
            ], check=True,
        )
    revision_id = str(uuid.uuid4())
    revision_dir = project / "artifacts" / "voice" / revision_id
    revision_dir.mkdir(parents=True)
    segment_path = revision_dir / "segment_00000.wav"
    with wave.open(str(segment_path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 8000)
    (revision_dir / "manifest.json").write_text(
        json.dumps(
            {
                "media_id": media_id,
                "voice_revision_id": revision_id,
                "segments": [
                    {
                        "start": 0.5,
                        "end": 1.5,
                        "audio_file": "segment_00000.wav",
                        "duration_seconds": 0.5,
                        "speaker_id": "speaker_001",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return media_id, revision_id


def test_mix_uses_original_track_with_ducking_and_warning(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, revision_id = _make_project(tmp_path)
    client = TestClient(app)

    response = client.post(
        f"/api/v1/media/{media_id}/voices/{revision_id}/mix",
        json={"background_mode": "auto", "ducking_strength": "strong"},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["background_source"] == "original_soundtrack"
    assert body["dialogue_segment_count"] == 1
    assert any("does not remove it" in warning for warning in body["warnings"])
    mix_path = Path(body["artifact_directory"]) / "mix.wav"
    assert mix_path.is_file()
    with wave.open(str(mix_path), "rb") as audio:
        assert (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) == (48000, 2, 2)
        assert audio.getnframes() / audio.getframerate() == pytest.approx(2.0, abs=0.1)

    preview = client.get(f"/api/v1/media/{media_id}/mixes/{body['mix_id']}/audio")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "audio/wav"
    assert len(preview.content) > 44
    details = client.get(f"/api/v1/media/{media_id}/mixes/{body['mix_id']}")
    assert details.status_code == 200
    assert details.json()["mix_id"] == body["mix_id"]


def test_auto_prefers_dialogue_separated_background_stem(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, revision_id = _make_project(tmp_path, background_stem=True)

    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/voices/{revision_id}/mix",
        json={"background_mode": "auto"},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["background_source"] == "background_stem"
    assert body["warnings"] == []


def test_explicit_missing_background_stem_is_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, revision_id = _make_project(tmp_path)

    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/voices/{revision_id}/mix",
        json={"background_mode": "background_stem"},
    )

    assert response.status_code == 404


def test_invalid_mix_controls_are_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, revision_id = _make_project(tmp_path)

    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/voices/{revision_id}/mix",
        json={"dialogue_gain_db": 90},
    )

    assert response.status_code == 422
