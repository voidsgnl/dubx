"""Report readiness of the hosted AI providers without making network requests."""

import os

from core.languages import list_languages


def _hosted_provider(capability: str, *, model: str, key_configured: bool) -> dict[str, object]:
    return {
        "id": "openai-compatible",
        "name": "OpenAI-compatible API",
        "status": "configured" if key_configured else "needs_credentials",
        "selected": True,
        "model": model,
        "detail": (
            "API credentials configured; connectivity is checked when the feature is used."
            if key_configured
            else f"Set OPENAI_API_KEY to enable hosted {capability}."
        ),
    }


def get_provider_readiness() -> dict[str, object]:
    """Inspect hosted provider configuration without making paid requests."""
    key_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "providers": {
            "speech": {
                "selected": "openai-compatible",
                "options": [
                    _hosted_provider(
                        "speech recognition",
                        model=os.getenv("DUBX_TRANSCRIPTION_MODEL", "whisper-1"),
                        key_configured=key_configured,
                    )
                ],
            },
            "translation": {
                "selected": "openai-compatible",
                "options": [
                    _hosted_provider(
                        "translation",
                        model=os.getenv("DUBX_TRANSLATION_MODEL", "gpt-4o-mini"),
                        key_configured=key_configured,
                    )
                ],
            },
            "text_to_speech": {
                "selected": "openai-compatible",
                "options": [
                    _hosted_provider(
                        "voice generation",
                        model=os.getenv("DUBX_TTS_MODEL", "tts-1"),
                        key_configured=key_configured,
                    )
                ],
            },
            "adaptation": {
                "selected": "openai-compatible",
                "options": [
                    _hosted_provider(
                        "dialogue adaptation",
                        model=os.getenv(
                            "DUBX_ADAPTATION_MODEL",
                            os.getenv("DUBX_TRANSLATION_MODEL", "gpt-4o-mini"),
                        ),
                        key_configured=key_configured,
                    )
                ],
            },
        },
        "language_catalog": list_languages(),
        "checks": {"credentials_exposed": False, "live_provider_requests_made": False},
    }
}
