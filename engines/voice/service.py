"""Voice generation service and immutable per-segment audio artifacts."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import uuid
import wave
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from core.voice import (
    VoiceGenerationRequest,
    VoiceSegmentRegenerationRequest,
    VoiceSegmentTimingFitRequest,
)
from engines.media.audio import AudioExtractionError, _find_source
from engines.translation.service import TranslationError, get_translation
from engines.voice.provider import OpenAICompatibleVoiceProvider, PiperVoiceProvider, VoiceProvider


class VoiceGenerationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@lru_cache(maxsize=1)
def _get_provider() -> VoiceProvider:
    selected = os.getenv("DUBX_TTS_PROVIDER", "piper").strip().lower()
    if selected == "piper":
        return PiperVoiceProvider()
    if selected in {"openai", "openai-compatible"}:
        return OpenAICompatibleVoiceProvider()
    raise VoiceGenerationError(
        f"Unknown text-to-speech provider '{selected}'.", 503
    )


def _provider_error_status(message: str) -> int:
    lowered = message.lower()
    if any(
        marker in lowered
        for marker in (
            "not installed", "not on path", "not configured", "unreachable",
            "authentication failed", "rate limit", "quota exceeded", "server error",
        )
    ):
        return 503
    if "timed out" in lowered:
        return 504
    return 422


def _validate_voice_id(voice_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", voice_id):
        raise VoiceGenerationError("Invalid voice identifier.", 400)
    return voice_id


def _delivery_for_segment(
    request: VoiceGenerationRequest, segment: dict[str, object], index: int
) -> dict[str, object]:
    """Resolve segment > speaker > default delivery precedence."""
    instruction = request.segment_delivery_overrides.get(index)
    if instruction is None and segment.get("speaker_id") is not None:
        instruction = request.speaker_delivery_overrides.get(str(segment["speaker_id"]))
    if instruction is None:
        instruction = request.default_delivery
    return instruction.model_dump()


def _apply_pronunciation(text: str, overrides: dict[str, str]) -> str:
    """Apply literal pronunciation substitutions, longest phrase first."""
    if not overrides:
        return text
    pronunciations = {source.casefold(): value for source, value in overrides.items()}
    alternatives = sorted(overrides, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(item) for item in alternatives), re.IGNORECASE)
    return pattern.sub(lambda match: pronunciations[match.group(0).casefold()], text)


def _voice_dir(media_id: str) -> Path:
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise VoiceGenerationError(str(exc), exc.status_code) from exc
    directory = project_dir / "artifacts" / "voice"
    if not directory.resolve().is_relative_to(project_dir.resolve()):
        raise VoiceGenerationError("Invalid voice artifact path.", 400)
    return directory


async def generate_translation_voices(
    media_id: str, translation_id: str, request: VoiceGenerationRequest,
    progress_callback: Callable[[int, int], None] | None = None,
) -> dict[str, object]:
    try:
        translation = get_translation(media_id, translation_id)
    except TranslationError as exc:
        raise VoiceGenerationError(str(exc), exc.status_code) from exc

    if not translation["segments"]:
        raise VoiceGenerationError("The selected translation contains no dialogue segments.", 422)

    assignments = {item.speaker_id: item.voice_id for item in request.assignments}
    if len(assignments) != len(request.assignments):
        raise VoiceGenerationError("Each speaker can have only one voice assignment.", 422)

    required_speakers = {
        segment["speaker_id"]
        for segment in translation["segments"]
        if segment["speaker_id"] is not None
    }
    unknown = sorted(assignments.keys() - required_speakers)
    if unknown:
        raise VoiceGenerationError(
            f"Voice assignments reference unknown speakers: {', '.join(unknown)}", 422
        )
    unknown_delivery_speakers = sorted(request.speaker_delivery_overrides.keys() - required_speakers)
    if unknown_delivery_speakers:
        raise VoiceGenerationError(
            "Delivery instructions reference unknown speakers: "
            + ", ".join(unknown_delivery_speakers),
            422,
        )
    if any(index >= len(translation["segments"]) for index in request.segment_delivery_overrides):
        raise VoiceGenerationError("Delivery instructions reference an unknown segment.", 422)

    missing = sorted(required_speakers - assignments.keys())
    if missing and request.default_voice_id is None:
        raise VoiceGenerationError(
            "Assign a voice to every speaker or provide a default_voice_id. "
            f"Unassigned speakers: {', '.join(missing)}",
            422,
        )

    voice_ids = set(assignments.values())
    if request.default_voice_id:
        voice_ids.add(request.default_voice_id)
    for voice_id in voice_ids:
        _validate_voice_id(voice_id)

    segment_voices: list[str] = []
    for index, segment in enumerate(translation["segments"]):
        speaker_id = segment["speaker_id"]
        voice_id = assignments.get(speaker_id, request.default_voice_id)
        if voice_id is None:
            raise VoiceGenerationError(
                f"Segment {index} has no speaker assignment. Set a speaker or default voice.",
                422,
            )
        segment_voices.append(voice_id)

    provider = _get_provider()
    if isinstance(provider, PiperVoiceProvider):
        try:
            for voice_id in voice_ids:
                provider.validate_voice(voice_id)
        except RuntimeError as exc:
            raise VoiceGenerationError(str(exc), 404) from exc

    directory = _voice_dir(media_id)
    directory.mkdir(parents=True, exist_ok=True)
    revision_id = str(uuid.uuid4())
    temporary = directory / f".{revision_id}.partial"
    destination = directory / revision_id
    temporary.mkdir()
    output_segments = []

    try:
        for index, (segment, voice_id) in enumerate(
            zip(translation["segments"], segment_voices, strict=True)
        ):
            filename = f"segment_{index:05d}.wav"
            output_path = temporary / filename
            delivery_instruction = _delivery_for_segment(request, segment, index)
            try:
                audio_metadata = await asyncio.to_thread(
                    provider.synthesize,
                    _apply_pronunciation(
                        segment["translated_text"], request.pronunciation_overrides
                    ),
                    voice_id=voice_id,
                    output_path=output_path,
                    speaking_rate=float(delivery_instruction["speaking_rate"]),
                )
            except RuntimeError as exc:
                message = str(exc)
                status = _provider_error_status(message)
                raise VoiceGenerationError(
                    f"Voice generation failed for segment {index}: {message}", status
                ) from exc
            except Exception as exc:
                raise VoiceGenerationError(
                    f"Voice generation failed for segment {index}: {exc}", 422
                ) from exc

            if progress_callback is not None:
                progress_callback(index + 1, len(translation["segments"]))

            output_segments.append(
                {
                    "source_segment_index": segment["source_segment_index"],
                    "start": segment["start"],
                    "end": segment["end"],
                    "source_text": segment["source_text"],
                    "translated_text": segment["translated_text"],
                    "synthesis_text": _apply_pronunciation(
                        segment["translated_text"], request.pronunciation_overrides
                    ),
                    "speaker_id": segment["speaker_id"],
                    "voice_id": voice_id,
                    "delivery_instruction": delivery_instruction,
                    "delivery_application": "speaking_rate_applied_emotion_delivery_metadata_only",
                    "audio_file": filename,
                    **audio_metadata,
                }
            )

        manifest = {
            "voice_revision_id": revision_id,
            "media_id": media_id,
            "source_translation_id": translation_id,
            "provider": provider.name,
            "target_language": translation["target_language"],
            "voice_assignments": assignments,
            "segment_voice_overrides": {},
            "pronunciation_overrides": request.pronunciation_overrides,
            "default_voice_id": request.default_voice_id,
            "default_delivery": request.default_delivery.model_dump(),
            "speaker_delivery_overrides": {
                key: value.model_dump() for key, value in request.speaker_delivery_overrides.items()
            },
            "segment_delivery_overrides": {
                str(key): value.model_dump()
                for key, value in request.segment_delivery_overrides.items()
            },
            "segments": output_segments,
            "created_at": datetime.now(UTC).isoformat(),
        }
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise

    return {
        **manifest,
        "artifact_directory": str(destination),
        "status": "voice_generated",
    }


def list_available_voices() -> list[dict[str, str]]:
    """List configured Piper voices without exposing model filesystem paths."""
    provider = _get_provider()
    if provider.name == "openai-compatible":
        configured = os.getenv(
            "DUBX_TTS_VOICES",
            "alloy,ash,coral,echo,fable,onyx,nova,sage,shimmer",
        )
        return [
            {"voice_id": item.strip()}
            for item in configured.split(",")
            if re.fullmatch(r"[A-Za-z0-9_.-]+", item.strip())
        ]
    root = Path(
        os.getenv("DUBX_PIPER_VOICES", "models/voices/piper")
    ).expanduser().resolve()
    if not root.is_dir():
        return []
    voices = []
    for model in sorted(root.glob("*.onnx")):
        resolved_model = model.resolve()
        config = Path(f"{model}.json").resolve()
        if (
            resolved_model.is_relative_to(root)
            and config.is_relative_to(root)
            and resolved_model.is_file()
            and config.is_file()
        ):
            voices.append({"voice_id": model.stem})
    return voices


def get_voice_revision(media_id: str, revision_id: str) -> dict[str, object]:
    try:
        canonical = str(uuid.UUID(revision_id))
    except ValueError as exc:
        raise VoiceGenerationError("Invalid voice revision identifier.", 400) from exc
    if canonical != revision_id:
        raise VoiceGenerationError("Invalid voice revision identifier.", 400)
    directory = _voice_dir(media_id)
    manifest_path = directory / canonical / "manifest.json"
    if not manifest_path.is_file() or not manifest_path.resolve().is_relative_to(
        directory.resolve()
    ):
        raise VoiceGenerationError("Voice revision not found.", 404)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise VoiceGenerationError("Stored voice revision is unreadable.", 500) from exc
    if not isinstance(manifest, dict) or manifest.get("media_id") != media_id:
        raise VoiceGenerationError("Stored voice revision metadata is invalid.", 500)
    return {**manifest, "artifact_directory": str(manifest_path.parent)}


async def regenerate_voice_segment(
    media_id: str,
    revision_id: str,
    segment_index: int,
    request: VoiceSegmentRegenerationRequest,
) -> dict[str, object]:
    """Regenerate one segment as a child revision, retaining all other audio files."""
    if segment_index < 0:
        raise VoiceGenerationError("Segment index must be zero or greater.", 422)
    parent = get_voice_revision(media_id, revision_id)
    segments = parent["segments"]
    if segment_index >= len(segments):
        raise VoiceGenerationError("Voice segment index is out of range.", 404)

    segment = segments[segment_index]
    voice_id = request.voice_id or segment["voice_id"]
    _validate_voice_id(voice_id)
    pronunciation_overrides = (
        request.pronunciation_overrides
        if request.pronunciation_overrides is not None
        else parent.get("pronunciation_overrides", {})
    )
    synthesis_text = _apply_pronunciation(segment["translated_text"], pronunciation_overrides)
    directory = _voice_dir(media_id)
    source_directory = Path(parent["artifact_directory"]).resolve()
    if not source_directory.is_relative_to(directory.resolve()):
        raise VoiceGenerationError("Invalid voice revision path.", 400)

    filename = f"segment_{segment_index:05d}.wav"
    if segment.get("audio_file") != filename:
        raise VoiceGenerationError("Stored voice segment metadata is invalid.", 500)

    revision_id_new = str(uuid.uuid4())
    temporary = directory / f".{revision_id_new}.partial"
    destination = directory / revision_id_new
    directory.mkdir(parents=True, exist_ok=True)
    provider = _get_provider()

    try:
        shutil.copytree(source_directory, temporary)
        output_path = temporary / filename
        delivery_instruction = (
            request.delivery.model_dump()
            if request.delivery is not None
            else dict(segment.get("delivery_instruction", {}))
        )
        audio_metadata = await asyncio.to_thread(
            provider.synthesize,
            synthesis_text,
            voice_id=voice_id,
            output_path=output_path,
            speaking_rate=float(delivery_instruction.get("speaking_rate", 1.0)),
        )
        updated_segments = [dict(item) for item in segments]
        updated_segments[segment_index] = {
            **updated_segments[segment_index],
            "voice_id": voice_id,
            "delivery_instruction": delivery_instruction,
            "delivery_application": "speaking_rate_applied_emotion_delivery_metadata_only",
            "synthesis_text": synthesis_text,
            **audio_metadata,
        }
        segment_overrides = dict(parent.get("segment_voice_overrides", {}))
        segment_overrides[str(segment_index)] = voice_id
        manifest = {key: value for key, value in parent.items() if key != "artifact_directory"}
        manifest.update(
            {
                "voice_revision_id": revision_id_new,
                "parent_voice_revision_id": revision_id,
                "segment_voice_overrides": segment_overrides,
                "pronunciation_overrides": pronunciation_overrides,
                "segments": updated_segments,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(destination)
    except RuntimeError as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        message = str(exc)
        status = _provider_error_status(message)
        raise VoiceGenerationError(
            f"Voice regeneration failed for segment {segment_index}: {message}", status
        ) from exc
    except Exception as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        raise VoiceGenerationError(
            f"Voice regeneration failed for segment {segment_index}: {exc}", 422
        ) from exc
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise

    return {
        **manifest,
        "artifact_directory": str(destination),
        "status": "voice_segment_regenerated",
    }


def list_voice_revisions(media_id: str) -> list[dict[str, object]]:
    directory = _voice_dir(media_id)
    if not directory.exists():
        return []
    revisions = []
    for manifest in directory.glob("*/manifest.json"):
        item = get_voice_revision(media_id, manifest.parent.name)
        revisions.append(
            {
                "voice_revision_id": item["voice_revision_id"],
                "source_translation_id": item["source_translation_id"],
                "target_language": item["target_language"],
                "segment_count": len(item["segments"]),
                "created_at": item["created_at"],
            }
        )
    return sorted(revisions, key=lambda item: item["created_at"])


def analyze_voice_timing(
    media_id: str, revision_id: str, tolerance_ratio: float = 0.10
) -> dict[str, object]:
    """Compare generated WAV durations with their original dialogue windows."""
    if not 0.0 <= tolerance_ratio <= 0.5:
        raise VoiceGenerationError("Timing tolerance must be between 0 and 0.5.", 422)
    revision = get_voice_revision(media_id, revision_id)
    results = []
    for index, segment in enumerate(revision["segments"]):
        target = float(segment["end"]) - float(segment["start"])
        generated = float(segment["duration_seconds"])
        if target <= 0 or generated <= 0:
            raise VoiceGenerationError(
                f"Segment {index} has invalid source or generated duration.", 500
            )
        delta = generated - target
        ratio = generated / target
        if abs(ratio - 1.0) <= tolerance_ratio:
            fit = "fits"
        elif ratio < 1.0:
            fit = "too_short"
        else:
            fit = "too_long"
        results.append(
            {
                "segment_index": index,
                "speaker_id": segment.get("speaker_id"),
                "target_duration_seconds": round(target, 4),
                "generated_duration_seconds": round(generated, 4),
                "difference_seconds": round(delta, 4),
                "duration_ratio": round(ratio, 4),
                "fit": fit,
                "tolerance_ratio": tolerance_ratio,
            }
        )
    return {
        "media_id": media_id,
        "voice_revision_id": revision_id,
        "segment_count": len(results),
        "within_tolerance_count": sum(item["fit"] == "fits" for item in results),
        "segments": results,
    }



def fit_voice_segment_timing(
    media_id: str,
    revision_id: str,
    segment_index: int,
    request: VoiceSegmentTimingFitRequest,
) -> dict[str, object]:
    """Create an immutable child revision with one WAV fitted using FFmpeg atempo."""
    if segment_index < 0:
        raise VoiceGenerationError("Segment index must be zero or greater.", 422)
    parent = get_voice_revision(media_id, revision_id)
    segments = parent["segments"]
    if segment_index >= len(segments):
        raise VoiceGenerationError("Voice segment index is out of range.", 404)

    segment = segments[segment_index]
    target_duration = float(segment["end"]) - float(segment["start"])
    generated_duration = float(segment["duration_seconds"])
    if target_duration <= 0 or generated_duration <= 0:
        raise VoiceGenerationError("Segment has invalid source or generated duration.", 500)
    duration_ratio = generated_duration / target_duration
    if abs(duration_ratio - 1.0) <= request.tolerance_ratio:
        raise VoiceGenerationError("Segment is already within the requested timing tolerance.", 409)

    # atempo > 1 speeds up playback; < 1 slows it down.
    tempo_factor = duration_ratio
    if not (1.0 / request.max_tempo_factor <= tempo_factor <= request.max_tempo_factor):
        raise VoiceGenerationError(
            "Required timing correction exceeds the configured tempo limit. "
            "Regenerate the dialogue with a different speaking rate or edit its translation.",
            422,
        )
    executable = shutil.which(os.getenv("DUBX_FFMPEG_EXECUTABLE", "ffmpeg"))
    if executable is None:
        raise VoiceGenerationError("FFmpeg is not installed or not on PATH.", 503)

    directory = _voice_dir(media_id)
    source_directory = Path(parent["artifact_directory"]).resolve()
    if not source_directory.is_relative_to(directory.resolve()):
        raise VoiceGenerationError("Invalid voice revision path.", 400)
    filename = f"segment_{segment_index:05d}.wav"
    if segment.get("audio_file") != filename:
        raise VoiceGenerationError("Stored voice segment metadata is invalid.", 500)
    source_audio = (source_directory / filename).resolve()
    if not source_audio.is_relative_to(source_directory) or not source_audio.is_file():
        raise VoiceGenerationError("Generated voice audio was not found.", 404)

    new_revision_id = str(uuid.uuid4())
    temporary = directory / f".{new_revision_id}.partial"
    destination = directory / new_revision_id
    try:
        shutil.copytree(source_directory, temporary)
        output_audio = temporary / filename
        result = subprocess.run(
            [
                executable, "-y", "-i", str(source_audio), "-vn",
                "-af", f"atempo={tempo_factor:.6f}",
                "-c:a", "pcm_s16le", str(output_audio),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip().splitlines()
            raise VoiceGenerationError(
                f"FFmpeg timing correction failed: {detail[-1] if detail else 'unknown error'}",
                422,
            )
        try:
            with wave.open(str(output_audio), "rb") as audio:
                frames = audio.getnframes()
                sample_rate = audio.getframerate()
                channels = audio.getnchannels()
                sample_width = audio.getsampwidth()
        except (OSError, wave.Error) as exc:
            raise VoiceGenerationError("FFmpeg did not produce a valid WAV file.", 422) from exc
        if frames <= 0 or sample_rate <= 0:
            raise VoiceGenerationError("FFmpeg produced an empty WAV file.", 422)
        actual_duration = frames / sample_rate
        if abs((actual_duration / target_duration) - 1.0) > request.tolerance_ratio:
            raise VoiceGenerationError(
                "FFmpeg output did not reach the requested timing tolerance.", 422
            )
        updated_segments = [dict(item) for item in segments]
        updated_segments[segment_index].update(
            {
                "duration_seconds": actual_duration,
                "sample_rate": sample_rate,
                "channels": channels,
                "sample_width_bytes": sample_width,
                "size_bytes": output_audio.stat().st_size,
                "timing_adjustment": {
                    "method": "ffmpeg_atempo",
                    "tempo_factor": round(tempo_factor, 6),
                    "original_duration_seconds": generated_duration,
                    "target_duration_seconds": target_duration,
                    "actual_duration_seconds": actual_duration,
                },
            }
        )
        manifest = {key: value for key, value in parent.items() if key != "artifact_directory"}
        manifest.update(
            {
                "voice_revision_id": new_revision_id,
                "parent_voice_revision_id": revision_id,
                "segments": updated_segments,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(destination)
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        raise VoiceGenerationError("FFmpeg timing correction timed out.", 504) from exc
    except VoiceGenerationError:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        raise VoiceGenerationError(f"Could not fit voice segment timing: {exc}", 422) from exc

    return {
        **manifest,
        "artifact_directory": str(destination),
        "status": "voice_segment_timing_adjusted",
    }


def get_voice_segment_audio(media_id: str, revision_id: str, segment_index: int) -> Path:
    """Resolve one generated WAV after validating its revision and segment metadata."""
    revision = get_voice_revision(media_id, revision_id)
    segments = revision["segments"]
    if segment_index < 0 or segment_index >= len(segments):
        raise VoiceGenerationError("Voice segment index is out of range.", 404)
    expected_filename = f"segment_{segment_index:05d}.wav"
    if segments[segment_index].get("audio_file") != expected_filename:
        raise VoiceGenerationError("Stored voice segment metadata is invalid.", 500)
    directory = Path(revision["artifact_directory"]).resolve()
    audio_path = (directory / expected_filename).resolve()
    if not audio_path.is_relative_to(directory) or not audio_path.is_file():
        raise VoiceGenerationError("Generated voice audio was not found.", 404)
    return audio_path
