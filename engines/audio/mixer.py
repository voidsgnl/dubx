"""Mix generated dialogue over a project's original or dialogue-separated soundtrack."""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.audio import AudioMixRequest
from engines.media.audio import AudioExtractionError, _find_source
from engines.media.service import MediaImportError, _probe_media
from engines.voice.service import VoiceGenerationError, get_voice_revision

FFMPEG_TIMEOUT_SECONDS = 30 * 60
SAMPLE_RATE = 48000
DUCKING_RATIOS = {"off": None, "light": 4, "medium": 8, "strong": 12}


class AudioMixError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _mix_root(project_dir: Path) -> Path:
    root = (project_dir / "artifacts" / "mixes").resolve()
    if not root.is_relative_to(project_dir.resolve()):
        raise AudioMixError("Invalid audio mix artifact path.", 400)
    return root


async def _probe(path: Path) -> dict[str, Any]:
    try:
        return await _probe_media(path)
    except MediaImportError as exc:
        raise AudioMixError(str(exc), exc.status_code) from exc


def _parse_loudness(stderr: str) -> dict[str, object] | None:
    matches = re.findall(r'\{\s*"input_i".*?\}', stderr, flags=re.DOTALL)
    if not matches:
        return None
    try:
        report = json.loads(matches[-1])
    except json.JSONDecodeError:
        return None
    fields = (
        "input_i", "input_tp", "input_lra", "input_thresh",
        "output_i", "output_tp", "output_lra", "output_thresh",
        "normalization_type", "target_offset",
    )
    return {key: report[key] for key in fields if key in report}


async def _run_ffmpeg(arguments: list[str]) -> str:
    executable_name = os.getenv("DUBX_FFMPEG_EXECUTABLE", "ffmpeg")
    executable = shutil.which(executable_name)
    if executable is None:
        raise AudioMixError("FFmpeg is not installed or not on PATH.", 503)
    try:
        process = await asyncio.create_subprocess_exec(
            executable, *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        raise AudioMixError(f"Could not start FFmpeg: {exc}", 503) from exc
    try:
        _, stderr = await asyncio.wait_for(
            process.communicate(), timeout=FFMPEG_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        raise AudioMixError("Audio mixing timed out.", 504) from exc
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    detail = stderr.decode("utf-8", errors="replace")
    if process.returncode != 0:
        lines = detail.strip().splitlines()
        message = lines[-1] if lines else "unknown FFmpeg error"
        raise AudioMixError(f"FFmpeg could not mix the dubbed audio: {message}")
    return detail


def _voice_inputs(
    revision: dict[str, object], project_dir: Path, media_duration: float
) -> list[tuple[Path, float]]:
    revision_dir = Path(str(revision["artifact_directory"])).resolve()
    voice_root = (project_dir / "artifacts" / "voice").resolve()
    if not revision_dir.is_relative_to(voice_root):
        raise AudioMixError("Invalid voice revision artifact path.", 400)
    segments = revision.get("segments")
    if not isinstance(segments, list) or not segments:
        raise AudioMixError("The selected voice revision contains no dialogue segments.", 422)
    result: list[tuple[Path, float]] = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise AudioMixError("Stored voice segment metadata is invalid.", 500)
        expected = f"segment_{index:05d}.wav"
        if segment.get("audio_file") != expected:
            raise AudioMixError("Stored voice segment filename is invalid.", 500)
        try:
            start = float(segment["start"])
            end = float(segment["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise AudioMixError("Stored voice segment timing is invalid.", 500) from exc
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise AudioMixError("Stored voice segment timing is invalid.", 500)
        if start >= media_duration or end > media_duration + 0.25:
            raise AudioMixError(
                f"Voice segment {index} falls outside the source video's duration.", 422
            )
        audio_path = (revision_dir / expected).resolve()
        if not audio_path.is_relative_to(revision_dir) or not audio_path.is_file():
            raise AudioMixError(f"Generated dialogue audio for segment {index} is missing.", 404)
        result.append((audio_path, start))
    return result


async def create_audio_mix(
    media_id: str, revision_id: str, request: AudioMixRequest
) -> dict[str, object]:
    try:
        project_dir, source_path = _find_source(media_id)
    except AudioExtractionError as exc:
        raise AudioMixError(str(exc), exc.status_code) from exc
    try:
        voice_revision = get_voice_revision(media_id, revision_id)
    except VoiceGenerationError as exc:
        raise AudioMixError(str(exc), exc.status_code) from exc

    source_metadata = await _probe(source_path)
    source_streams = source_metadata.get("streams", [])
    source_audio_streams = [item for item in source_streams if item.get("codec_type") == "audio"]
    try:
        media_duration = float(source_metadata.get("format", {}).get("duration", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise AudioMixError("Source video duration is invalid.", 422) from exc
    if not math.isfinite(media_duration) or media_duration <= 0:
        raise AudioMixError("Source video has no valid duration.", 422)

    audio_artifacts = (project_dir / "artifacts" / "audio").resolve()
    if not audio_artifacts.is_relative_to(project_dir.resolve()):
        raise AudioMixError("Invalid audio artifact directory.", 400)
    background_path = audio_artifacts / "background.wav"
    background_exists = background_path.is_file()
    if background_exists and not background_path.resolve().is_relative_to(audio_artifacts):
        raise AudioMixError("Background stem path is invalid.", 400)
    if request.background_mode == "background_stem":
        if not background_exists:
            raise AudioMixError(
                "No dialogue-separated background stem was found. Place it at "
                "artifacts/audio/background.wav or choose background_mode='original'.",
                404,
            )
        selected_background = background_path.resolve()
        background_source = "background_stem"
    elif request.background_mode == "original":
        if not source_audio_streams:
            raise AudioMixError("The source video has no audio stream.", 422)
        selected_background = source_path
        background_source = "original_soundtrack"
    elif background_exists:
        selected_background = background_path.resolve()
        background_source = "background_stem"
    else:
        if not source_audio_streams:
            raise AudioMixError("The source video has no audio stream.", 422)
        selected_background = source_path
        background_source = "original_soundtrack"

    if background_source == "background_stem":
        stem_metadata = await _probe(selected_background)
        if not any(item.get("codec_type") == "audio" for item in stem_metadata.get("streams", [])):
            raise AudioMixError("The background stem contains no audio stream.", 422)
        try:
            stem_duration = float(stem_metadata.get("format", {}).get("duration", 0) or 0)
        except (TypeError, ValueError) as exc:
            raise AudioMixError("Background stem duration is invalid.", 422) from exc
        if not math.isfinite(stem_duration) or abs(stem_duration - media_duration) > 1.0:
            raise AudioMixError("Background stem duration must match the source video within one second.", 422)

    voice_inputs = _voice_inputs(voice_revision, project_dir, media_duration)
    for index, (path, _) in enumerate(voice_inputs):
        metadata = await _probe(path)
        streams = [item for item in metadata.get("streams", []) if item.get("codec_type") == "audio"]
        if len(streams) != 1:
            raise AudioMixError(f"Dialogue segment {index} must contain exactly one audio stream.", 422)

    revision_id_new = str(uuid.uuid4())
    mix_root = _mix_root(project_dir)
    mix_root.mkdir(parents=True, exist_ok=True)
    temporary = mix_root / f".{revision_id_new}.partial"
    destination = mix_root / revision_id_new
    temporary.mkdir()
    temporary_audio = temporary / "mix.wav"

    args = ["-hide_banner", "-nostdin", "-y", "-v", "info", "-i", str(selected_background)]
    for path, _ in voice_inputs:
        args.extend(["-i", str(path)])

    background_gain = request.background_gain_db
    dialogue_gain = request.dialogue_gain_db
    filter_parts = [
        (
            f"[0:a:0]aresample={SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={background_gain}dB,apad,atrim=duration={media_duration:.6f}[bed]"
        )
    ]
    dialogue_labels = []
    for index, (_, start) in enumerate(voice_inputs, start=1):
        delay_ms = round(start * 1000)
        label = f"voice{index}"
        filter_parts.append(
            f"[{index}:a:0]aresample={SAMPLE_RATE},"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume={dialogue_gain}dB[{label}]"
        )
        dialogue_labels.append(f"[{label}]")
    filter_parts.append(
        "".join(dialogue_labels)
        + f"amix=inputs={len(dialogue_labels)}:duration=longest:normalize=0:dropout_transition=0[dialogue]"
    )
    ratio = DUCKING_RATIOS[request.ducking_strength]
    if ratio is None:
        filter_parts.append("[bed]anull[ducked]")
        dialogue_output = "[dialogue]"
    else:
        filter_parts.append("[dialogue]asplit=2[dialogue_sc][dialogue_mix]")
        filter_parts.append(
            f"[dialogue_sc]apad,atrim=duration={media_duration:.6f}[dialogue_sc_full]"
        )
        filter_parts.append(
            f"[bed][dialogue_sc_full]sidechaincompress=threshold=0.03:ratio={ratio}:"
            "attack=20:release=450:makeup=1[ducked]"
        )
        dialogue_output = "[dialogue_mix]"
    filter_parts.append(
        f"[ducked]{dialogue_output}amix=inputs=2:duration=first:normalize=0,"
        f"alimiter=limit=0.95,loudnorm=I={request.target_loudness_lufs}:"
        f"TP={request.true_peak_db}:LRA=11:print_format=json[out]"
    )
    args.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[out]", "-t", f"{media_duration:.6f}",
        "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
        "-f", "wav", str(temporary_audio),
    ])

    try:
        stderr = await _run_ffmpeg(args)
        output_metadata = await _probe(temporary_audio)
        output_streams = [
            item for item in output_metadata.get("streams", [])
            if item.get("codec_type") == "audio"
        ]
        if len(output_streams) != 1:
            raise AudioMixError("Mixed output must contain exactly one audio stream.", 500)
        output_duration = float(output_metadata.get("format", {}).get("duration", 0) or 0)
        if abs(output_duration - media_duration) > 0.15:
            raise AudioMixError("Mixed audio duration does not match the source video.", 500)
        if output_streams[0].get("codec_name") != "pcm_s16le":
            raise AudioMixError("Mixed output is not uncompressed PCM audio.", 500)
        warnings = []
        if background_source == "original_soundtrack":
            warnings.append(
                "The original soundtrack may still contain source dialogue. Ducking reduces "
                "it beneath the new voices but does not remove it; use a dialogue-separated "
                "background stem for a cleaner dub."
            )
        manifest = {
            "mix_id": revision_id_new,
            "media_id": media_id,
            "voice_revision_id": revision_id,
            "background_source": background_source,
            "background_file": (
                "artifacts/audio/background.wav" if background_source == "background_stem"
                else "source/original"
            ),
            "dialogue_segment_count": len(voice_inputs),
            "duration_seconds": output_duration,
            "sample_rate": SAMPLE_RATE,
            "channels": 2,
            "codec": "pcm_s16le",
            "controls": request.model_dump(mode="json"),
            "loudness": _parse_loudness(stderr),
            "warnings": warnings,
            "audio_file": "mix.wav",
            "created_at": datetime.now(UTC).isoformat(),
        }
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise

    return {**manifest, "artifact_directory": str(destination), "status": "audio_mixed"}


def get_audio_mix(media_id: str, mix_id: str) -> dict[str, object]:
    try:
        canonical = str(uuid.UUID(mix_id))
    except ValueError as exc:
        raise AudioMixError("Invalid audio mix identifier.", 400) from exc
    if canonical != mix_id:
        raise AudioMixError("Invalid audio mix identifier.", 400)
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise AudioMixError(str(exc), exc.status_code) from exc
    root = _mix_root(project_dir)
    manifest_path = (root / canonical / "manifest.json").resolve()
    if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
        raise AudioMixError("Audio mix not found.", 404)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AudioMixError("Stored audio mix manifest is unreadable.", 500) from exc
    if not isinstance(manifest, dict) or manifest.get("media_id") != media_id or manifest.get("mix_id") != mix_id:
        raise AudioMixError("Stored audio mix metadata is invalid.", 500)
    return {**manifest, "artifact_directory": str(manifest_path.parent)}


def get_audio_mix_file(media_id: str, mix_id: str) -> Path:
    mix = get_audio_mix(media_id, mix_id)
    directory = Path(str(mix["artifact_directory"])).resolve()
    path = (directory / "mix.wav").resolve()
    if not path.is_relative_to(directory) or not path.is_file():
        raise AudioMixError("Mixed audio preview was not found.", 404)
    return path
