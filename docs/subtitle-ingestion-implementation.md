# Subtitle ingestion — implementation notes

DUBX supports external subtitle import and embedded subtitle stream inspection/extraction. All parsing and media operations run locally through Python, FFprobe and FFmpeg; no AI models are required.

## External subtitle import

`POST /api/v1/media/{media_id}/subtitles/import`

Multipart field: `file`. Optional `language` query parameter (2–16 characters). Supported extensions: SRT, WebVTT, ASS and SSA. Files are limited to 20 MiB and accept UTF-8 or UTF-16.

The API returns normalized cue IDs, start/end seconds, readable dialogue text, optional WebVTT cue settings, source format, language and import identity.

## Embedded subtitle discovery

`GET /api/v1/media/{media_id}/subtitles/embedded`

FFprobe lists each embedded subtitle stream with its absolute FFmpeg stream index, codec, language/title tags (when present), extractability and normalized output format.

Text codecs currently supported for extraction: SubRip, ASS, SSA, WebVTT and MP4 timed text (`mov_text`). Bitmap subtitle codecs (for example PGS/VobSub) are listed but marked non-extractable; they are not silently treated as dialogue text.

## Embedded extraction

`POST /api/v1/media/{media_id}/subtitles/embedded/{stream_index}/extract`

The endpoint validates the stream index against the selected media, rejects unsupported/image-based streams, invokes FFmpeg without a shell, parses the extracted subtitle cues, and stores both the extracted subtitle source and normalized JSON artifact. The original video is never modified.

## Storage and preservation

- Original external uploads and extracted subtitle files are stored separately under `source/subtitles/`.
- Normalized cue JSON is stored under `artifacts/subtitles/`.
- Each import/extraction receives a unique ID; previous sources and artifacts are not overwritten.
- Cue order and timestamps are preserved; overlapping cues are allowed.
- ASS styling is reduced to readable text in the normalized cue view.

## Subtitle-derived transcript revisions

- `GET /api/v1/media/{media_id}/subtitles` lists external and embedded subtitle imports.
- `POST /api/v1/media/{media_id}/subtitles/{subtitle_id}/transcript` creates a new immutable transcript revision from the selected import.
- Each transcript stores track-level `source_kind` and `source_subtitle_id`; each derived segment stores `source_kind`, `source_subtitle_id` and `source_cue_id`.
- The original subtitle artifact and source bytes are never modified.
- Editing a transcript creates a child revision. Cue provenance is retained only for segments whose timing and text are unchanged; client-supplied provenance is not trusted.
- The transcript revision uses the imported media duration and rejects cues extending more than 0.5 seconds beyond it.

## Audio alignment diagnostics

`POST /api/v1/media/{media_id}/transcripts/{transcript_id}/alignment`

The endpoint compares subtitle cue windows with the locally extracted `artifacts/audio/speech.wav`. It reads 16-bit PCM samples in 100 ms windows and calculates RMS activity using a conservative adaptive threshold. The report flags:
- Cue intervals with little or limited audio activity.
- Long gaps between cues that contain audio activity (possible missing subtitle dialogue).
- Overlapping subtitle cues.

Reports are written as separate JSON artifacts under `artifacts/alignments/`; transcript revisions and source subtitle files are not changed. The report explicitly sets `speech_verified` to false.

This is a lightweight signal-level heuristic, not speech recognition or semantic alignment. Music, sound effects and noise can trigger activity; quiet speech or timing offsets can look like low activity. It does not yet estimate exact lead/lag offsets or determine whether detected audio contains dialogue.

## Boundaries

Subtitle-derived transcripts are candidates for dialogue, not verified speech. The current signal-level alignment diagnostics are implemented, but speech verification, precise lead/lag estimation, interactive review controls and automatic fallback transcription for uncovered intervals remain follow-up work. Runtime tests and FFmpeg integration verification remain pending.
