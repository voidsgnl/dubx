import pytest

from core.languages import get_language, list_languages, normalize_language_code


def test_catalog_contains_repository_language_folders() -> None:
    assert {item["code"] for item in list_languages()} == {"en", "es", "fr", "ny", "pt", "sw"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("EN", "en"),
        ("en-US", "en"),
        ("pt_BR", "pt"),
        ("Chichewa", "ny"),
        ("Kiswahili", "sw"),
        ("English", "en"),
        ("Japanese", "ja"),
    ],
)
def test_normalize_language_code(value: str, expected: str) -> None:
    assert normalize_language_code(value) == expected


@pytest.mark.parametrize("value", ["", "english-us-extra-tag", "123", "e"])
def test_reject_invalid_language_code(value: str) -> None:
    with pytest.raises(ValueError):
        normalize_language_code(value)


def test_catalog_lookup_accepts_language_alias() -> None:
    assert get_language("Chichewa")["code"] == "ny"
