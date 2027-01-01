# Subtitle ingestion and dialogue alignment

## Product decision

Subtitle ingestion is a first-class DUBX workflow, not an optional convenience. When a usable subtitle track is supplied or found inside the source container, DUBX should use it as the initial dialogue-text source before requesting speech transcription from an AI provider.

Subtitles reduce avoidable transcription requests and give users a fast path into translation, adaptation, voice generation, and timeline review. They are not assumed to be a perfect transcript or authoritative timing source.

## Supported inputs

The planned ingestion layer should accept:

- External subtitle files: SRT (`.srt`), WebVTT (`.vtt`), and ASS/SSA (`.ass`, `.ssa`).
- Embedded subtitle streams in supported media containers, discovered and extracted with FFprobe/FFmpeg.
- Multiple tracks and languages, with explicit user selection when more than one plausible source track exists.

Preserve source format, language metadata when available, track identity, styling where practical, and original cue timing. Normalize imported cues into a provider-independent internal representation without modifying the original subtitle file or source video.

## Workflow and responsibility split

1. **Media inspection — SYS:** FFprobe inventories video, audio, and subtitle streams and reports language/title metadata.
2. **Subtitle discovery/import — SYS:** Detect embedded tracks and accept external files. Present available tracks for user selection; do not silently choose between conflicting candidates.
3. **Parsing and normalization — SYS:** Parse cues, timestamps, text, speaker labels where explicitly present, and formatting. Retain source cue IDs and provenance.
4. **Audio preparation — SYS:** Extract the source audio and compute lightweight audio measurements/voice-activity regions where useful.
5. **Subtitle/audio alignment — SYS + optional AI API:** Compare cue timing with detected speech activity and audio boundaries. Deterministic timing checks are local; an AI alignment/transcription provider may be called only for uncertain or mismatched regions.
6. **Transcript creation — SYS:** Convert accepted cues into an immutable transcript revision, preserving cue-to-segment provenance and timestamps. Clearly mark imported subtitle text as subtitle-derived, not independently verified speech recognition.
7. **Target-language translation — AI API or configured translation provider:** Translate/adapt the accepted source dialogue while retaining segment identity and timing. Human editing remains available.
8. **Voice generation and downstream dubbing — configured provider/engine:** Continue through the existing voice, timing, lip-sync, mixing, and rendering stages.

## When transcription is needed

Use the following decision order:

- **Usable subtitles supplied:** Parse and validate them first. Do not run full-movie transcription by default.
- **Subtitles cover only part of the dialogue:** Transcribe only uncovered or flagged intervals when the user enables automatic completion.
- **Subtitle/audio mismatch:** Flag the affected intervals for review and optionally send only those intervals to a transcription/alignment API.
- **No subtitles:** Use the configured speech-to-text provider for transcription.
- **Multiple or conflicting tracks:** Ask the user to choose a track or explicitly select a policy; do not merge them blindly.
- **Non-dialogue captions, forced captions, signs, or descriptive captions:** Preserve track kind where known and let the user decide whether it belongs in the dubbing script.

A subtitle cue is not proof that the corresponding words were spoken exactly as written. Subtitles may paraphrase, omit overlapping speech, omit background dialogue, be mistimed, or represent on-screen text rather than speech. Alignment checks and review status must make these limitations visible.

## Data and revision rules

- Keep imported subtitle files immutable under the project's source/import area.
- Store normalized cues and transcript revisions as generated project artifacts.
- Preserve source language, selected track, file/stream provenance, cue IDs, original timestamps, and any applied timing offsets.
- Do not silently rewrite subtitle timing to match detected speech.
- Store alignment findings and confidence separately from the original cue data.
- Editing imported dialogue creates a new immutable transcript revision; it does not mutate the original subtitle file or prior transcript.
- Translation segments retain a stable link to their source cue/transcript segment.
- Re-running import or alignment must create a new revision or explicitly replace only a derived artifact, never overwrite user edits.

## Cost and privacy behavior

Subtitle parsing, stream discovery, normalization, storage, basic timing checks, and timeline management are local SYS responsibilities and require no AI model. API calls should be limited to operations that genuinely need language understanding or uncertain speech recovery. Before media or subtitle text is sent to a provider, DUBX must use the configured provider and respect the project's data-sharing settings. Provider usage should be attributable to the affected segments so users can understand why a call was made.

## Implementation boundary

This document records the approved product workflow. External SRT, WebVTT, ASS and SSA parsing and import are now implemented in the API; runtime verification is pending. Embedded-stream extraction, subtitle/audio alignment, subtitle-derived transcript creation, and Studio controls remain unimplemented. Initial implementation should cover SRT, WebVTT, and ASS/SSA parsing, embedded-stream discovery/extraction, immutable import artifacts, and subtitle-derived transcript revisions before adding automated partial re-transcription.
