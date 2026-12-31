# Final video rendering

The first export path creates a standard dubbed MP4 when the project's lip-sync setting is OFF.

- `POST /api/v1/media/{media_id}/mixes/{mix_id}/render` with `{"mix_id":"<uuid>","profile":"mp4_h264","video_crf":20,"preset":"medium","audio_bitrate":"192k"}`.
- `GET /api/v1/media/{media_id}/exports` lists exports.
- `GET /api/v1/media/{media_id}/exports/{render_id}` returns metadata.
- `GET /api/v1/media/{media_id}/exports/{render_id}/video` streams the MP4.

The profile encodes H.264/yuv420p video and AAC audio, retaining source dimensions and frame rate. FFprobe validates stream count, dimensions, and duration before an immutable export is committed under `artifacts/exports/<render_id>/`.

If `lip_sync_enabled` is true, rendering returns HTTP 501. This prevents silently ignoring the selected mode before the concrete MuseTalk synchronization pipeline exists. Rendering is synchronous with a one-hour timeout; job progress, cancellation, extra profiles, subtitles, and synchronized-video rendering remain outstanding.
