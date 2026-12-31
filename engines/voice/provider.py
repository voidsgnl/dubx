"""Provider contract and local Piper text-to-speech adapter."""

import os
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Protocol


class VoiceProvider(Protocol):
    name: str

    def synthesize(
        self, text: str, *, voice_model: Path, output_path: Path,
        speaking_rate: float = 1.0,
    ) -> dict[str, object]: ...


class PiperVoiceProvider:
    """Generate speech with a locally installed Piper CLI and voice model."""

    name = "piper"

    def __init__(self, executable: str | None = None, timeout: float = 180.0) -> None:
        self.executable = executable or os.getenv("DUBX_PIPER_EXECUTABLE", "piper")
        self.timeout = timeout

    def synthesize(
        self, text: str, *, voice_model: Path, output_path: Path,
        speaking_rate: float = 1.0,
    ) -> dict[str, object]:
        if not 0.75 <= speaking_rate <= 1.25:
            raise ValueError("Speaking rate must be between 0.75 and 1.25.")
        # Piper's length_scale is a duration multiplier: lower values speak faster.
        length_scale = 1.0 / speaking_rate
        executable = shutil.which(self.executable)
        if executable is None:
            raise RuntimeError(
                "Piper is not installed or not on PATH. Install Piper and configure "
                "DUBX_PIPER_EXECUTABLE if its command has a different name."
            )
        config_path = Path(f"{voice_model}.json")
        if not voice_model.is_file() or voice_model.suffix != ".onnx" or not config_path.is_file():
            raise RuntimeError(
                "The selected Piper voice requires both its .onnx model and matching "
                ".onnx.json configuration."
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.unlink(missing_ok=True)
        try:
            result = subprocess.run(
                [
                    executable,
                    "--model",
                    str(voice_model),
                    "--output_file",
                    str(output_path),
                    "--length_scale",
                    f"{length_scale:.4f}",
                ],
                input=text,
                text=True,
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            output_path.unlink(missing_ok=True)
            raise RuntimeError("Piper speech generation timed out.") from exc
        except OSError as exc:
            output_path.unlink(missing_ok=True)
            raise RuntimeError(f"Could not start Piper: {exc}") from exc

        if result.returncode != 0:
            output_path.unlink(missing_ok=True)
            detail = result.stderr.strip().splitlines()
            raise RuntimeError(
                f"Piper speech generation failed: {detail[-1] if detail else 'unknown error'}"
            )
        try:
            with wave.open(str(output_path), "rb") as audio:
                frames = audio.getnframes()
                sample_rate = audio.getframerate()
                channels = audio.getnchannels()
                sample_width = audio.getsampwidth()
        except (OSError, wave.Error) as exc:
            output_path.unlink(missing_ok=True)
            raise RuntimeError("Piper did not produce a valid WAV audio file.") from exc
        if frames <= 0 or sample_rate <= 0:
            output_path.unlink(missing_ok=True)
            raise RuntimeError("Piper produced an empty audio file.")
        return {
            "duration_seconds": frames / sample_rate,
            "sample_rate": sample_rate,
            "channels": channels,
            "sample_width_bytes": sample_width,
            "size_bytes": output_path.stat().st_size,
            "speaking_rate": speaking_rate,
            "length_scale": round(length_scale, 4),
        }
