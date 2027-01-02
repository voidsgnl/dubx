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


def _project(root: Path) -> tuple[str, str]:
    media_id = str(uuid.uuid4())
    project = root / media_id
    source = project / "source" / "original.mp4"
    source.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
            "color=c=black:s=96x64:r=25:d=2", "-f", "lavfi", "-i",
            "sine=frequency=220:duration=2", "-shortest", "-c:v", "mpeg4",
            "-c:a", "aac", str(source),
        ],
        check=True,
    )
    revision_id = str(uuid.uuid4())
    folder = project / "artifacts" / "voice" / revision_id
    folder.mkdir(parents=True)
    with wave.open(str(folder / "segment_00000.wav"), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 8000)
    (folder / "manifest.json").write_text(
        json.dumps({
            "media_id": media_id,
            "voice_revision_id": revision_id,
            "segments": [{
                "start": 0.4, "end": 1.4,
                "audio_file": "segment_00000.wav",
                "duration_seconds": 0.5, "speaker_id": "speaker_001",
            }],
        }),
        encoding="utf-8",
    )
    return media_id, revision_id


def test_standard_dub_creates_mix_and_export(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, voice_id = _project(tmp_path)
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/dub",
        json={
            "voice_revision_id": voice_id,
            "audio_mix": {"background_mode": "original", "ducking_strength": "strong"},
            "preset": "ultrafast",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["mix"]["voice_revision_id"] == voice_id
    assert body["export"]["mix_id"] == body["mix"]["mix_id"]
    assert body["export"]["status"] == "completed"
    assert (Path(body["export"]["artifact_directory"]) / "dubbed.mp4").is_file()


def test_standard_dub_reports_mix_failure_stage(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, _ = _project(tmp_path)
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/dub",
        json={"voice_revision_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["stage"] == "mix"
