"""Optional local Ollama adapter for concise dialogue adaptation."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Protocol


class DialogueAdaptationProvider(Protocol):
    name: str

    def adapt(
        self,
        text: str,
        *,
        target_language: str,
        max_characters: int,
        context: str | None = None,
    ) -> str: ...


class OllamaDialogueAdaptationProvider:
    """Use a locally running Ollama model to shorten translated dialogue."""

    name = "ollama"

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.base_url = (base_url or os.getenv("DUBX_OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.model = model or os.getenv("DUBX_OLLAMA_MODEL", "qwen2.5:3b")
        self.timeout = timeout

    def adapt(
        self,
        text: str,
        *,
        target_language: str,
        max_characters: int,
        context: str | None = None,
    ) -> str:
        prompt = (
            "You are a professional film dialogue adapter. Rewrite the supplied translated "
            "line so it can be spoken naturally in the scene. Preserve its meaning, intent, "
            "tone, and important names. Do not add facts. Keep the output in the requested "
            "language and within the exact character limit, counting spaces and punctuation. "
            "Return only a JSON object with one string field named adapted_text.\n"
            f"Target language: {target_language}\n"
            f"Maximum characters: {max_characters}\n"
            f"Scene/context: {context or 'Not provided'}\n"
            f"Dialogue: {text}"
        )
        payload = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2},
            }
        ).encode("utf-8")
        request = Request(
            f"{self.base_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(
                "Could not reach Ollama. Start Ollama and ensure the configured model is available."
            ) from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Ollama returned an invalid response.") from exc

        response_text = body.get("response")
        if not isinstance(response_text, str):
            raise RuntimeError("Ollama response did not contain generated text.")
        try:
            result = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Ollama did not return the required JSON adaptation.") from exc
        adapted = result.get("adapted_text") if isinstance(result, dict) else None
        if not isinstance(adapted, str) or not adapted.strip():
            raise RuntimeError("Ollama returned an empty or invalid adapted dialogue line.")
        return adapted.strip()
