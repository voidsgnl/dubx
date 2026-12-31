"""Final video rendering and export API routes."""
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse
from engines.rendering.renderer import RenderError,RenderRequest,create_render,get_render,get_render_file,list_renders
router=APIRouter(prefix="/media",tags=["rendering"])

@router.post("/{media_id}/mixes/{mix_id}/render",status_code=status.HTTP_201_CREATED,summary="Render a final dubbed video from an audio mix")
async def render_media_export(media_id: str,mix_id: str,request: RenderRequest)->dict[str,object]:
    if request.mix_id!=mix_id: raise HTTPException(status_code=422,detail="Path mix_id and request mix_id must match.")
    try: return await create_render(media_id,request)
    except RenderError as exc: raise HTTPException(status_code=exc.status_code,detail=str(exc)) from exc

@router.get("/{media_id}/exports",summary="List final video exports")
def list_media_exports(media_id: str)->list[dict[str,object]]:
    try: return list_renders(media_id)
    except RenderError as exc: raise HTTPException(status_code=exc.status_code,detail=str(exc)) from exc

@router.get("/{media_id}/exports/{render_id}",summary="Get export metadata")
def get_media_export(media_id: str,render_id: str)->dict[str,object]:
    try: return get_render(media_id,render_id)
    except RenderError as exc: raise HTTPException(status_code=exc.status_code,detail=str(exc)) from exc

@router.get("/{media_id}/exports/{render_id}/video",summary="Download the dubbed video")
def get_media_export_video(media_id: str,render_id: str)->FileResponse:
    try:
        path=get_render_file(media_id,render_id)
        return FileResponse(path,media_type="video/mp4",filename=path.name)
    except RenderError as exc: raise HTTPException(status_code=exc.status_code,detail=str(exc)) from exc
