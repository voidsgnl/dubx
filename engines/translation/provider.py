"""Translation provider contract and local Argos Translate adapter."""

from typing import Protocol


class TranslationProvider(Protocol):
    name: str

    def translate(self, text: str, *, source_language: str, target_language: str) -> str: ...


class ArgosTranslationProvider:
    """Offline translation through installed Argos Translate language packages."""

    name = "argos"

    def __init__(self) -> None:
        self._languages = None

    def _get_languages(self):
        if self._languages is None:
            try:
                import argostranslate.translate
            except ImportError as exc:
                raise RuntimeError(
                    "Local translation is not installed. Install it with "
                    "uv sync --extra translation."
                ) from exc
            self._languages = argostranslate.translate.get_installed_languages()
        return self._languages

    def translate(self, text: str, *, source_language: str, target_language: str) -> str:
        languages = self._get_languages()
        source = next((item for item in languages if item.code == source_language), None)
        target = next((item for item in languages if item.code == target_language), None)
        if source is None or target is None:
            raise RuntimeError(
                f"Language package unavailable for {source_language!r} → {target_language!r}. "
                "Install the matching Argos Translate language packages first."
            )
        translation = source.get_translation(target)
        if translation is None:
            raise RuntimeError(
                f"No installed translation route from {source_language!r} "
                f"to {target_language!r}."
            )
        translated = translation.translate(text)
        if not translated or not translated.strip():
            raise RuntimeError("The translation provider returned empty text.")
        return translated.strip()
