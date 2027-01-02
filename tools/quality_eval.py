"""Offline, reproducible quality metrics for DUBX evaluation cases.

The evaluator measures reference-based text/timing metrics and basic WAV health.
It deliberately does not claim to score translation meaning or perceived voice quality.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import wave
from pathlib import Path
from typing import Any


def _tokens(text: str) -> list[str]:
    normalized = re.sub(r"[^\w\s]", " ", text.casefold(), flags=re.UNICODE)
    return normalized.split()


def _edit_distance(left: list[Any], right: list[Any]) -> int:
    previous = list(range(len(right) + 1))
    for row, left_item in enumerate(left, start=1):
        current = [row]
        for column, right_item in enumerate(right, start=1):
            current.append(min(
                current[-1] + 1,
                previous[column] + 1,
                previous[column - 1] + (left_item != right_item),
            ))
        previous = current
    return previous[-1]


def text_metrics(reference: str, hypothesis: str) -> dict[str, float | int]:
    """Return word and character error rates (lower is better)."""
    reference_words = _tokens(reference)
    hypothesis_words = _tokens(hypothesis)
    reference_chars = list("".join(reference_words))
    hypothesis_chars = list("".join(hypothesis_words))
    word_errors = _edit_distance(reference_words, hypothesis_words)
    char_errors = _edit_distance(reference_chars, hypothesis_chars)
    return {
        "word_errors": word_errors,
        "reference_word_count": len(reference_words),
        "wer": word_errors / max(1, len(reference_words)),
        "character_errors": char_errors,
        "reference_character_count": len(reference_chars),
        "cer": char_errors / max(1, len(reference_chars)),
    }


def timing_metrics(
    reference_segments: list[dict[str, Any]],
    hypothesis_segments: list[dict[str, Any]],
) -> dict[str, float | int]:
    """Compare ordered segment boundaries by index; review alignment before trusting it."""
    if not reference_segments:
        raise ValueError("timing.reference_segments must contain at least one segment")
    if not hypothesis_segments:
        raise ValueError("timing.hypothesis_segments must contain at least one segment")

    errors: list[float] = []
    for reference, hypothesis in zip(reference_segments, hypothesis_segments):
        for boundary in ("start", "end"):
            expected = float(reference[boundary])
            actual = float(hypothesis[boundary])
            if not math.isfinite(expected) or not math.isfinite(actual):
                raise ValueError("segment boundaries must be finite numbers")
            errors.append(abs(expected - actual))

    paired = min(len(reference_segments), len(hypothesis_segments))
    return {
        "paired_segment_count": paired,
        "unmatched_reference_segments": len(reference_segments) - paired,
        "unmatched_hypothesis_segments": len(hypothesis_segments) - paired,
        "boundary_mae_seconds": statistics.mean(errors),
        "max_boundary_error_seconds": max(errors),
    }


def wav_metrics(path: Path) -> dict[str, float | int]:
    """Inspect PCM WAV duration, peak, RMS, silence and clipping without loading a model."""
    try:
        with wave.open(str(path), "rb") as audio:
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()
            sample_rate = audio.getframerate()
            frames = audio.getnframes()
            if sample_width != 2 or channels < 1 or sample_rate <= 0:
                raise ValueError("audio_wav must be 16-bit PCM with a valid sample rate")
            raw = audio.readframes(frames)
    except (OSError, wave.Error) as exc:
        raise ValueError(f"Could not read evaluation WAV: {path}") from exc

    if len(raw) % 2:
        raise ValueError("WAV contains an incomplete 16-bit sample")
    sample_count = len(raw) // 2
    if not sample_count:
        raise ValueError("WAV contains no audio samples")

    import array
    import sys

    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()

    peak = max(abs(sample) for sample in samples)
    rms = math.sqrt(sum(sample * sample for sample in samples) / sample_count)
    silence_count = sum(abs(sample) <= 200 for sample in samples)
    clipping_count = sum(abs(sample) >= 32760 for sample in samples)
    return {
        "duration_seconds": frames / sample_rate,
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "peak_level": peak,
        "rms_level": round(rms, 2),
        "silence_ratio": silence_count / sample_count,
        "clipped_sample_ratio": clipping_count / sample_count,
    }


def _metadata(value: Any, field_name: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a JSON object")
    return value


def evaluate_case(case: dict[str, Any], *, base_dir: Path) -> dict[str, Any]:
    """Evaluate one manifest case. Missing metric groups are simply omitted."""
    report: dict[str, Any] = {
        "case_id": case.get("case_id", "unnamed"),
        "metadata": _metadata(case.get("metadata"), "case.metadata"),
        "metrics": {},
        "human_ratings": case.get("human_ratings", {}),
        "interpretation": [
            "WER/CER measure text differences, not translation meaning.",
            "Timing metrics pair segments by list order; ensure both lists refer to the same dialogue.",
            "WAV silence and clipping are technical indicators, not voice-quality scores.",
            "Human ratings must be completed by reviewers; they are never inferred.",
        ],
    }

    transcription = case.get("transcription")
    if transcription:
        report["metrics"]["transcription"] = text_metrics(
            str(transcription["reference"]), str(transcription["hypothesis"])
        )

    translation = case.get("translation")
    if translation:
        report["metrics"]["translation_text_similarity"] = text_metrics(
            str(translation["reference"]), str(translation["hypothesis"])
        )

    timing = case.get("timing")
    if timing:
        report["metrics"]["timing"] = timing_metrics(
            timing["reference_segments"], timing["hypothesis_segments"]
        )

    audio_wav = case.get("audio_wav")
    if audio_wav:
        audio_path = (base_dir / audio_wav).resolve()
        report["metrics"]["audio"] = wav_metrics(audio_path)

    if not report["metrics"] and not report["human_ratings"]:
        raise ValueError("case must include at least one metric group or human rating")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="JSON evaluation manifest")
    parser.add_argument("--output", type=Path, help="Write report JSON to this path")
    args = parser.parse_args()

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        cases = manifest["cases"]
        if not isinstance(cases, list) or not cases:
            raise ValueError("manifest.cases must be a non-empty list")
        report = {
            "format_version": 1,
            "metadata": _metadata(manifest.get("metadata"), "manifest.metadata"),
            "case_count": len(cases),
            "cases": [evaluate_case(case, base_dir=args.manifest.parent) for case in cases],
        }
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
