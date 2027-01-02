from fastapi.testclient import TestClient

from apps.api.main import app


def test_studio_shell_and_assets_are_served():
    client = TestClient(app)

    page = client.get("/")
    assert page.status_code == 200
    assert "DUBX Studio" in page.text

    stylesheet = client.get("/studio.css")
    assert stylesheet.status_code == 200
    assert ".app-shell" in stylesheet.text

    script = client.get("/studio.js")
    assert script.status_code == 200
    assert "loadProjects" in script.text
