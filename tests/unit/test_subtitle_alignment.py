import math
import wave

import pytest

from engines.subtitles.alignment import (
    SubtitleAlignmentError,
    analyze_subtitle_alignment,
)


def _write_wav(path, regions, duration=8.0, sample_rate=16000):
    """regions contains (start, end, amplitude) tone intervals."""
    samples = []
    for index in range(int(duration * sample_rate)):
        second = index / sample_rate
        amplitude = 0
        for start, end, level in regions:
            if start <= second < end:
                amplitude = int(level * math.sin(2 * math.pi * 220 * second))
                break
        samples.append(amplitude)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        import array
        data = array.array("h", samples)
        output.writeframes(data.tobytes())


def _cue(cue_id, start, end):
    return {
        "source_cue_id": cue_id,
        "start": start,
        "end": end,
        "text": f"Dialogue {cue_id}",
    }


def test_alignment_flags_silent_cue_and_possible_missing_subtitle(tmp_path):
    audio = tmp_path / "speech.wav"
    _write_wav(audio, [(0.5, 1.5, 12000), (2.5, 5.0, 12000), (5.5, 6.5, 12000)])
    report = analyze_subtitle_alignment(
        audio,
        [_cue("1", 0.5, 1.5), _cue("2", 5.5, 6.5), _cue("3", 7.0, 7.5)],
        subtitle_id="subtitle-1",
        transcript_id="transcript-1",
    )
    codes = [finding["code"] for finding in report["findings"]]
    assert "possible_missing_subtitle" in codes
    assert "low_audio_activity" in codes
    assert report["summary"]["speech_verified"] is False


def test_alignment_reports_audio_activity_without_claiming_speech(tmp_path):
    audio = tmp_path / "speech.wav"
    _write_wav(audio, [(1.0, 3.0, 10000)])
    report = analyze_subtitle_alignment(
        audio, [_cue("1", 1.0, 3.0)],
        subtitle_id="subtitle-1", transcript_id="transcript-1",
    )
    finding = report["findings"][0]
    assert finding["code"] == "audio_activity_present"
    assert "speech is not verified" in finding["message"]


def test_alignment_flags_overlapping_subtitles(tmp_path):
    audio = tmp_path / "speech.wav"
    _write_wav(audio, [(0.0, 4.0, 10000)])
    report = analyze_subtitle_alignment(
        audio, [_cue("1", 0.5, 2.5), _cue("2", 2.0, 3.0)],
        subtitle_id="subtitle-1", transcript_id="transcript-1",
    )
    assert any(item["code"] == "overlapping_subtitles" for item in report["findings"])


def test_alignment_rejects_empty_cues_and_missing_audio(tmp_path):
    with pytest.raises(SubtitleAlignmentError):
        analyze_subtitle_alignment(
            tmp_path / "missing.wav", [],
            subtitle_id="subtitle-1", transcript_id="transcript-1",
        )
    audio = tmp_path / "speech.wav"
    _write_wav(audio, [(0.0, 2.0, 10000)])
    with pytest.raises(SubtitleAlignmentError):
        analyze_subtitle_alignment(
            audio, [], subtitle_id="subtitle-1", transcript_id="transcript-1"
        )


def test_alignment_rejects_cue_outside_audio_duration(tmp_path):
    audio = tmp_path / "speech.wav"
    _write_wav(audio, [(0.0, 2.0, 10000)])
    with pytest.raises(SubtitleAlignmentError):
        analyze_subtitle_alignment(
            audio, [_cue("1", 7.5, 9.0)],
            subtitle_id="subtitle-1", transcript_id="transcript-1",
        )



def test_alignment_handles_continuous_audio_without_quiet_baseline(tmp_path):
    audio = tmp_path / "continuous.wav"
    _write_wav(audio, [(0.0, 8.0, 10000)])
    report = analyze_subtitle_alignment(
        audio, [_cue("1", 1.0, 3.0)],
        subtitle_id="subtitle-1", transcript_id="transcript-1",
    )
    assert report["findings"][0]["code"] == "audio_activity_present"
    assert report["findings"][0]["audio_activity_ratio"] == 1.0



def test_alignment_does_not_treat_audio_before_first_cue_as_missing_dialogue(tmp_path):
    audio = tmp_path / "opening.wav"
    _write_wav(audio, [(0.0, 8.0, 10000)])
    report = analyze_subtitle_alignment(
        audio, [_cue("1", 3.0, 4.0)],
        subtitle_id="subtitle-1", transcript_id="transcript-1",
    )
    assert not any(
        item["code"] == "possible_missing_subtitle" for item in report["findings"]
    )
