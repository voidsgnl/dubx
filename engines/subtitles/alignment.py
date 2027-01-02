"""Lightweight signal-level checks between subtitle timing and extracted audio.

This module does not perform speech recognition. Music, effects and noise can
produce audio activity, so findings are review hints rather than proof.
"""
from __future__ import annotations

import math
import sys
import wave
from array import array
from pathlib import Path
from typing import Any

FRAME_SECONDS = 0.1
MIN_RMS = 180.0
ACTIVITY_MULTIPLIER = 2.5
LOW_ACTIVITY_RATIO = 0.15
WEAK_ACTIVITY_RATIO = 0.35
GAP_MIN_SECONDS = 1.5
GAP_ACTIVITY_RATIO = 0.25


class SubtitleAlignmentError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _read_rms_frames(audio_path: Path) -> tuple[list[float], float, int]:
    try:
        with wave.open(str(audio_path), "rb") as audio:
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()
            sample_rate = audio.getframerate()
            frame_count = audio.getnframes()
            if channels < 1 or sample_width != 2 or sample_rate <= 0:
                raise SubtitleAlignmentError(
                    "Alignment requires 16-bit PCM WAV audio. Re-extract the source audio."
                )
            samples_per_window = max(1, int(sample_rate * FRAME_SECONDS))
            rms_values: list[float] = []
            while True:
                raw = audio.readframes(samples_per_window)
                if not raw:
                    break
                values = array("h")
                values.frombytes(raw)
                if values.itemsize != 2:
                    raise SubtitleAlignmentError("Unsupported PCM sample width.")
                if sys.byteorder != "little":
                    values.byteswap()
                if channels > 1:
                    mono = [
                        sum(values[i:i + channels]) / channels
                        for i in range(0, len(values), channels)
                    ]
                else:
                    mono = values
                if not mono:
                    continue
                rms_values.append(math.sqrt(sum(float(v) * float(v) for v in mono) / len(mono)))
            duration = frame_count / sample_rate
            return rms_values, duration, sample_rate
    except (OSError, wave.Error) as exc:
        raise SubtitleAlignmentError("Could not read the extracted WAV audio.") from exc


def _ratio(frames: list[float], start: float, end: float, threshold: float) -> float:
    first = max(0, int(start / FRAME_SECONDS))
    last = min(len(frames), max(first, math.ceil(end / FRAME_SECONDS)))
    selected = frames[first:last]
    if not selected:
        return 0.0
    return sum(value >= threshold for value in selected) / len(selected)


def analyze_subtitle_alignment(
    audio_path: Path,
    cues: list[dict[str, Any]],
    *,
    subtitle_id: str,
    transcript_id: str,
) -> dict[str, Any]:
    if not audio_path.is_file():
        raise SubtitleAlignmentError(
            "Prepared speech audio was not found. Extract audio before alignment.", 409
        )
    if not cues:
        raise SubtitleAlignmentError("Transcript contains no subtitle-derived segments.", 422)

    frames, audio_duration, sample_rate = _read_rms_frames(audio_path)
    if not frames or audio_duration <= 0:
        raise SubtitleAlignmentError("Extracted audio contains no usable samples.")

    sorted_levels = sorted(frames)
    noise_floor = sorted_levels[max(0, int((len(sorted_levels) - 1) * 0.2))]
    # Cap the adaptive threshold below peak activity. This keeps continuous
    # speech/music from being classified as silence when no quiet baseline exists.
    peak_level = sorted_levels[-1]
    threshold = max(
        MIN_RMS,
        min(noise_floor * ACTIVITY_MULTIPLIER, peak_level * 0.6),
    )

    findings: list[dict[str, Any]] = []
    ordered = sorted(cues, key=lambda cue: (float(cue["start"]), float(cue["end"])))
    previous_end: float | None = None
    for cue in ordered:
        start, end = float(cue["start"]), float(cue["end"])
        if start < 0 or end <= start or end > audio_duration + 0.5:
            raise SubtitleAlignmentError("Transcript contains invalid cue timing.", 422)
        activity = _ratio(frames, start, min(end, audio_duration), threshold)
        if activity < LOW_ACTIVITY_RATIO:
            status = "low_audio_activity"
            severity = "review"
            message = "Little audio activity was detected inside this subtitle interval."
        elif activity < WEAK_ACTIVITY_RATIO:
            status = "weak_audio_activity"
            severity = "info"
            message = "Audio activity is limited inside this subtitle interval."
        else:
            status = "audio_activity_present"
            severity = "info"
            message = "Audio activity overlaps this subtitle interval; speech is not verified."

        if previous_end is not None and start - previous_end >= GAP_MIN_SECONDS:
            gap_ratio = _ratio(frames, previous_end, start, threshold)
            if gap_ratio >= GAP_ACTIVITY_RATIO:
                findings.append({
                    "code": "possible_missing_subtitle",
                    "severity": "review",
                    "start": round(previous_end, 3),
                    "end": round(start, 3),
                    "audio_activity_ratio": round(gap_ratio, 3),
                    "message": "Audio activity occurs in a gap between subtitle cues; dialogue may be missing.",
                })
        if previous_end is not None and start < previous_end:
            findings.append({
                "code": "overlapping_subtitles",
                "severity": "info",
                "start": round(start, 3),
                "end": round(min(previous_end, end), 3),
                "cue_id": cue.get("source_cue_id"),
                "message": "This subtitle overlaps the preceding cue.",
            })

        findings.append({
            "code": status,
            "severity": severity,
            "cue_id": cue.get("source_cue_id"),
            "start": round(start, 3),
            "end": round(end, 3),
            "audio_activity_ratio": round(activity, 3),
            "message": message,
        })
        previous_end = end if previous_end is None else max(previous_end, end)

    return {
        "transcript_id": transcript_id,
        "subtitle_id": subtitle_id,
        "analysis": "signal_activity_only",
        "audio_duration_seconds": round(audio_duration, 3),
        "sample_rate": sample_rate,
        "frame_seconds": FRAME_SECONDS,
        "activity_threshold_rms": round(threshold, 2),
        "summary": {
            "cue_count": len(ordered),
            "review_count": sum(item["severity"] == "review" for item in findings),
            "info_count": sum(item["severity"] == "info" for item in findings),
            "speech_verified": False,
        },
        "findings": findings,
        "limitations": [
            "Audio activity is not speech detection; music, effects and noise may trigger activity.",
            "Low activity may indicate silence, a timing offset, quiet speech or an unsuitable threshold.",
            "This report does not alter subtitle cues or transcript revisions.",
        ],
    }
