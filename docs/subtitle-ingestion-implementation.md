# External subtitle import — implementation notes

DUBX accepts external SRT, WebVTT, ASS and SSA subtitle files through the media API. Parsing is dependency-free and runs locally.

## API

`POST /api/v1/media/{media_id}/subtitles/import`

Multipart fields: `file` (subtitle file) and optional `language` query parameter (2–16 character language code). Files are limited to 20 MiB and accept UTF-8 or UTF-16 input.

The response contains normalized cue IDs, start/end seconds, plain dialogue text, optional WebVTT cue settings, source format, language and import identity.

## Storage and preservation

- Original bytes are stored under `source/subtitles/` and are not modified.
- Normalized cue JSON is stored separately under `artifacts/subtitles/`.
- Each import gets a unique ID; re-importing never overwrites an earlier source or artifact.
- Cue order and timestamps are preserved; overlapping cues are allowed.
- SRT/ASS formatting markup is reduced to readable text; WebVTT cue settings are retained.

## Boundaries

This milestone covers external subtitle files only. Embedded stream discovery/extraction, audio alignment, cue editing, subtitle-derived transcript revisions and Studio controls remain follow-up work. Imported cues are not treated as verified speech recognition.
