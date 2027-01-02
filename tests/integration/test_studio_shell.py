from fastapi.testclient import TestClient

from apps.api.main import app


def test_studio_shell_and_assets_are_served():
    client = TestClient(app)

    page = client.get("/")
    assert page.status_code == 200
    assert "DUBX Studio" in page.text
    assert 'id="view-home"' in page.text
    assert 'id="view-studio"' in page.text
    assert 'id="source-video"' in page.text
    assert 'id="project-list"' in page.text
    assert 'id="edit-dialogue"' in page.text
    assert 'id="save-transcript-revision"' in page.text
    assert 'id="save-translation-revision"' in page.text
    assert "Recent projects" in page.text
    assert "Recently imported" in page.text
    assert "Dashboard" not in page.text
    assert 'data-view="subtitles"' in page.text
    assert 'data-view="voices"' in page.text
    assert 'id="generate-voices"' in page.text
    assert 'id="create-audio-mix"' in page.text
    assert 'id="render-export"' in page.text
    assert 'id="processing-jobs"' in page.text
    assert "applied to every dialogue speaker" in page.text
    assert 'id="target-language"' in page.text
    assert "Chichewa" in page.text

    stylesheet = client.get("/studio.css")
    assert stylesheet.status_code == 200
    assert ".app-shell" in stylesheet.text
    assert ".studio-layout" in stylesheet.text
    assert "#source-video" in stylesheet.text
    assert ".welcome-hero" in stylesheet.text
    assert ".recent-item:focus-visible" in stylesheet.text
    assert "prefers-reduced-motion" in stylesheet.text
    assert "border-radius:16px" in stylesheet.text

    script = client.get("/studio.js")
    assert script.status_code == 200
    assert "loadAll" in script.text
    assert "loadLanguageCatalog" in script.text
    assert 'api("/languages")' in script.text
    assert "language.native_name" in script.text
    assert "Promise.allSettled(projects.map" in script.text
    assert 'row.addEventListener("click",()=>openProject(a.project_id,a.media_id))' in script.text
    assert "aria-current" in script.text
    assert 'progress.removeAttribute("value")' in script.text
    assert "dubx:lastProject" in script.text
    assert "/media/" in script.text
    assert "/source" in script.text
    assert "source-video" in script.text
    assert "renderDialogue" in script.text
    assert "/revisions" in script.text
    assert "readTranscriptEditor" in script.text
    assert 'submitAndWatchJob(mid,"voice-generation/"+tid' in script.text
    assert 'submitAndWatchJob(mid,"mix/"+revision' in script.text
    assert 'submitAndWatchJob(mid,"render/"+mixId' in script.text
    assert "mix-preview" in script.text
    assert "v.segment_count" in script.text

    assert 'id="diarize-transcript"' in page.text
    assert 'id="analyze-alignment"' in page.text
    assert 'id="preview-offset"' in page.text
    assert 'id="apply-offset"' in page.text
    assert 'id="alignment-report"' in page.text
    assert 'id="voice-revisions"' in page.text

    assert "/alignment/offset-preview" in script.text
    assert "/alignment/offset" in script.text
    assert "/diarize" in script.text
    assert '"/segments/"+index+"/fit"' in script.text
    assert "Regenerate take" in script.text
    assert "Fit timing" in script.text
