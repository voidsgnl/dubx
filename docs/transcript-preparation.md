# Subtitle-first transcript preparation

DUBX exposes a single preparation operation that chooses the least expensive valid source for dialogue text.

## API

`POST /api/v1/media/{media_id}/transcript/prepare`

Optional query parameters:

- `subtitle_id`: explicitly select one imported subtitle track.
- `language`: requested transcription language when speech recognition is used.

## Selection behavior

1. With an explicit `subtitle_id`, DUBX creates a transcript from that track. An unavailable or empty track returns an error.
2. With exactly one imported track containing cues, DUBX uses it automatically.
3. With multiple usable tracks, DUBX returns HTTP 409 and includes `available_subtitles` so the user can choose. Tracks are never silently merged or arbitrarily selected.
4. With no usable subtitle track, DUBX uses the configured speech-recognition provider. Prepared speech audio must already exist, as with the existing transcription endpoint.

The response includes `preparation_source`, `selected_subtitle`, and `transcription_requested` so the Studio can explain which path was used.

Subtitle-derived transcript revisions retain their existing source and cue provenance. This operation does not modify source media, subtitle files, or earlier transcript revisions. Subtitle text remains subject to audio review; it is not treated as verified speech.
