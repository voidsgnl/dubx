"""Report provider configuration and locally verifiable capabilities."""

import importlib.util
import os
import shutil
from pathlib import Path

from core.languages import list_languages


def _argos_pairs() -> list[dict[str, str]]:
    if importlib.util.find_spec("argostranslate") is None:
        return []
    try:
        import argostranslate.translate

        installed = argostranslate.translate.get_installed_languages()
        pairs = []
        for source in installed:
            for target in installed:
                if source.code != target.code and source.get_translation(target) is not None:
                    pairs.append(
                        {"source_language": source.code, "target_language": target.code}
                    )
        return sorted(pairs, key=lambda pair: (pair["source_language"], pair["target_language"]))
    except (ImportError, OSError, RuntimeError):
        return []


def _piper_voices() -> list[str]:
    root = Path(os.getenv("DUBX_PIPER_VOICES", "models/voices/piper")).expanduser().resolve()
    if not root.is_dir():
        return []
    voices = []
    for model in sorted(root.glob("*.onnx")):
        config = Path(f"{model}.json").resolve()
        if model.resolve().is_relative_to(root) and config.is_relative_to(root) and config.is_file():
            voices.append(model.stem)
    return voices


def get_provider_readiness() -> dict[str, object]:
    """Inspect environment and optional dependencies without making provider requests."""
    key_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    speech_selected = os.getenv("DUBX_SPEECH_PROVIDER", "faster-whisper").strip().lower()
    translation_selected = os.getenv("DUBX_TRANSLATION_PROVIDER", "argos").strip().lower()
    tts_selected = os.getenv("DUBX_TTS_PROVIDER", "piper").strip().lower()

    faster_whisper_installed = importlib.util.find_spec("faster_whisper") is not None
    speech = [
        {
            "id": "faster-whisper", "name": "Faster-Whisper",
            "status": "ready" if faster_whisper_installed else "dependency_missing",
            "selected": speech_selected == "faster-whisper",
            "model": os.getenv("DUBX_WHISPER_MODEL", "small"),
            "detail": "Local CPU transcription; model loads on first use."
            if faster_whisper_installed else "Install the optional speech extra to enable local transcription.",
            "language_support": "model_dependent",
        },
        {
            "id": "openai-compatible", "name": "OpenAI-compatible speech API",
            "status": "configured" if key_configured else "needs_credentials",
            "selected": speech_selected in {"openai", "openai-compatible"},
            "model": os.getenv("DUBX_TRANSCRIPTION_MODEL", "whisper-1"),
            "detail": "Credentials configured; connectivity is checked when used."
            if key_configured else "Set OPENAI_API_KEY to enable hosted transcription.",
            "language_support": "provider_dependent",
        },
    ]

    pairs = _argos_pairs()
    argos_installed = importlib.util.find_spec("argostranslate") is not None
    translation = [
        {
            "id": "argos", "name": "Argos Translate",
            "status": "ready" if pairs else "no_language_pairs" if argos_installed else "dependency_missing",
            "selected": translation_selected == "argos",
            "detail": f"{len(pairs)} installed language routes." if pairs
            else "Install Argos Translate and the required language packages.",
            "language_pairs": pairs, "language_support": "installed_pairs",
        },
        {
            "id": "openai-compatible", "name": "OpenAI-compatible translation API",
            "status": "configured" if key_configured else "needs_credentials",
            "selected": translation_selected in {"openai", "openai-compatible"},
            "model": os.getenv("DUBX_TRANSLATION_MODEL", "gpt-4o-mini"),
            "detail": "Language-pair support is determined by the hosted provider."
            if key_configured else "Set OPENAI_API_KEY to enable hosted translation.",
            "language_pairs": [], "language_support": "provider_dependent",
        },
    ]

    piper_installed = shutil.which(os.getenv("DUBX_PIPER_EXECUTABLE", "piper")) is not None
    local_voices = _piper_voices()
    hosted_voices = [
        item.strip() for item in os.getenv(
            "DUBX_TTS_VOICES", "alloy,ash,coral,echo,fable,onyx,nova,sage,shimmer"
        ).split(",") if item.strip()
    ]
    tts = [
        {
            "id": "piper", "name": "Piper (local)",
            "status": "ready" if piper_installed and local_voices
            else "voices_missing" if piper_installed else "dependency_missing",
            "selected": tts_selected == "piper",
            "detail": f"{len(local_voices)} installed local voices."
            if piper_installed and local_voices
            else "Piper is installed; add an ONNX voice and matching JSON config."
            if piper_installed else "Install the Piper CLI to use local voice synthesis.",
            "voices": local_voices, "language_support": "voice_dependent",
        },
        {
            "id": "openai-compatible", "name": "OpenAI-compatible voice API",
            "status": "configured" if key_configured else "needs_credentials",
            "selected": tts_selected in {"openai", "openai-compatible"},
            "model": os.getenv("DUBX_TTS_MODEL", "tts-1"),
            "detail": f"{len(hosted_voices)} configured voice IDs."
            if key_configured else "Set OPENAI_API_KEY to enable hosted voice synthesis.",
            "voices": hosted_voices, "language_support": "provider_dependent",
        },
    ]

    return {
        "providers": {
            "speech": {"selected": speech_selected, "options": speech},
            "translation": {"selected": translation_selected, "options": translation},
            "text_to_speech": {"selected": tts_selected, "options": tts},
            "adaptation": {
                "name": "Ollama dialogue adaptation", "status": "optional",
                "model": os.getenv("DUBX_OLLAMA_MODEL", "qwen2.5:3b"),
                "endpoint": os.getenv("DUBX_OLLAMA_URL", "http://127.0.0.1:11434"),
                "detail": "Optional local service; connectivity is not probed.",
            },
        },
        "language_catalog": list_languages(),
        "checks": {"credentials_exposed": False, "live_provider_requests_made": False},
    }
