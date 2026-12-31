import json,shutil,subprocess,uuid,wave
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from apps.api.main import app
pytestmark=pytest.mark.skipif(not(shutil.which("ffmpeg") and shutil.which("ffprobe")),reason="FFmpeg and FFprobe are required")

def _project(root:Path,lip_sync:bool=False)->tuple[str,str]:
    mid=str(uuid.uuid4()); project=root/mid; source=project/"source"/"original.mp4"; source.parent.mkdir(parents=True)
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=96x64:r=25:d=2","-f","lavfi","-i","sine=frequency=220:duration=2","-shortest","-c:v","mpeg4","-c:a","aac",str(source)],check=True)
    settings=project/"settings"; settings.mkdir(); (settings/"dubbing.json").write_text(json.dumps({"lip_sync_enabled":lip_sync}),encoding="utf-8")
    vid=str(uuid.uuid4()); folder=project/"artifacts"/"voice"/vid; folder.mkdir(parents=True)
    with wave.open(str(folder/"segment_00000.wav"),"wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000); wav.writeframes(b"\x00\x00"*8000)
    (folder/"manifest.json").write_text(json.dumps({"media_id":mid,"voice_revision_id":vid,"segments":[{"start":0.4,"end":1.4,"audio_file":"segment_00000.wav","duration_seconds":0.5,"speaker_id":"speaker_001"}]}),encoding="utf-8")
    return mid,vid

def _mix(client:TestClient,mid:str,vid:str)->str:
    response=client.post(f"/api/v1/media/{mid}/voices/{vid}/mix",json={"background_mode":"original","ducking_strength":"strong"})
    assert response.status_code==201,response.text
    return response.json()["mix_id"]

def test_standard_render_and_export_history(tmp_path:Path,monkeypatch)->None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT",str(tmp_path)); mid,vid=_project(tmp_path); client=TestClient(app); mix_id=_mix(client,mid,vid)
    response=client.post(f"/api/v1/media/{mid}/mixes/{mix_id}/render",json={"mix_id":mix_id,"preset":"ultrafast"})
    assert response.status_code==201,response.text
    data=response.json(); assert data["status"]=="completed"; assert (data["width"],data["height"])==(96,64)
    assert data["video_codec"]=="h264" and data["audio_codec"]=="aac"
    download=client.get(f"/api/v1/media/{mid}/exports/{data['render_id']}/video")
    assert download.status_code==200 and download.headers["content-type"]=="video/mp4" and len(download.content)>100
    history=client.get(f"/api/v1/media/{mid}/exports")
    assert history.status_code==200 and [x["render_id"] for x in history.json()]==[data["render_id"]]

def test_lip_sync_mode_does_not_silently_fallback(tmp_path:Path,monkeypatch)->None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT",str(tmp_path)); mid,vid=_project(tmp_path,True); client=TestClient(app); mix_id=_mix(client,mid,vid)
    response=client.post(f"/api/v1/media/{mid}/mixes/{mix_id}/render",json={"mix_id":mix_id})
    assert response.status_code==501 and "lip-sync" in response.json()["detail"].lower()

def test_render_rejects_mismatched_mix_ids(tmp_path:Path,monkeypatch)->None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT",str(tmp_path)); mid,vid=_project(tmp_path); client=TestClient(app); mix_id=_mix(client,mid,vid)
    response=client.post(f"/api/v1/media/{mid}/mixes/{mix_id}/render",json={"mix_id":str(uuid.uuid4())})
    assert response.status_code==422
