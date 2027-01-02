"""OpenAI-compatible hosted translation adapter."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OpenAICompatibleTranslationProvider:
    """Translate dialogue using a Chat Completions-compatible HTTP endpoint."""

    name = "openai-compatible"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 45.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY")
        self.base_url = (
            base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.model = model or os.getenv("DUBX_TRANSLATION_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def translate(self, text: str, *, source_language: str, target_language: str) -> str:
        if not self.api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not configured for the OpenAI-compatible translation provider."
            )
        if not text.strip():
            raise ValueError("Dialogue text cannot be empty.")

        prompt = (
            "Translate this film dialogue from the source language into the target language. "
            "Preserve meaning, names, intent, tone, and natural spoken phrasing. "
            "Do not add explanations or facts. Return only a JSON object with a string "
            "field named translated_text.\n"
            f"Source language code: {source_language}\n"
            f"Target language code: {target_language}\n"
            f"Dialogue: {text}"
        )
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a professional film dialogue translator."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        request = Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in {401, 403}:
                raise RuntimeError("Translation API rejected the configured credentials.") from exc
            if exc.code == 429:
                raise RuntimeError("Translation API rate limit reached (HTTP 429).") from exc
            raise RuntimeError(f"Translation API request failed (HTTP {exc.code}).") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("Could not reach the configured translation API.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Translation API returned an invalid JSON response.") from exc

        try:
            content = body["choices"][0]["message"]["content"]
            result = json.loads(content)
            translated = result["translated_text"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Translation API returned an invalid translation payload.") from exc
        if not isinstance(translated, str) or not translated.strip():
            raise RuntimeError("Translation API returned empty translated dialogue.")
        return translated.strip()
