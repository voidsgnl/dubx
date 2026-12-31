import shutil
import subprocess
import uuid
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from engines.media import audio

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg is required"
)


@pytest.fixture(autouse=True)
def media_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    return tmp_path


def make_asset(root: Path, *, with_audio: bool = True, audio_delay: float = 0) -> str:
    media_id = str(uuid.uuid4())
    source = root / media_id / "source" / "original.mkv"
    source.parent.mkdir(parents=True)
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=2"]
    if with_audio:
        command += ["-itsoffset", str(audio_delay), "-f", "lavfi", "-i", "sine=duration=1"]
        command += ["-c:a", "pcm_s16le"]
    subprocess.run([*command, "-c:v", "mpeg4", str(source)], check=True)
    return media_id


def extract(media_id: str):
    return TestClient(app).post(f"/api/v1/media/{media_id}/audio")


def test_extracts_standard_wav_and_is_repeatable(media_root: Path) -> None:
    media_id = make_asset(media_root)
    source = media_root / media_id / "source" / "original.mkv"
    original = source.read_bytes()

    for _ in range(2):
        response = extract(media_id)
        assert response.status_code == 201
        body = response.json()
        assert (body["sample_rate"], body["channels"], body["codec"]) == (16000, 1, "pcm_s16le")
        assert body["duration_seconds"] == pytest.approx(1, abs=0.1)
        with wave.open(body["path"]) as wav:
            assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
        assert body["size_bytes"] == Path(body["path"]).stat().st_size

    assert source.read_bytes() == original
    assert [p.name for p in Path(body["path"]).parent.iterdir()] == ["speech.wav"]


def test_delayed_audio_stays_aligned_with_video(media_root: Path) -> None:
    response = extract(make_asset(media_root, audio_delay=0.5))

    assert response.status_code == 201
    assert response.json()["duration_seconds"] == pytest.approx(1.5, abs=0.1)


def test_video_without_audio(media_root: Path) -> None:
    response = extract(make_asset(media_root, with_audio=False))

    assert response.status_code == 422
    assert "no audio stream" in response.json()["detail"]


@pytest.mark.parametrize(("media_id", "expected"), [("not-a-uuid", 400), (str(uuid.uuid4()), 404)])
def test_bad_identifier(media_id: str, expected: int) -> None:
    assert extract(media_id).status_code == expected


def test_rejects_source_symlinked_outside_root(
    media_root: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside") / "secret.mp4"
    outside.write_bytes(b"x")
    media_id = str(uuid.uuid4())
    source = media_root / media_id / "source" / "original.mp4"
    source.parent.mkdir(parents=True)
    source.symlink_to(outside)

    assert extract(media_id).status_code == 404


def test_missing_ffmpeg(media_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    media_id = make_asset(media_root)
    real_which = shutil.which
    monkeypatch.setattr(
        audio.shutil, "which", lambda name: None if name == "ffmpeg" else real_which(name)
    )

    assert extract(media_id).status_code == 503


@pytest.mark.parametrize(("timeout", "expected"), [(0, 504), (None, 422)])
def test_failure_keeps_previous_artifact(
    media_root: Path, monkeypatch: pytest.MonkeyPatch, timeout: int | None, expected: int
) -> None:
    media_id = make_asset(media_root)
    artifact = Path(extract(media_id).json()["path"])
    previous = artifact.read_bytes()
    if timeout is None:
        monkeypatch.setattr(audio, "CODEC", "no_such_codec")
    else:
        monkeypatch.setattr(audio, "FFMPEG_TIMEOUT_SECONDS", timeout)

    response = extract(media_id)

    assert response.status_code == expected
    assert str(media_root) not in response.json()["detail"]
    assert artifact.read_bytes() == previous
    assert [p.name for p in artifact.parent.iterdir()] == ["speech.wav"]
