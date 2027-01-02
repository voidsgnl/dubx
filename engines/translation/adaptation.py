"""Hosted dialogue adaptation provider using an OpenAI-compatible chat API."""

import json
import os
import urllib.error
import urllib.request
from typing import Protocol


class DialogueAdaptationProvider(Protocol):
    name: str

    def adapt(
        self, text: str, *, target_language: str, max_characters: int,
        context: str | None = None,
    ) -> str: ...


class OpenAICompatibleDialogueAdaptationProvider:
    """Shorten dialogue through a hosted chat-completions API."""

    name = "openai-compatible"

    def __init__(self, timeout: float = 120.0) -> None:
        self.api_key = os.getenv("OPENAI_API_KEY", "")
        self.base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.getenv("DUBX_ADAPTATION_MODEL", os.getenv("DUBX_TRANSLATION_MODEL", "gpt-4o-mini"))
        self.timeout = timeout

    def adapt(
        self, text: str, *, target_language: str, max_characters: int,
        context: str | None = None,
    ) -> str:
        if not self.api_key:
            raise RuntimeError("Dialogue adaptation API is not configured: OPENAI_API_KEY is missing.")
        prompt = (
            "Adapt this translated film dialogue so it sounds natural when spoken. "
            "Preserve meaning, intent, tone and names. Do not add facts. "
            "Return only the adapted dialogue, in the requested language, within the exact character limit.\n"
            f"Language: {target_language}\nMaximum characters: {max_characters}\n"
            f"Scene context: {context or 'Not provided'}\nDialogue: {text}"
        )
        payload = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read(500).decode("utf-8", errors="replace")
            raise RuntimeError(f"Dialogue adaptation API returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Dialogue adaptation API is unreachable: {exc}") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Dialogue adaptation API returned an invalid response.") from exc
        try:
            adapted = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Dialogue adaptation API response did not contain adapted text.") from exc
        if not isinstance(adapted, str) or not adapted.strip():
            raise RuntimeError("Dialogue adaptation API returned empty text.")
        return adapted.strip()
