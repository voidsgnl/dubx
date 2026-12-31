import json
import sys
from pathlib import Path

import pytest

from core.lipsync import LipSyncSegmentInput
from engines.lipsync.worker import (
    LipSyncProviderError,
    LipSyncWorkerFailed,
    MuseTalkWorkerProvider,
)


def _write_probe(path: Path) -> Path:
    probe = path / "ffprobe-fake"
    probe.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "target = sys.argv[-1]\n"
        "kind = 'audio' if target.endswith('.wav') else 'video'\n"
        "streams = [{'codec_type': kind}]\n"
        "if target.endswith('_out.mp4'):\n"
        "    streams = [{'codec_type': 'video'}, {'codec_type': 'audio'}]\n"
        "print(json.dumps({'streams': streams, 'format': {'duration': '2.5'}}))\n",
        encoding="utf-8",
    )
    probe.chmod(0o755)
    return probe


def _provider(probe: Path, worker_code: str) -> MuseTalkWorkerProvider:
    return MuseTalkWorkerProvider(
        [sys.executable, "-c", worker_code],
        timeout_seconds=5,
        ffprobe_executable=str(probe),
    )


def _inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    video = tmp_path / "source.mp4"
    audio = tmp_path / "dialogue.wav"
    output = tmp_path / "segment_out.mp4"
    video.write_bytes(b"source-video")
    audio.write_bytes(b"dialogue-audio")
    return video, audio, output


def test_worker_protocol_creates_validated_segment(tmp_path: Path) -> None:
    probe = _write_probe(tmp_path)
    video, audio, output = _inputs(tmp_path)
    worker = _provider(
        probe,
        "import json, pathlib, sys; "
        "r=json.load(sys.stdin); pathlib.Path(r['output_video']).write_bytes(b'rendered'); "
        "print(json.dumps({'status':'synchronized','confidence':0.97,'face_track_id':'face_1'}))",
    )

    result = worker.synchronize_segment(
        video,
        audio,
        output,
        LipSyncSegmentInput(
            source_segment_index=4,
            start=0,
            end=2.5,
            speaker_id="speaker_1",
            face_track_id="face_1",
        ),
    )

    assert result.status == "synchronized"
    assert result.output_path == output.resolve()
    assert result.confidence == 0.97
    assert video.read_bytes() == b"source-video"
    assert audio.read_bytes() == b"dialogue-audio"


def test_worker_can_explicitly_skip_uncertain_face_match(tmp_path: Path) -> None:
    probe = _write_probe(tmp_path)
    video, audio, output = _inputs(tmp_path)
    worker = _provider(
        probe,
        "import json, sys; json.load(sys.stdin); "
        "print(json.dumps({'status':'skipped','warnings':['No confident face match.']}))",
    )

    result = worker.synchronize_segment(
        video, audio, output, LipSyncSegmentInput(source_segment_index=0, start=0, end=2)
    )

    assert result.status == "skipped"
    assert result.output_path is None
    assert result.warnings == ["No confident face match."]
    assert not output.exists()


def test_worker_rejects_invalid_response_and_removes_partial_output(tmp_path: Path) -> None:
    probe = _write_probe(tmp_path)
    video, audio, output = _inputs(tmp_path)
    worker = _provider(
        probe,
        "import json, pathlib, sys; r=json.load(sys.stdin); "
        "pathlib.Path(r['output_video']).write_bytes(b'partial'); print('{bad json')",
    )

    with pytest.raises(LipSyncWorkerFailed, match="invalid protocol"):
        worker.synchronize_segment(
            video, audio, output, LipSyncSegmentInput(source_segment_index=0, start=0, end=2)
        )

    assert not output.exists()


def test_worker_refuses_to_overwrite_existing_output(tmp_path: Path) -> None:
    probe = _write_probe(tmp_path)
    video, audio, output = _inputs(tmp_path)
    output.write_bytes(b"keep-me")
    worker = _provider(probe, "raise SystemExit(0)")

    with pytest.raises(LipSyncProviderError, match="already exists"):
        worker.synchronize_segment(
            video, audio, output, LipSyncSegmentInput(source_segment_index=0, start=0, end=2)
        )

    assert output.read_bytes() == b"keep-me"


def test_worker_rejects_segment_outside_source_video(tmp_path: Path) -> None:
    probe = _write_probe(tmp_path)
    video, audio, output = _inputs(tmp_path)
    worker = _provider(probe, "raise SystemExit(0)")

    with pytest.raises(LipSyncProviderError, match="beyond"):
        worker.synchronize_segment(
            video, audio, output, LipSyncSegmentInput(source_segment_index=0, start=0, end=3)
        )
