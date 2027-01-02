from fastapi.testclient import TestClient

from apps.api.main import app


def test_language_catalog_api_lists_supported_starter_languages() -> None:
    response = TestClient(app).get("/api/v1/languages")

    assert response.status_code == 200
    assert {item["code"] for item in response.json()["languages"]} == {
        "en", "es", "fr", "ny", "pt", "sw"
    }


def test_language_catalog_api_resolves_language_alias() -> None:
    response = TestClient(app).get("/api/v1/languages/Chichewa")

    assert response.status_code == 200
    assert response.json()["code"] == "ny"


def test_language_catalog_api_reports_unknown_language() -> None:
    response = TestClient(app).get("/api/v1/languages/zz")

    assert response.status_code == 404
