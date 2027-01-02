"""Provider contract for hosted translation adapters."""

from typing import Protocol


class TranslationProvider(Protocol):
    name: str

    def translate(self, text: str, *, source_language: str, target_language: str) -> str: ...
