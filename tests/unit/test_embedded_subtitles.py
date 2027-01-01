import pytest

from engines.subtitles import embedded


@pytest.mark.asyncio
async def test_list_embedded_subtitles_returns_stream_language_and_extractability(tmp_path, monkeypatch):
    async def fake_streams(source):
        return [
            {"stream_index": 2, "codec": "subrip", "language": "en", "title": "English", "extractable": True, "subtitle_format": "srt"},
            {"stream_index": 3, "codec": "hdmv_pgs_subtitle", "language": "fr", "title": None, "extractable": False, "subtitle_format": None},
        ]

    monkeypatch.setattr(embedded, "_find_source", lambda media_id: (tmp_path, tmp_path / "movie.mkv"))
    monkeypatch.setattr(embedded, "_subtitle_streams", fake_streams)
    result = await embedded.list_embedded_subtitles("media-id")
    assert result["count"] == 2
    assert result["streams"][0]["language"] == "en"
    assert result["streams"][0]["extractable"] is True
    assert result["streams"][1]["extractable"] is False


@pytest.mark.asyncio
async def test_extract_rejects_image_based_subtitle_stream(tmp_path, monkeypatch):
    async def fake_streams(source):
        return [{"stream_index": 4, "codec": "hdmv_pgs_subtitle", "language": "en", "title": None, "extractable": False, "subtitle_format": None}]

    monkeypatch.setattr(embedded, "_find_source", lambda media_id: (tmp_path, tmp_path / "movie.mkv"))
    monkeypatch.setattr(embedded, "_subtitle_streams", fake_streams)
    with pytest.raises(embedded.EmbeddedSubtitleError) as error:
        await embedded.extract_embedded_subtitle("media-id", 4)
    assert error.value.status_code == 415


@pytest.mark.asyncio
async def test_extract_rejects_unknown_stream_index(tmp_path, monkeypatch):
    async def fake_streams(source):
        return []

    monkeypatch.setattr(embedded, "_find_source", lambda media_id: (tmp_path, tmp_path / "movie.mkv"))
    monkeypatch.setattr(embedded, "_subtitle_streams", fake_streams)
    with pytest.raises(embedded.EmbeddedSubtitleError) as error:
        await embedded.extract_embedded_subtitle("media-id", 99)
    assert error.value.status_code == 404
