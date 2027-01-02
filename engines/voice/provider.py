"""Provider contracts and local/hosted text-to-speech adapters."""

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Protocol


class VoiceProvider(Protocol):
    name: str

    def synthesize(
        self, text: str, *, voice_id: str, output_path: Path,
        speaking_rate: float = 1.0,
    ) -> dict[str, object]: ...


def _audio_metadata(output_path: Path, speaking_rate: float) -> dict[str, object]:
    try:
        with wave.open(str(output_path), "rb") as audio:
            frames = audio.getnframes()
            sample_rate = audio.getframerate()
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()
    except (EOFError, OSError, wave.Error) as exc:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("The speech provider did not produce a valid WAV audio file.") from exc
    if frames <= 0 or sample_rate <= 0:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("The speech provider produced an empty audio file.")
    return {
        "duration_seconds": frames / sample_rate,
        "sample_rate": sample_rate,
        "channels": channels,
        "sample_width_bytes": sample_width,
        "size_bytes": output_path.stat().st_size,
        "speaking_rate": speaking_rate,
    }


class PiperVoiceProvider:
    """Generate speech with a locally installed Piper CLI and voice model."""

    name = "piper"

    def __init__(self, executable: str | None = None, timeout: float = 180.0) -> None:
        self.executable = executable or os.getenv("DUBX_PIPER_EXECUTABLE", "piper")
        self.timeout = timeout

    def validate_voice(self, voice_id: str) -> Path:
        if not voice_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for char in voice_id):
            raise ValueError("Invalid Piper voice identifier.")
        root = Path(os.getenv("DUBX_PIPER_VOICES", "models/voices/piper")).expanduser().resolve()
        voice_model = (root / f"{voice_id}.onnx").resolve()
        config_path = Path(f"{voice_model}.json").resolve()
        if (
            not voice_model.is_relative_to(root)
            or not config_path.is_relative_to(root)
            or not voice_model.is_file()
            or voice_model.suffix != ".onnx"
            or not config_path.is_file()
        ):
            raise RuntimeError(
                "The selected Piper voice requires both its .onnx model and matching "
                ".onnx.json configuration."
            )
        return voice_model

    def synthesize(
        self, text: str, *, voice_id: str, output_path: Path,
        speaking_rate: float = 1.0,
    ) -> dict[str, object]:
        if not 0.75 <= speaking_rate <= 1.25:
            raise ValueError("Speaking rate must be between 0.75 and 1.25.")
        voice_model = self.validate_voice(voice_id)
        executable = shutil.which(self.executable)
        if executable is None:
            raise RuntimeError(
                "Piper is not installed or not on PATH. Install Piper and configure "
                "DUBX_PIPER_EXECUTABLE if its command has a different name."
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.unlink(missing_ok=True)
        try:
            result = subprocess.run(
                [
                    executable, "--model", str(voice_model), "--output_file", str(output_path),
                    "--length_scale", f"{1.0 / speaking_rate:.4f}",
                ],
                input=text, text=True, capture_output=True, timeout=self.timeout, check=False,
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
        metadata = _audio_metadata(output_path, speaking_rate)
        metadata["length_scale"] = round(1.0 / speaking_rate, 4)
        return metadata


class OpenAICompatibleVoiceProvider:
    """Generate WAV speech through an OpenAI-compatible /audio/speech endpoint."""

    name = "openai-compatible"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.base_url = (
            base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.model = model or os.getenv("DUBX_TTS_MODEL", "tts-1")
        self.timeout = timeout

    def synthesize(
        self, text: str, *, voice_id: str, output_path: Path,
        speaking_rate: float = 1.0,
    ) -> dict[str, object]:
        if not self.api_key:
            raise RuntimeError("OpenAI-compatible speech generation is not configured: OPENAI_API_KEY is missing.")
        if not 0.75 <= speaking_rate <= 1.25:
            raise ValueError("Speaking rate must be between 0.75 and 1.25.")
        if not voice_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for char in voice_id):
            raise ValueError("Invalid hosted voice identifier.")
        if not text.strip():
            raise ValueError("Speech text must not be empty.")
        payload = json.dumps({
            "model": self.model,
            "voice": voice_id,
            "input": text,
            "response_format": "wav",
            "speed": speaking_rate,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/audio/speech",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "audio/wav",
            },
            method="POST",
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.unlink(missing_ok=True)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                audio_bytes = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace")
            if exc.code in (401, 403):
                message = "Hosted speech authentication failed; check the configured API key."
            elif exc.code == 429:
                message = "Hosted speech provider rate limit or quota exceeded."
            elif exc.code >= 500:
                message = f"Hosted speech provider server error ({exc.code})."
            else:
                message = f"Hosted speech request failed ({exc.code}): {detail[:300]}"
            raise RuntimeError(message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Hosted speech provider is unreachable: {exc}") from exc
        if not audio_bytes:
            raise RuntimeError("Hosted speech provider returned an empty audio response.")
        output_path.write_bytes(audio_bytes)
        metadata = _audio_metadata(output_path, speaking_rate)
        metadata["model"] = self.model
        return metadata
