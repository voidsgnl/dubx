import struct
import wave
from pathlib import Path

import pytest

from tools.quality_eval import evaluate_case, text_metrics, timing_metrics, wav_metrics


def test_text_metrics_calculates_exact_match_and_error_rates():
    result = text_metrics("Hello, world!", "Hello world")
    assert result["wer"] == 0
    assert result["cer"] == 0


def test_text_metrics_detects_word_substitution():
    result = text_metrics("hello there", "hello friend")
    assert result["word_errors"] == 1
    assert result["wer"] == 0.5


def test_timing_metrics_reports_boundary_error_and_unmatched_segments():
    result = timing_metrics(
        [{"start": 0.0, "end": 1.0}, {"start": 2.0, "end": 3.0}],
        [{"start": 0.1, "end": 1.2}],
    )
    assert result["paired_segment_count"] == 1
    assert result["unmatched_reference_segments"] == 1
    assert result["boundary_mae_seconds"] == pytest.approx(0.15)


def test_wav_metrics_reports_duration_silence_and_clipping(tmp_path):
    path = tmp_path / "test.wav"
    samples = [0, 0, 1000, 32767, -32768, 500]
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(struct.pack("<" + "h" * len(samples), *samples))

    result = wav_metrics(path)
    assert result["duration_seconds"] == pytest.approx(len(samples) / 8000)
    assert result["sample_rate_hz"] == 8000
    assert result["silence_ratio"] == pytest.approx(2 / 6)
    assert result["clipped_sample_ratio"] == pytest.approx(2 / 6)


def test_evaluate_case_combines_text_timing_and_human_review(tmp_path):
    case = {
        "case_id": "scene-01",
        "metadata": {
            "speech_provider": "provider-a",
            "speech_model": "model-x",
            "language_pair": "en-ny",
        },
        "transcription": {"reference": "hello", "hypothesis": "hello"},
        "translation": {"reference": "bonjour", "hypothesis": "bonjour"},
        "timing": {
            "reference_segments": [{"start": 0, "end": 1}],
            "hypothesis_segments": [{"start": 0.1, "end": 1.1}],
        },
        "human_ratings": {"translation_naturalness": 4},
    }
    result = evaluate_case(case, base_dir=tmp_path)
    assert result["metadata"]["speech_provider"] == "provider-a"
    assert result["metadata"]["speech_model"] == "model-x"
    assert result["metrics"]["transcription"]["wer"] == 0
    assert result["metrics"]["translation_text_similarity"]["wer"] == 0
    assert result["human_ratings"]["translation_naturalness"] == 4


def test_evaluate_case_requires_at_least_one_metric_group():
    with pytest.raises(ValueError, match="at least one"):
        evaluate_case({"case_id": "empty"}, base_dir=Path("."))


def test_metadata_must_be_a_json_object():
    with pytest.raises(ValueError, match="metadata must be a JSON object"):
        evaluate_case(
            {
                "case_id": "scene-invalid",
                "metadata": "provider-a",
                "human_ratings": {"voice_naturalness": 3},
            },
            base_dir=Path("."),
        )
