import sys
from pathlib import Path

import pytest

from engines.voice.provider import PiperVoiceProvider


def make_fake_piper(tmp_path: Path, *, valid_wav: bool = True) -> Path:
    executable = tmp_path / "fake-piper"
    if valid_wav:
        script = f"""#!{sys.executable}
import sys
import wave
from pathlib import Path

args = sys.argv
output = Path(args[args.index("--output_file") + 1])
spoken_text = sys.stdin.read()
length_scale = sys.argv[sys.argv.index("--length_scale") + 1]
output.with_suffix(".txt").write_text(spoken_text, encoding="utf-8")
output.with_suffix(".rate").write_text(length_scale, encoding="utf-8")
with wave.open(str(output), "wb") as audio:
    audio.setnchannels(1)
    audio.setsampwidth(2)
    audio.setframerate(16000)
    audio.writeframes(b"\\x00\\x00" * 1600)
"""
    else:
        script = f"""#!{sys.executable}
import sys
from pathlib import Path

output = Path(sys.argv[sys.argv.index("--output_file") + 1])
output.write_bytes(b"not a wave file")
"""
    executable.write_text(script, encoding="utf-8")
    executable.chmod(0o755)
    return executable


def test_piper_provider_runs_cli_and_validates_wav_output(tmp_path: Path) -> None:
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"model")
    Path(f"{model}.json").write_text("{}", encoding="utf-8")
    executable = make_fake_piper(tmp_path)
    output = tmp_path / "generated.wav"

    metadata = PiperVoiceProvider(executable=str(executable)).synthesize(
        "Hello there.", voice_model=model, output_path=output, speaking_rate=1.25
    )

    assert output.is_file()
    assert output.with_suffix(".txt").read_text(encoding="utf-8") == "Hello there."
    assert metadata["duration_seconds"] == 0.1
    assert metadata["sample_rate"] == 16000
    assert metadata["channels"] == 1
    assert metadata["speaking_rate"] == 1.25
    assert metadata["length_scale"] == 0.8
    assert output.with_suffix(".rate").read_text(encoding="utf-8") == "0.8000"


def test_piper_provider_rejects_out_of_range_speaking_rate(tmp_path: Path) -> None:
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"model")
    Path(f"{model}.json").write_text("{}", encoding="utf-8")
    executable = make_fake_piper(tmp_path)

    with pytest.raises(ValueError, match="Speaking rate"):
        PiperVoiceProvider(executable=str(executable)).synthesize(
            "Hello.", voice_model=model, output_path=tmp_path / "invalid.wav", speaking_rate=1.5
        )


def test_piper_provider_rejects_invalid_audio_output(tmp_path: Path) -> None:
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"model")
    Path(f"{model}.json").write_text("{}", encoding="utf-8")
    executable = make_fake_piper(tmp_path, valid_wav=False)

    with pytest.raises(RuntimeError, match="valid WAV"):
        PiperVoiceProvider(executable=str(executable)).synthesize(
            "Hello.", voice_model=model, output_path=tmp_path / "broken.wav"
        )

    assert not (tmp_path / "broken.wav").exists()
