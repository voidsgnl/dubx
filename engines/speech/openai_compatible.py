"""OpenAI-compatible hosted speech-to-text adapter."""

import json
import os
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.languages import normalize_language_code
from core.speech import TranscriptResult


class OpenAICompatibleSpeechProvider:
    """Transcribe audio through the OpenAI Audio Transcriptions endpoint."""

    name = "openai-compatible"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 180.0,
        max_upload_bytes: int = 25 * 1024 * 1024,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY")
        self.base_url = (
            base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.model = model or os.getenv("DUBX_TRANSCRIPTION_MODEL", "whisper-1")
        self.timeout = timeout
        self.max_upload_bytes = max_upload_bytes

    def transcribe(
        self, audio_path: Path, *, media_id: str, language: str | None = None
    ) -> TranscriptResult:
        if not self.api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not configured for the OpenAI-compatible speech provider."
            )
        if not audio_path.is_file():
            raise RuntimeError("The prepared speech audio file does not exist.")
        size = audio_path.stat().st_size
        if size <= 0:
            raise RuntimeError("The prepared speech audio file is empty.")
        if size > self.max_upload_bytes:
            raise RuntimeError(
                f"Prepared audio exceeds the hosted provider upload limit "
                f"({self.max_upload_bytes} bytes). Split or compress the audio first."
            )
        if language:
            try:
                language = normalize_language_code(language)
            except ValueError as exc:
                raise ValueError(f"Invalid transcription language: {exc}") from exc

        boundary = f"----DUBX{uuid.uuid4().hex}"
        chunks = []

        def field(name: str, value: str) -> None:
            chunks.extend([
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
                value.encode("utf-8"),
                b"\r\n",
            ])

        field("model", self.model)
        field("response_format", "verbose_json")
        field("timestamp_granularities[]", "segment")
        if language:
            field("language", language)
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="file"; filename="speech.wav"\r\n',
            b"Content-Type: audio/wav\r\n\r\n",
            audio_path.read_bytes(),
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])
        request = Request(
            f"{self.base_url}/audio/transcriptions",
            data=b"".join(chunks),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in {401, 403}:
                raise RuntimeError("Speech API rejected the configured credentials.") from exc
            if exc.code == 429:
                raise RuntimeError("Speech API rate limit reached (HTTP 429).") from exc
            raise RuntimeError(f"Speech API request failed (HTTP {exc.code}).") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("Could not reach the configured speech API.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Speech API returned an invalid JSON response.") from exc

        if not isinstance(body, dict):
            raise RuntimeError("Speech API returned an invalid transcript payload.")
        raw_segments = body.get("segments", [])
        normalized = []
        for item in raw_segments:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            try:
                start, end = float(item["start"]), float(item["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if isinstance(text, str) and text.strip() and start >= 0 and end > start:
                normalized.append({
                    "start": start,
                    "end": end,
                    "text": text.strip(),
                    "speaker_id": None,
                    "confidence": None,
                })
        duration = float(body.get("duration") or 0.0)
        if not normalized:
            text = body.get("text")
            if isinstance(text, str) and text.strip() and duration > 0:
                normalized.append({
                    "start": 0.0,
                    "end": duration,
                    "text": text.strip(),
                    "speaker_id": None,
                    "confidence": None,
                })
        if not normalized:
            raise RuntimeError("Speech API returned no usable transcript segments.")

        detected = body.get("language")
        try:
            detected_language = normalize_language_code(detected) if detected else language
        except ValueError:
            detected_language = language
        duration = max(duration, max(item["end"] for item in normalized))
        return TranscriptResult(
            media_id=media_id,
            language=detected_language,
            language_probability=None,
            duration_seconds=duration,
            model=self.model,
            segments=normalized,
        )
