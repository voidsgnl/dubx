from pathlib import Path

import pytest

from engines.media import service


class FakeUpload:
    def __init__(self, filename: str, content: bytes) -> None:
        self.filename = filename
        self._content = content
        self.closed = False

    async def read(self, size: int = -1) -> bytes:
        chunk, self._content = self._content[:size], self._content[size:]
        return chunk

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_rejects_unsupported_extension() -> None:
    upload = FakeUpload("payload.exe", b"data")
    with pytest.raises(service.MediaImportError, match="Unsupported file type"):
        await service.import_media(upload)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_rejects_empty_upload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    upload = FakeUpload("movie.mp4", b"")
    with pytest.raises(service.MediaImportError, match="empty"):
        await service.import_media(upload)  # type: ignore[arg-type]
    assert upload.closed
    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_rejects_oversized_upload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    monkeypatch.setattr(service, "MAX_UPLOAD_BYTES", 4)
    upload = FakeUpload("movie.mp4", b"12345")
    with pytest.raises(service.MediaImportError, match="2 GiB limit"):
        await service.import_media(upload)  # type: ignore[arg-type]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_imports_and_returns_probe_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))

    async def fake_probe(path: Path) -> dict[str, object]:
        assert path.exists()
        return {
            "format": {"duration": "12.5", "format_name": "mov,mp4,m4a"},
            "streams": [{"codec_type": "video", "codec_name": "h264"}],
        }

    monkeypatch.setattr(service, "_probe_media", fake_probe)
    upload = FakeUpload("trailer.mp4", b"fake-video-bytes")
    result = await service.import_media(upload)  # type: ignore[arg-type]

    assert result["filename"] == "trailer.mp4"\n    assert result["project_id"]\n    from engines.projects.repository import get_media, get_project\n    from uuid import UUID\n    asset = get_media(UUID(result["media_id"]))\n    assert asset.filename == "trailer.mp4"\n    assert get_project(asset.project_id).name == "trailer"
    assert result["duration_seconds"] == 12.5
    assert result["status"] == "imported"
    assert Path(str(result["path"])).read_bytes() == b"fake-video-bytes"
    assert upload.closed
