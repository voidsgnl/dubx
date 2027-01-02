"""Language-code normalization and the DUBX starter language catalog."""

import json
import re
from functools import lru_cache
from pathlib import Path

_LANGUAGE_TAG = re.compile(r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*$")
_ALIASES = {
    "chichewa": "ny",
    "chewa": "ny",
    "kiswahili": "sw",
    "english": "en",
    "spanish": "es",
    "french": "fr",
    "portuguese": "pt",
    "swahili": "sw",
    "german": "de",
    "italian": "it",
    "japanese": "ja",
    "chinese": "zh",
    "arabic": "ar",
    "hindi": "hi",
    "korean": "ko",
    "dutch": "nl",
    "russian": "ru",
    "ukrainian": "uk",
    "polish": "pl",
    "turkish": "tr",
    "vietnamese": "vi",
    "thai": "th",
    "indonesian": "id",
    "danish": "da",
    "finnish": "fi",
    "norwegian": "no",
    "swedish": "sv",
    "greek": "el",
    "hebrew": "he",
    "czech": "cs",
    "romanian": "ro",
    "hungarian": "hu",
}
_CATALOG_PATH = Path(__file__).resolve().parents[1] / "languages" / "registry" / "catalog.json"


def normalize_language_code(value: str) -> str:
    """Normalize ISO 639 language codes and common BCP-47 tags to base codes.

    Translation engines such as Argos use base language codes. Region/script
    subtags are therefore intentionally removed at the provider boundary.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Language code is required.")
    raw = value.strip()
    alias = _ALIASES.get(raw.casefold())
    if alias:
        return alias
    if not _LANGUAGE_TAG.fullmatch(raw):
        raise ValueError("Use a valid ISO language code or BCP-47 language tag.")
    return raw.replace("_", "-").split("-", 1)[0].casefold()


@lru_cache(maxsize=1)
def list_languages() -> list[dict[str, str]]:
    data = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    return data["languages"]


def get_language(value: str) -> dict[str, str] | None:
    try:
        code = normalize_language_code(value)
    except ValueError:
        return None
    return next((item for item in list_languages() if item["code"] == code), None)
