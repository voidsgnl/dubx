import json
import uuid
import wave
from pathlib import Path

import pytest

from core.voice import (
    DeliveryInstruction,
    SpeakerVoiceAssignment,
    VoiceGenerationRequest,
    VoiceSegmentTimingFitRequest,
)
from engines.voice import service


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
        "provider": "test",
        "segments": [
            {
                "source_segment_index": 0,
                "start": 0.0,
                "end": 1.0,
                "source_text": "Hello.",
                "translated_text": "Bonjour.",
                "speaker_id": "speaker_001",
            },
            {
                "source_segment_index": 1,
                "start": 1.0,
                "end": 2.0,
                "source_text": "Goodbye.",
                "translated_text": "Au revoir.",
                "speaker_id": "speaker_002",
            },
        ],
        "translation_id": translation_id,
        "parent_id": None,
        "created_at": "2026-12-31T00:00:00+00:00",
    }
    (directory / f"{translation_id}.json").write_text(json.dumps(payload), encoding="utf-8")
    return media_id, translation_id


class FakeVoiceProvider:
    name = "fake-piper"

    def synthesize(self, text, *, voice_id, output_path, speaking_rate=1.0):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\x00\x00" * 1600)
        return {
            "duration_seconds": 0.1,
            "sample_rate": 16000,
            "channels": 1,
            "sample_width_bytes": 2,
            "size_bytes": output_path.stat().st_size,
        }


@pytest.mark.asyncio
async def test_generates_one_audio_artifact_per_translation_segment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    for voice in ("fr_FR-siwis-medium", "fr_FR-upmc-medium"):
        (voice_root / f"{voice}.onnx").write_bytes(b"model")
        (voice_root / f"{voice}.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeVoiceProvider())
    media_id, translation_id = make_translation(tmp_path)

    request = VoiceGenerationRequest(
        assignments=[
            SpeakerVoiceAssignment(speaker_id="speaker_001", voice_id="fr_FR-siwis-medium"),
            SpeakerVoiceAssignment(speaker_id="speaker_002", voice_id="fr_FR-upmc-medium"),
        ]
    )
    result = await service.generate_translation_voices(media_id, translation_id, request)

    assert result["status"] == "voice_generated"
    assert len(result["segments"]) == 2
    assert result["segments"][0]["voice_id"] == "fr_FR-siwis-medium"
    assert result["segments"][1]["voice_id"] == "fr_FR-upmc-medium"
    for segment in result["segments"]:
        audio = Path(result["artifact_directory"]) / segment["audio_file"]
        assert audio.is_file()
        assert audio.stat().st_size > 44
    stored = service.get_voice_revision(media_id, result["voice_revision_id"])
    assert stored["source_translation_id"] == translation_id
    assert len(service.list_voice_revisions(media_id)) == 1


@pytest.mark.asyncio
async def test_requires_voice_for_every_speaker_or_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, translation_id = make_translation(tmp_path)
    request = VoiceGenerationRequest(
        assignments=[SpeakerVoiceAssignment(speaker_id="speaker_001", voice_id="voice-a")]
    )
    with pytest.raises(service.VoiceGenerationError, match="Unassigned speakers"):
        await service.generate_translation_voices(media_id, translation_id, request)


@pytest.mark.asyncio
async def test_missing_voice_id_is_reported_without_creating_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(tmp_path / "missing-voices"))
    media_id, translation_id = make_translation(tmp_path)
    request = VoiceGenerationRequest(default_voice_id="missing-voice")
    with pytest.raises(service.VoiceGenerationError, match="Piper voice requires"):
        await service.generate_translation_voices(media_id, translation_id, request)
    assert not (tmp_path / media_id / "artifacts" / "voice").exists()


@pytest.mark.asyncio
async def test_regenerating_one_segment_creates_child_and_preserves_other_audio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    for voice in ("voice-a", "voice-b"):
        (voice_root / f"{voice}.onnx").write_bytes(b"model")
        (voice_root / f"{voice}.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeVoiceProvider())
    media_id, translation_id = make_translation(tmp_path)

    original = await service.generate_translation_voices(
        media_id,
        translation_id,
        VoiceGenerationRequest(
            assignments=[
                SpeakerVoiceAssignment(speaker_id="speaker_001", voice_id="voice-a"),
                SpeakerVoiceAssignment(speaker_id="speaker_002", voice_id="voice-b"),
            ]
        ),
    )
    original_dir = Path(original["artifact_directory"])
    untouched_before = (original_dir / "segment_00001.wav").read_bytes()

    child = await service.regenerate_voice_segment(
        media_id,
        original["voice_revision_id"],
        0,
        service.VoiceSegmentRegenerationRequest(voice_id="voice-b"),
    )

    assert child["parent_voice_revision_id"] == original["voice_revision_id"]
    assert child["segments"][0]["voice_id"] == "voice-b"
    assert child["segments"][1]["voice_id"] == "voice-b"
    assert child["voice_assignments"]["speaker_001"] == "voice-a"
    assert child["segment_voice_overrides"]["0"] == "voice-b"
    child_dir = Path(child["artifact_directory"])
    assert (child_dir / "segment_00001.wav").read_bytes() == untouched_before
    assert (original_dir / "segment_00000.wav").is_file()
    assert (
        service.get_voice_revision(media_id, original["voice_revision_id"])["segments"][0][
            "voice_id"
        ]
        == "voice-a"
    )


@pytest.mark.asyncio
async def test_pronunciation_overrides_are_applied_and_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    (voice_root / "voice-a.onnx").write_bytes(b"model")
    (voice_root / "voice-a.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))
    media_id, translation_id = make_translation(tmp_path)

    class RecordingProvider(FakeVoiceProvider):
        def __init__(self):
            self.spoken_text = []
            self.speaking_rates = []

        def synthesize(self, text, *, voice_id, output_path, speaking_rate=1.0):
            self.spoken_text.append(text)
            self.speaking_rates.append(speaking_rate)
            return super().synthesize(
                text, voice_id=voice_id, output_path=output_path, speaking_rate=speaking_rate
            )

    provider = RecordingProvider()
    monkeypatch.setattr(service, "_get_provider", lambda: provider)
    result = await service.generate_translation_voices(
        media_id,
        translation_id,
        VoiceGenerationRequest(
            default_voice_id="voice-a",
            pronunciation_overrides={"Bonjour": "bon-ZHOOR"},
            segment_delivery_overrides={0: DeliveryInstruction(speaking_rate=1.15)},
        ),
    )

    assert provider.spoken_text == ["bon-ZHOOR.", "Au revoir."]
    assert provider.speaking_rates == [1.15, 1.0]
    assert result["pronunciation_overrides"] == {"Bonjour": "bon-ZHOOR"}
    assert result["segments"][0]["translated_text"] == "Bonjour."
    assert result["segments"][0]["synthesis_text"] == "bon-ZHOOR."


@pytest.mark.asyncio
async def test_timing_fit_creates_child_revision_and_preserves_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    (voice_root / "voice-a.onnx").write_bytes(b"model")
    (voice_root / "voice-a.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeVoiceProvider())
    media_id, translation_id = make_translation(tmp_path)
    parent = await service.generate_translation_voices(
        media_id, translation_id, VoiceGenerationRequest(default_voice_id="voice-a")
    )
    parent_dir = Path(parent["artifact_directory"])
    parent_manifest_path = parent_dir / "manifest.json"
    parent_manifest = json.loads(parent_manifest_path.read_text(encoding="utf-8"))
    parent_manifest["segments"][0]["duration_seconds"] = 1.2
    parent_manifest_path.write_text(json.dumps(parent_manifest), encoding="utf-8")
    with wave.open(str(parent_dir / "segment_00000.wav"), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 19200)
    untouched = (parent_dir / "segment_00001.wav").read_bytes()

    def fake_ffmpeg(command, **kwargs):
        output = Path(command[-1])
        with wave.open(str(output), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\x00\x00" * 16000)
        class Result:
            returncode = 0
            stderr = ""
        return Result()

    monkeypatch.setattr(service.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(service.subprocess, "run", fake_ffmpeg)
    child = service.fit_voice_segment_timing(
        media_id,
        parent["voice_revision_id"],
        0,
        VoiceSegmentTimingFitRequest(),
    )

    assert child["parent_voice_revision_id"] == parent["voice_revision_id"]
    assert child["segments"][0]["duration_seconds"] == 1.0
    assert child["segments"][0]["timing_adjustment"]["method"] == "ffmpeg_atempo"
    assert child["segments"][0]["timing_adjustment"]["tempo_factor"] == 1.2
    assert (Path(child["artifact_directory"]) / "segment_00001.wav").read_bytes() == untouched
    assert (parent_dir / "segment_00001.wav").read_bytes() == untouched
    assert service.get_voice_revision(media_id, parent["voice_revision_id"])["segments"][0]["duration_seconds"] == 1.2


def test_timing_fit_rejects_excessive_correction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, translation_id = make_translation(tmp_path)
    # A valid voice revision is required before the correction can be assessed.
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    (voice_root / "voice-a.onnx").write_bytes(b"model")
    (voice_root / "voice-a.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))
    monkeypatch.setattr(service, "_get_provider", lambda: FakeVoiceProvider())

    import asyncio

    parent = asyncio.run(
        service.generate_translation_voices(
            media_id, translation_id, VoiceGenerationRequest(default_voice_id="voice-a")
        )
    )
    manifest_path = Path(parent["artifact_directory"]) / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["segments"][0]["duration_seconds"] = 2.0
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(service.VoiceGenerationError, match="exceeds the configured tempo limit"):
        service.fit_voice_segment_timing(
            media_id, parent["voice_revision_id"], 0, VoiceSegmentTimingFitRequest()
        )


@pytest.mark.asyncio
async def test_hosted_voice_provider_uses_voice_ids_without_local_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    monkeypatch.setenv("DUBX_TTS_PROVIDER", "openai-compatible")
    media_id, translation_id = make_translation(tmp_path)

    class HostedFakeProvider(FakeVoiceProvider):
        name = "openai-compatible"

    monkeypatch.setattr(service, "_get_provider", lambda: HostedFakeProvider())
    result = await service.generate_translation_voices(
        media_id, translation_id, VoiceGenerationRequest(default_voice_id="coral")
    )

    assert result["provider"] == "openai-compatible"
    assert all(segment["voice_id"] == "coral" for segment in result["segments"])
    assert all(
        (Path(result["artifact_directory"]) / segment["audio_file"]).is_file()
        for segment in result["segments"]
    )
