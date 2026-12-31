"""Render a final dubbed MP4 from an immutable audio mix."""
from __future__ import annotations
import asyncio, json, math, os, shutil, uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
from engines.audio.mixer import AudioMixError, get_audio_mix, get_audio_mix_file
from engines.media.audio import AudioExtractionError, _find_source
from engines.media.service import MediaImportError, _probe_media
from engines.media.settings import DubbingSettingsError, get_dubbing_settings

class RenderError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message); self.status_code = status_code

class RenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mix_id: str = Field(min_length=36, max_length=36)
    profile: Literal["mp4_h264"] = "mp4_h264"
    video_crf: int = Field(default=20, ge=16, le=28)
    preset: Literal["ultrafast","veryfast","faster","fast","medium","slow"] = "medium"
    audio_bitrate: Literal["128k","192k","256k","320k"] = "192k"

RENDER_TIMEOUT_SECONDS = 3600

def _root(project: Path) -> Path:
    root=(project/"artifacts"/"exports").resolve()
    if not root.is_relative_to(project.resolve()): raise RenderError("Invalid export artifact path.",400)
    return root

def _uuid(value: str, label: str) -> str:
    try: canonical=str(uuid.UUID(value))
    except (ValueError,AttributeError) as exc: raise RenderError(f"Invalid {label} identifier.",400) from exc
    if canonical != value: raise RenderError(f"Invalid {label} identifier.",400)
    return canonical

async def _probe(path: Path) -> dict[str,Any]:
    try: return await _probe_media(path)
    except MediaImportError as exc: raise RenderError(str(exc),exc.status_code) from exc

async def _ffmpeg(args: list[str]) -> None:
    name=os.getenv("DUBX_FFMPEG_EXECUTABLE","ffmpeg"); exe=shutil.which(name)
    if exe is None: raise RenderError("FFmpeg is not installed or not on PATH.",503)
    try:
        proc=await asyncio.create_subprocess_exec(exe,*args,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE)
    except OSError as exc: raise RenderError(f"Could not start FFmpeg: {exc}",503) from exc
    try: _,stderr=await asyncio.wait_for(proc.communicate(),timeout=RENDER_TIMEOUT_SECONDS)
    except TimeoutError as exc: raise RenderError("Final video rendering timed out.",504) from exc
    finally:
        if proc.returncode is None: proc.kill(); await proc.wait()
    if proc.returncode:
        lines=stderr.decode("utf-8",errors="replace").strip().splitlines()
        raise RenderError("FFmpeg could not render the dubbed video: "+(lines[-1] if lines else "unknown error"))

async def create_render(media_id: str, request: RenderRequest) -> dict[str,object]:
    _uuid(request.mix_id,"audio mix")
    try: settings=get_dubbing_settings(media_id)
    except DubbingSettingsError as exc: raise RenderError(str(exc),exc.status_code) from exc
    if settings.get("lip_sync_enabled") is True:
        raise RenderError("AI lip-sync is enabled, but synchronized-video rendering is not available yet. Disable lip-sync to create a standard dub.",501)
    try: project,source=_find_source(media_id)
    except AudioExtractionError as exc: raise RenderError(str(exc),exc.status_code) from exc
    try:
        mix=get_audio_mix(media_id,request.mix_id); audio=get_audio_mix_file(media_id,request.mix_id)
    except AudioMixError as exc: raise RenderError(str(exc),exc.status_code) from exc
    if mix.get("media_id") != media_id: raise RenderError("The selected audio mix belongs to a different project.",404)
    meta=await _probe(source); streams=meta.get("streams",[])
    vids=[s for s in streams if s.get("codec_type")=="video"]
    if len(vids)!=1: raise RenderError("Source media must contain exactly one video stream.",422)
    video=vids[0]
    if not video.get("width") or not video.get("height"): raise RenderError("Source video dimensions could not be determined.",422)
    try:
        duration=float(meta.get("format",{}).get("duration",0) or 0); mix_duration=float(mix.get("duration_seconds",0))
    except (TypeError,ValueError) as exc: raise RenderError("Source or mixed-audio duration is invalid.",422) from exc
    if not all(math.isfinite(x) and x>0 for x in (duration,mix_duration)): raise RenderError("Source or mixed-audio duration is invalid.",422)
    if abs(duration-mix_duration)>0.5: raise RenderError("Mixed audio duration must match source video within 0.5 seconds.",422)
    rid=str(uuid.uuid4()); root=_root(project); root.mkdir(parents=True,exist_ok=True)
    temp=root/f".{rid}.partial"; dest=root/rid; temp.mkdir(); output=temp/"dubbed.mp4"
    args=["-hide_banner","-nostdin","-y","-v","error","-protocol_whitelist","file","-i",str(source),"-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset",request.preset,"-crf",str(request.video_crf),"-pix_fmt","yuv420p","-c:a","aac","-b:a",request.audio_bitrate,"-movflags","+faststart","-t",f"{duration:.6f}","-f","mp4",str(output)]
    try:
        await _ffmpeg(args); result=await _probe(output); outs=result.get("streams",[])
        ov=[s for s in outs if s.get("codec_type")=="video"]; oa=[s for s in outs if s.get("codec_type")=="audio"]
        if len(ov)!=1 or len(oa)!=1: raise RenderError("Export must contain exactly one video and one dubbed audio stream.",500)
        if (ov[0].get("width"),ov[0].get("height"))!=(video.get("width"),video.get("height")): raise RenderError("Export dimensions differ from source video.",500)
        out_duration=float(result.get("format",{}).get("duration",0) or 0)
        if not math.isfinite(out_duration) or abs(out_duration-duration)>0.5: raise RenderError("Export duration differs from source video.",500)
        manifest={"render_id":rid,"media_id":media_id,"mix_id":request.mix_id,"profile":request.profile,"status":"completed","file":"dubbed.mp4","duration_seconds":out_duration,"width":ov[0].get("width"),"height":ov[0].get("height"),"video_codec":ov[0].get("codec_name"),"audio_codec":oa[0].get("codec_name"),"video_frame_rate":ov[0].get("avg_frame_rate"),"settings":request.model_dump(mode="json"),"created_at":datetime.now(UTC).isoformat(),"warnings":mix.get("warnings",[])}
        (temp/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); temp.replace(dest)
    except BaseException: shutil.rmtree(temp,ignore_errors=True); raise
    return {**manifest,"artifact_directory":str(dest)}

def get_render(media_id: str, render_id: str) -> dict[str,object]:
    rid=_uuid(render_id,"render")
    try: project,_=_find_source(media_id)
    except AudioExtractionError as exc: raise RenderError(str(exc),exc.status_code) from exc
    root=_root(project); manifest_path=(root/rid/"manifest.json").resolve()
    if not manifest_path.is_relative_to(root) or not manifest_path.is_file(): raise RenderError("Export not found.",404)
    try: data=json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError,ValueError) as exc: raise RenderError("Stored export manifest is unreadable.",500) from exc
    if not isinstance(data,dict) or data.get("media_id")!=media_id or data.get("render_id")!=rid: raise RenderError("Stored export metadata is invalid.",500)
    return {**data,"artifact_directory":str(manifest_path.parent)}

def get_render_file(media_id: str, render_id: str) -> Path:
    item=get_render(media_id,render_id); directory=Path(str(item["artifact_directory"])).resolve()
    path=(directory/"dubbed.mp4").resolve()
    if not path.is_relative_to(directory) or not path.is_file(): raise RenderError("Export video was not found.",404)
    return path

def list_renders(media_id: str) -> list[dict[str,object]]:
    try: project,_=_find_source(media_id)
    except AudioExtractionError as exc: raise RenderError(str(exc),exc.status_code) from exc
    root=_root(project)
    if not root.is_dir(): return []
    results=[]
    for path in sorted(root.glob("*/manifest.json")):
        try: item=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError): continue
        if isinstance(item,dict) and item.get("media_id")==media_id: results.append(item)
    return results
